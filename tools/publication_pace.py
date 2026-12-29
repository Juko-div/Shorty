"""When each post leaves, for a plan that gives a pace instead of dates: at once, then one post per interval on each account."""
import json
import time
from datetime import datetime, timedelta, timezone

from tools.manifest import write_json

LEAD = timedelta(minutes=5)  # Between the sending and the first post.
FAR = timedelta(days=365)  # Where a post in reserve waits: Schedchie has no drafts.
MARGIN = timedelta(minutes=2)  # When the upload took longer than LEAD.
RHYTHM = "rhythm.json"  # In the publications of a campaign: what the user chose for each account.
PAUSE = "pause.json"  # There while the campaign is paused: since when, and the posts that the pause put in reserve.
BY_DEFAULT = {"youtube": 0, "instagram": 60, "tiktok": 120}  # Minutes between two posts. 0: by hand, the user says when.
DAY_STARTS = 6  # In New York. The day ends at midnight, included.


def patiently(action, *arguments):
    """Windows refuses to replace or remove a file while another program reads it. That lasts a moment."""
    for wait in (0.02, 0.05, 0.1, 0.2, 0.4, 0.8):
        try:
            return action(*arguments)
        except PermissionError:
            time.sleep(wait)
    return action(*arguments)


def utc(at):
    return at.astimezone(timezone.utc).strftime("%Y-%m-%dT%H:%M:%S.") + f"{at.microsecond // 1000:03d}Z"


def _sunday(year, month, rank, hour):
    first = datetime(year, month, 1, hour, tzinfo=timezone.utc)
    return first + timedelta(days=(6 - first.weekday()) % 7 + 7 * (rank - 1))


def _new_york(at):
    """What New York adds to UTC. Windows has no time zone data for Python."""
    summer = _sunday(at.year, 3, 2, 7) <= at < _sunday(at.year, 11, 1, 6)
    return timedelta(hours=-4 if summer else -5)


def _american_day(at):
    """The same moment, or 6:00 in New York when it is night there."""
    local = at + _new_york(at)
    midnight = local.replace(hour=0, minute=0, second=0, microsecond=0)
    if local.hour >= DAY_STARTS or local == midnight:
        return at
    morning = midnight + timedelta(hours=DAY_STARTS)
    return morning - _new_york(morning - _new_york(at))


def _rhythms(folder):
    try:
        data = json.loads((folder / RHYTHM).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def read_rhythm(folder, platform, account):
    return _rhythms(folder).get(account, BY_DEFAULT[platform])


def save_rhythm(folder, chosen):
    patiently(write_json, folder / RHYTHM, {**_rhythms(folder), **chosen})


def read_pause(folder):
    """{"since", "moved"} while the campaign is paused, otherwise None. A file that cannot be read still means a pause."""
    file = folder / PAUSE
    if not file.exists():
        return None
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        data = {}
    data = data if isinstance(data, dict) else {}
    return {"since": data.get("since"), "moved": data.get("moved") or []}


def save_pause(folder, pause):
    if pause is None:
        patiently((folder / PAUSE).unlink, True)
    else:
        patiently(write_json, folder / PAUSE, pause)


def next_slot(pace, platform, previous, earliest):
    """`previous` is the last post of the account, or None. Whole minutes, never before `earliest`."""
    at = earliest.astimezone(timezone.utc)
    if at.second or at.microsecond:
        at = at.replace(second=0, microsecond=0) + timedelta(minutes=1)
    if previous:
        at = max(at, previous.astimezone(timezone.utc) + timedelta(minutes=pace["every_minutes"][platform]))
    return _american_day(at) if pace["us_day"] else at
