"""The connection to Content Rewards that the application keeps between two posts.

Windows encrypts it for the user's own session, outside the project. A lasting authorization works once: using it twice ends the
connection, so that it is only renewed under a lock, and the new one is written before anything else happens.
"""
import ctypes
import json
import os
from ctypes import wintypes
from datetime import timedelta
from pathlib import Path

import httpx
from filelock import FileLock

from tools import publication_send
from tools.content_rewards import FRESH, SIGN_IN, SUBMIT, Access, RewardsError, connection
from tools.publication import moment
from tools.publication_pace import patiently, utc

LASTS = timedelta(days=90)  # From the sign-in, whatever happens: Content Rewards decides it.
SOON = timedelta(days=3)  # Before the end, the user is told.
IDLE = timedelta(days=14)  # Unused for 30 days, it would end: it is renewed well before.
ENDED = ("invalid_grant", "invalid_client", "invalid_token")
SIGNED_OUT = "signed_out"
PURPOSE = b"shorty content rewards"


def _file():
    """A working copy of Shorty never uses the account of the real one."""
    folder = os.environ.get("SHORTY_ACCOUNT") or Path(os.environ.get("SHORTY_HOME") or Path.home()) / ".shorty"
    return Path(folder) / "content_rewards.bin"


class _Blob(ctypes.Structure):
    _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_char))]


def _windows(name, data):
    """`CryptProtectData` or `CryptUnprotectData`: only the same Windows user reads it back."""
    def blob(content):
        return _Blob(len(content), ctypes.cast(ctypes.create_string_buffer(content, len(content)), ctypes.POINTER(ctypes.c_char)))
    given, purpose, found = blob(data), blob(PURPOSE), _Blob()
    if not getattr(ctypes.windll.crypt32, name)(ctypes.byref(given), None, ctypes.byref(purpose), None, None, 1, ctypes.byref(found)):
        raise OSError("Windows n'a pas pu lire ou protéger la connexion")
    try:
        return ctypes.string_at(found.data, found.size)
    finally:
        ctypes.windll.kernel32.LocalFree(ctypes.cast(found.data, ctypes.c_void_p))


def _lock():
    _file().parent.mkdir(parents=True, exist_ok=True)
    return FileLock(str(_file()) + ".lock", timeout=60)


def _read():
    try:
        data = json.loads(_windows("CryptUnprotectData", _file().read_bytes()))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):  # Never connected, or written by another Windows user.
        return {}


def _write(data):
    fresh = _file().with_suffix(".new")
    fresh.write_bytes(_windows("CryptProtectData", json.dumps(data).encode()))
    patiently(os.replace, fresh, _file())


def state():
    """What the page may show. No secret leaves this file."""
    data = _read()
    until = moment(data["since"]) + LASTS if data.get("since") else None
    connected = bool(data.get("refresh")) and publication_send.now() < until
    return {"connected": connected, "lost": bool(data) and not connected, "since": data.get("since"), "until": until and utc(until)}


class KeptAccess(Access):
    """The same actions as a person who signs in for one command, with the connection kept on this PC."""

    def __init__(self, client):
        self.client, self.server = client, SUBMIT[0]

    def close(self):
        """Nothing to give back: the connection stays until the user cuts it."""

    def _lose(self, data):
        _write({"since": data.get("since")})
        raise RewardsError(SIGNED_OUT, "La connexion à Content Rewards est terminée. Reconnecte ton compte depuis la page de la campagne.")

    def token(self, again=False):
        with _lock():
            data, now = _read(), publication_send.now()
            if not data.get("refresh"):
                raise RewardsError(SIGNED_OUT, "Shorty n'est pas connecté à Content Rewards")
            if now >= moment(data["since"]) + LASTS:
                self._lose(data)
            if not again and 0 <= (now - moment(data["renewed_at"])).total_seconds() < FRESH:
                return data["access"]
            self.number, self.tokens = data["number"], {"access_token": data["access"], "refresh_token": data["refresh"]}
            try:
                self._renew()
            except RewardsError as error:
                if error.code in ENDED:
                    self._lose(data)
                raise
            _write({**data, "access": self.tokens["access_token"], "refresh": self.tokens["refresh_token"], "renewed_at": utc(now)})
            return self.tokens["access_token"]

    def call(self, action, doing, **arguments):
        try:
            return super().call(action, doing, **arguments)
        except RewardsError as error:
            if error.code != "invalid_token":
                raise
            self.token(again=True)  # It ended early. A new one is enough, or the connection itself is over.
        try:
            return super().call(action, doing, **arguments)
        except RewardsError as error:
            if error.code == "invalid_token":
                with _lock():
                    self._lose(_read())
            raise


def connect():
    """The user signs in on the page of Content Rewards. A former connection is given back once the new one works."""
    with connection() as client:
        fresh, now = Access(client, SUBMIT, lambda text: None), utc(publication_send.now())
        with _lock():
            former = _read()
            _write({"number": fresh.number, "access": fresh.tokens["access_token"], "refresh": fresh.tokens.get("refresh_token"), "since": now, "renewed_at": now})
        _give_back(client, former)
    return state()


def _give_back(client, data):
    try:
        return not data.get("refresh") or client.post(f"{SIGN_IN}/oauth2/revoke", data={
            "token": data["refresh"], "token_type_hint": "refresh_token", "client_id": data["number"]}).is_success
    except httpx.HTTPError:
        return False


def disconnect():
    """Forget the connection here whatever happens. Return whether Content Rewards confirmed that it is over."""
    with _lock():
        data = _read()
        _file().unlink(missing_ok=True)
    with connection() as client:
        return _give_back(client, data)


def tend(now):
    """Keep an unused connection alive. Return when to look at it again, or None without a connection."""
    if not state()["connected"]:
        return None
    if now >= moment(_read()["renewed_at"]) + IDLE:
        with connection() as client:
            KeptAccess(client).token()
    data = _read()
    until = moment(data["since"]) + LASTS
    return min(date for date in (moment(data["renewed_at"]) + IDLE, until - SOON, until) if date > now)


def news(now):
    """What the user does not know yet about their connection, once each: "signed_out", "ending" or None."""
    with _lock():
        data, seen = _read(), state()
        kind = "signed_out" if seen["lost"] else "ending" if seen["connected"] and now >= moment(seen["until"]) - SOON else None
        if kind is None or kind in (data.get("told") or []):
            return None
        _write({**data, "told": [*(data.get("told") or []), kind]})
        return kind
