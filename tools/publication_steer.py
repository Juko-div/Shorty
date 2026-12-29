"""Move the posts that have not left yet: at once, to another hour, or into the reserve. Nothing is ever deleted.

Schedchie has no drafts: a post in reserve waits there at a date one year away, and the registry says `held`.
What is wanted is written in the registry before Schedchie is asked, so that a cut never hides a post that leaves.
While a campaign is paused, everything goes to the reserve and nothing comes out of it.
"""
from contextlib import contextmanager
from datetime import timedelta
from uuid import uuid4

from filelock import FileLock, Timeout

from tools import publication_send, schedchie
from tools.publication import doubles, last_post, moment, read_registry
from tools.publication_pace import FAR, LEAD, next_slot, read_pause, read_rhythm, save_pause, save_rhythm, utc
from tools.schedchie import SchedchieError

SOON = timedelta(minutes=3)  # Below 2 minutes, Schedchie wants another confirmation. The rest is for « Cancel ».
RENEW = timedelta(days=30)  # A post in reserve is moved away again when it gets this close to its date.


class Refused(Exception):
    """gone: no such post any more. left: it is out, or leaving. too_soon: less than 3 minutes away. busy: another move is under way.
    double: it failed, and the clip has another post on this account since.
    paused: the campaign is paused."""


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
    doubt = entry.get("moving")  # An earlier move got no answer: what the registry says may be wrong, so ask in any case.
    if entry["state"] == "failed" and not doubt and any(doubles(entry, (), [post for post in read_registry(folder) if post.get("key") != key])):
        raise Refused("double")
    if when == "reserve" and not doubt and entry.get("held") and moment(entry["at"]) - now > RENEW:
        return
    if when == "now" and not doubt and entry["state"] == "scheduled" and not entry.get("held") and moment(entry["at"]) <= now + SOON:
        return  # A second click: it is already leaving.
    at, held = _date(when, now)
    entry = {**entry, "steered": uuid4().hex, "moving": {"at": utc(at), "held": held, "leaves": not held or bool(doubt and doubt["leaves"]), "asked_at": utc(now)}}
    publication_send.replace(folder, entry)
    try:
        schedchie.move(entry["number"], utc(at))
    except SchedchieError as error:
        known = publication_send.follow(entry)  # Without an answer here either, « moving » stays and the follow-up asks again.
        if error.certain:
            known.pop("moving", None)
        publication_send.replace(folder, {**known, "steered": uuid4().hex})
        if known["state"] == "scheduled" and moment(known["at"]) == moment(utc(at)):
            return  # It was done, only the answer was lost.
        if known["state"] == "published":
            raise Refused("left") from None
        if known["state"] in ("cancelled", "missing"):
            raise Refused("gone") from None
        raise error
    publication_send.replace(folder, {**arrived(entry), "steered": uuid4().hex, "state": "scheduled", "at": utc(at), **({"held": True} if held else {})})


def arrived(entry):
    """The post without what concerned its former date."""
    return {name: value for name, value in entry.items() if name not in (*publication_send.OF_A_DATE, "moving", "held")}


@contextmanager
def _alone(folder):
    """One batch at a time for a campaign."""
    try:
        lock = FileLock(str(folder / "steer.lock"), timeout=5).acquire()
    except Timeout:
        raise Refused("busy") from None
    with lock:
        yield


def _each(folder, moves, told):
    refused = []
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
    return refused


def steer(folder, moves, rhythm=None, told=lambda key: None):
    """Do each move {"key", "when"}, where `when` is « now », « reserve » or a date. Return those that were not done, and why.

    `rhythm` is {account: minutes between two posts, 0 by hand}, kept for the next ones."""
    now = publication_send.now()
    try:
        for move in moves:  # Hours that were shown a while ago are refused together, before anything moves.
            _date(move["when"], now)
        with _alone(folder):
            if read_pause(folder) and any(move["when"] != "reserve" for move in moves):
                raise Refused("paused")
            refused = _each(folder, moves, told)
            if rhythm and all(item["why"] in ("left", "gone") for item in refused):  # Otherwise the page keeps the former one, and the user can ask again.
                save_rhythm(folder, rhythm)
            return refused
    except Refused as refusal:
        return [{"key": move["key"], "why": str(refusal)} for move in moves]


def leaving(entries):
    """The posts that still have an hour, all accounts together, in order. One that may have got an hour without an answer counts too."""
    now, hours = publication_send.now(), {}
    for entry in entries:
        if entry.get("number") and entry["state"] == "scheduled" and not entry.get("held") and moment(entry["at"]) > now:
            hours[entry["key"]] = moment(entry["at"])
        elif (entry.get("moving") or {}).get("leaves"):
            hours[entry["key"]] = moment(entry["moving"]["at"])
    return sorted((entry for entry in entries if entry.get("key") in hours), key=lambda entry: hours[entry["key"]])


def pause(folder, told=lambda key: None, again=False):
    """Put everything that has an hour in reserve. The pause is written first: what could not be moved is tried again by the follow-up.

    `again` is for that follow-up: when the user has resumed in the meantime, there is nothing to do."""
    try:
        with _alone(folder):
            if again and read_pause(folder) is None:
                return []
            keys = [entry["key"] for entry in leaving(read_registry(folder))]
            known = read_pause(folder) or {"since": utc(publication_send.now()), "moved": []}
            save_pause(folder, {**known, "moved": list(dict.fromkeys([*known["moved"], *keys]))})
            return _each(folder, [{"key": key, "when": "reserve"} for key in keys], told)
    except Refused as refusal:
        return [{"key": None, "why": str(refusal)}]


def resume(folder, moves, told=lambda key: None):
    """End the pause with the hours that the user saw. When Schedchie stops answering, the pause goes on, and the follow-up
    puts back in reserve what had already got its hour."""
    now = publication_send.now()

    try:
        for move in moves:
            _date(move["when"], now)
        with _alone(folder):
            known = read_pause(folder)
            if known is None:  # A second click.
                return []
            save_pause(folder, None)
            refused = _each(folder, moves, told)
            if any(item.get("stop") for item in refused):
                save_pause(folder, known)
            return refused
    except Refused as refusal:
        return [{"key": move["key"], "why": str(refusal)} for move in moves] or [{"key": None, "why": str(refusal)}]


def waiting(entries, account):
    """The posts of an account that can still be moved, in order. The reserve comes last: its dates are a year away."""
    now = publication_send.now()
    found = [entry for entry in entries if entry["account"] == account and entry.get("number") and entry["state"] == "scheduled" and moment(entry["at"]) > now]
    return sorted(found, key=lambda entry: moment(entry["at"]))


def _hours(entries, posts, account, minutes):
    """The moves that give one post per interval to `posts`, after the last other post of the account."""
    keys = {entry["key"] for entry in posts}
    last, moves = last_post([entry for entry in entries if entry.get("key") not in keys], account), []
    for entry in posts:
        pace = {"every_minutes": {entry["platform"]: minutes}, "us_day": True}
        last = next_slot(pace, entry["platform"], last, publication_send.now() + LEAD)
        moves.append({"key": entry["key"], "when": utc(last)})
    return moves


def proposal(folder, account, minutes):
    """The moves that give this rhythm to what has not left on an account. Nothing moves: the user sees the hours first."""
    entries = read_registry(folder)
    posts = waiting(entries, account)
    if not minutes:
        return [{"key": entry["key"], "when": "reserve"} for entry in posts if not entry.get("held")]
    return _hours(entries, posts, account, minutes)


def after_pause(folder):
    """The moves that would end the pause: new hours for what it put in reserve, on the accounts that have a rhythm.

    What was in reserve before the pause stays there, and so does what the user makes leave by hand."""
    entries, moves = read_registry(folder), []
    kept = {key: rank for rank, key in enumerate((read_pause(folder) or {"moved": []})["moved"])}  # In the order they had.
    for account in dict.fromkeys(entry["account"] for entry in entries if entry.get("key") in kept):
        posts = sorted((entry for entry in waiting(entries, account) if entry["key"] in kept), key=lambda entry: kept[entry["key"]])
        if posts and (minutes := read_rhythm(folder, posts[0]["platform"], account)):
            moves += _hours(entries, posts, account, minutes)
    return moves
