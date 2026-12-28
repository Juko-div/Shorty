"""The only place that talks to Content Rewards, through its official connection. The person signs in there: Shorty never sees a password.

For now it only reads: the address below serves no action that changes anything, and what is received is given back at the end.
"""
import base64
import hashlib
import json
import secrets
import threading
import time
import webbrowser
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlencode, urlsplit

import httpx

SIGN_IN = "https://id.contentrewards.com"
SERVER = "https://mcp.contentrewards.com/mcp/readonly"
SCOPE = "campaigns:read"
ACTIONS = ("list_my_campaigns",)  # Nothing else is ever asked.
VERSION = "2026-07-28"
PATIENCE = 300  # Seconds left to the person to sign in.
PAGES = 40


class RewardsError(RuntimeError):
    def __init__(self, code, message):
        super().__init__(message)
        self.code = code


def _client():
    return httpx.Client(timeout=30)


def _answer(response, doing):
    """The JSON object of an answer. What an error says is shown, never what was sent."""
    try:
        body = response.json()
    except ValueError:
        body = None
    body = body if isinstance(body, dict) else {}
    if response.is_success and body:
        return body
    error = body.get("error")
    code = body.get("code") or (error if isinstance(error, str) else None) or f"http_{response.status_code}"
    detail = body.get("detail") or body.get("error_description") or (error.get("message") if isinstance(error, dict) else None) or "réponse illisible"
    raise RewardsError(str(code), f"Content Rewards a refusé {doing} : {detail}")


class _Return(BaseHTTPRequestHandler):
    """The browser comes back here, on this PC only, with a code that works once."""
    timeout = 10

    def do_GET(self):
        parts = urlsplit(self.path)
        answer = {name: values[0] for name, values in parse_qs(parts.query).items()}
        mine = parts.path == "/callback" and secrets.compare_digest(answer.get("state", "").encode(), self.server.state.encode())
        text = "C'est noté. Tu peux fermer cette page et revenir à Shorty." if mine else "Page inconnue."
        self.send_response(200 if mine else 404)
        self.send_header("Content-Type", "text/html; charset=utf-8")
        self.end_headers()
        self.wfile.write(f"<!doctype html><title>Shorty</title><p>{text}</p>".encode())
        if mine and not self.server.back.is_set():
            self.server.answer = answer
            self.server.back.set()

    def log_message(self, *_):
        """The address holds the code: it is written nowhere."""


class _Door(ThreadingHTTPServer):
    allow_reuse_address = False  # On Windows, another program could otherwise listen on the same port.
    daemon_threads = True


def sign_in(client, say=print):
    """Open the page of Content Rewards, wait for the person, and return (client id, tokens)."""
    state, verifier = secrets.token_urlsafe(32), secrets.token_urlsafe(64)
    with _Door(("127.0.0.1", 0), _Return) as door:
        door.state, door.answer, door.back = state, {}, threading.Event()
        threading.Thread(target=door.serve_forever, daemon=True).start()
        try:
            back = f"http://127.0.0.1:{door.server_address[1]}/callback"
            number = _answer(client.post(f"{SIGN_IN}/oauth2/register", json={
                "client_name": "Local desktop app", "redirect_uris": [back], "grant_types": ["authorization_code", "refresh_token"],
                "response_types": ["code"], "token_endpoint_auth_method": "none"}), "la demande de connexion").get("client_id")
            if not number:
                raise RewardsError("unreadable", "Content Rewards n'a pas confirmé la demande de connexion")
            challenge = base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest()).rstrip(b"=").decode()
            page = f"{SIGN_IN}/oauth2/authorize?" + urlencode({
                "response_type": "code", "client_id": number, "redirect_uri": back, "scope": SCOPE, "state": state,
                "code_challenge": challenge, "code_challenge_method": "S256", "resource": SERVER})
            say("La page de Content Rewards s'ouvre dans ton navigateur. Si elle ne s'ouvre pas, copie cette adresse :\n" + page)
            webbrowser.open(page)
            end = time.monotonic() + PATIENCE
            while not door.back.wait(0.2) and time.monotonic() < end:
                pass  # Short waits: Ctrl+C would do nothing during a long one on Windows.
            if not door.back.is_set():
                raise RewardsError("timeout", f"Pas de réponse après {PATIENCE // 60} minutes. Relance la commande pour recommencer.")
        finally:
            door.shutdown()
    answer = door.answer
    if answer.get("iss", SIGN_IN) != SIGN_IN:
        raise RewardsError("wrong_issuer", "La réponse ne vient pas de Content Rewards. Rien n'a été utilisé.")
    if not answer.get("code"):
        raise RewardsError(answer.get("error", "refused"), "La connexion a été refusée ou annulée sur la page de Content Rewards")
    tokens = _answer(client.post(f"{SIGN_IN}/oauth2/token", data={
        "grant_type": "authorization_code", "code": answer["code"], "client_id": number, "redirect_uri": back, "code_verifier": verifier}), "la connexion")
    if not tokens.get("access_token"):
        raise RewardsError("unreadable", "Content Rewards n'a pas donné d'autorisation")
    return number, tokens


def sign_out(client, number, tokens):
    """Give the lasting authorization back. True when Content Rewards confirmed it.

    The access token cannot be given back (`unsupported_token_type`): it stops by itself after 10 minutes.
    """
    if not tokens.get("refresh_token"):
        return True
    try:
        return client.post(f"{SIGN_IN}/oauth2/revoke", data={"token": tokens["refresh_token"], "token_type_hint": "refresh_token", "client_id": number}).is_success
    except httpx.HTTPError:
        return False


def call(client, tokens, action, **arguments):
    """The data of one action."""
    if action not in ACTIONS:
        raise ValueError(f"Shorty n'appelle pas {action}")
    response = client.post(SERVER, headers={
        "Authorization": f"Bearer {tokens['access_token']}", "Accept": "application/json, text/event-stream", "MCP-Protocol-Version": VERSION,
        "Mcp-Method": "tools/call", "Mcp-Name": action}, json={
        "jsonrpc": "2.0", "id": 1, "method": "tools/call", "params": {"name": action, "arguments": arguments, "_meta": {
            "io.modelcontextprotocol/protocolVersion": VERSION, "io.modelcontextprotocol/clientCapabilities": {}}}})
    result = _answer(response, "la lecture").get("result")
    if isinstance(result, dict) and isinstance(result.get("structuredContent"), dict) and not result.get("isError"):
        return result["structuredContent"]
    try:
        error = json.loads(result["content"][0]["text"])
        code, detail = str(error["code"]), error.get("detail")
    except (KeyError, IndexError, TypeError, ValueError):
        code, detail = "unreadable", "réponse illisible"
    raise RewardsError(code, f"Content Rewards a refusé la lecture : {detail}")


def my_campaigns(client, tokens):
    """Every campaign the person joined that applications may see."""
    found, cursor = [], None
    for _ in range(PAGES):
        page = call(client, tokens, "list_my_campaigns", limit=25, intent="Show the person the campaigns they joined.", **({"cursor": cursor} if cursor else {}))
        if not isinstance(page.get("data"), list):
            raise RewardsError("unreadable", "La liste des campagnes est illisible")
        found += page["data"]
        cursor = page.get("next_cursor")
        if not page.get("has_more") or not cursor:
            return found
        time.sleep(0.2)
    raise RewardsError("too_many", "La liste des campagnes ne se termine pas")


def trial(say=print):
    """Sign in, list the campaigns, sign out. Nothing is submitted and nothing is kept: (campaigns, signed out)."""
    try:
        with _client() as client:
            number, tokens = sign_in(client, say)
            out = False
            try:
                found = my_campaigns(client, tokens)
            finally:
                out = sign_out(client, number, tokens)
                if not out:
                    say("Attention : la déconnexion n'est pas confirmée. Coupe l'accès sur Content Rewards : Settings, Profile, Connected apps.")
            return found, out
    except httpx.HTTPError as error:
        raise RewardsError("network", f"Content Rewards ne répond pas ({type(error).__name__}). Vérifie la connexion, puis relance.") from None
