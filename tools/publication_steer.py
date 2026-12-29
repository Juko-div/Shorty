"""Move the posts that have not left yet: at once, to another hour, or into the reserve. Nothing is ever deleted.

Schedchie has no drafts: a post in reserve waits there at a date one year away, and the registry says `held`.
What is wanted is written in the registry before Schedchie is asked, so that a cut never hides a post that leaves.
"""
from datetime import timedelta
from uuid import uuid4

from filelock import FileLock, Timeout

from tools import publication_send, schedchie
from tools.publication import last_post, moment, read_registry
from tools.publication_pace import FAR, LEAD, next_slot, read_rhythm, save_rhythm, utc
from tools.schedchie import SchedchieError

SOON = timedelta(minutes=3)  # Below 2 minutes, Schedchie wants another confirmation. The rest is for « Cancel ».
RENEW = timedelta(days=30)  # A post in reserve is moved away again when it gets this close to its date.


class Refused(Exception):
    """gone: no such post any more. left: it is out, or leaving. too_soon: less than 3 minutes away. busy: another move is under way."""


def _entry(folder, key):
    return next((entry for entry in read_registry(folder) if entry.get("key") == key), None)


def _date(when, now):
    """(date, in reserve) of « now », « reserve » or a date."""
    if when == "reserve":
        return now + FAR, True
    if when == "now":
        return now + SOON, False
    at = moment(when)
    if at is None:
        raise ValueError(f"Unreadable date: {when}")
    if at < now + SOON:
        raise Refused("too_soon")
    return at, False


def _movable(entry, now):
    if entry is None or not entry.get("number") or entry["state"] in ("cancelled", "missing"):
        raise Refused("gone")
    if entry["state"] == "published" or entry["state"] == "scheduled" and moment(entry["at"]) <= now:
        raise Refused("left")


def _move(folder, key, when):
    now = publication_send.now()
    entry = _entry(folder, key)
    _movable(entry, now)
    if when == "reserve" and entry.get("held") and moment(entry["at"]) - now > RENEW:
        return
    if when == "now" and entry["state"] == "scheduled" and not entry.get("held") and moment(entry["at"]) <= now + SOON:
        return  # A second click: it is already leaving.
    at, held = _date(when, now)
    entry = {**entry, "steered": uuid4().hex, "moving": {"at": utc(at), "held": held, "asked_at": utc(now)}}
    publication_send.replace(folder, entry)
    try:
        schedchie.move(entry["number"], utc(at))
    except SchedchieError as error:
        known = publication_send.follow(entry)  # Without an answer here either, « moving » stays and the follow-up asks again.
        publication_send.replace(folder, known)
        if known["state"] == "scheduled" and moment(known["at"]) == moment(utc(at)):
            return  # It was done, only the answer was lost.
        if known["state"] == "published":
            raise Refused("left") from None
        if known["state"] in ("cancelled", "missing"):
            raise Refused("gone") from None
        raise error
    publication_send.replace(folder, {**arrived(entry), "state": "scheduled", "at": utc(at), **({"held": True} if held else {})})


def arrived(entry):
    """The post without what concerned its former date."""
    return {name: value for name, value in entry.items() if name not in (*publication_send.OF_A_DATE, "moving", "held")}


def steer(folder, moves, rhythm=None, told=lambda key: None):
    """Do each move {"key", "when"}, where `when` is « now », « reserve » or a date. Return those that were not done, and why.

    `rhythm` is {account: minutes between two posts, 0 by hand}, kept for the next ones."""
    now, refused = publication_send.now(), []
    try:
        for move in moves:  # Hours that were shown a while ago are refused together, before anything moves.
            _date(move["when"], now)
        with FileLock(str(folder / "steer.lock"), timeout=5):
            if rhythm:
                save_rhythm(folder, rhythm)
            for move in moves:
                try:
                    _move(folder, move["key"], move["when"])
                    told(move["key"])
                except Refused as refusal:
                    refused.append({"key": move["key"], "why": str(refusal)})
                except SchedchieError as error:
                    refused.append({"key": move["key"], "why": error.code, "message": str(error), "stop": error.stop})
                    if error.stop:
                        break
    except Refused as refusal:
        return [{"key": move["key"], "why": str(refusal)} for move in moves]
    except Timeout:
        return [{"key": move["key"], "why": "busy"} for move in moves]
    return refused


def waiting(entries, account):
    """The posts of an account that can still be moved, in order. The reserve comes last: its dates are a year away."""
    now = publication_send.now()
    found = [entry for entry in entries if entry["account"] == account and entry.get("number") and entry["state"] == "scheduled" and moment(entry["at"]) > now]
    return sorted(found, key=lambda entry: moment(entry["at"]))


def proposal(folder, account, minutes):
    """The moves that give this rhythm to what has not left on an account. Nothing moves: the user sees the hours first."""
    entries = read_registry(folder)
    leaving = waiting(entries, account)
    if not minutes:
        return [{"key": entry["key"], "when": "reserve"} for entry in leaving if not entry.get("held")]
    keys = {entry["key"] for entry in leaving}
    last, moves = last_post([entry for entry in entries if entry.get("key") not in keys], account), []
    for entry in leaving:
        pace = {"every_minutes": {entry["platform"]: minutes}, "us_day": True}
        last = next_slot(pace, entry["platform"], last, publication_send.now() + LEAD)
        moves.append({"key": entry["key"], "when": utc(last)})
    return moves


def rhythms(folder, entries):
    """{account: minutes between two posts, 0 by hand} of the accounts of a campaign."""
    return {entry["account"]: read_rhythm(folder, entry["platform"], entry["account"]) for entry in entries if not entry.get("by_hand")}
