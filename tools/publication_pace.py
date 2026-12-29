"""When each post leaves, for a plan that gives a pace instead of dates: at once, then one post per interval on each account."""
import json
from datetime import datetime, timedelta, timezone

from tools.manifest import write_json

LEAD = timedelta(minutes=5)  # Between the sending and the first post.
FAR = timedelta(days=365)  # Where a post in reserve waits: Schedchie has no drafts.
MARGIN = timedelta(minutes=2)  # When the upload took longer than LEAD.
RHYTHM = "rhythm.json"  # In the publications of a campaign: what the user chose for each account.
BY_DEFAULT = {"youtube": 0, "instagram": 60, "tiktok": 120}  # Minutes between two posts. 0: by hand, the user says when.
DAY_STARTS = 6  # In New York. The day ends at midnight, included.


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
    write_json(folder / RHYTHM, {**_rhythms(folder), **chosen})


def next_slot(pace, platform, previous, earliest):
    """`previous` is the last post of the account, or None. Whole minutes, never before `earliest`."""
    at = earliest.astimezone(timezone.utc)
    if at.second or at.microsecond:
        at = at.replace(second=0, microsecond=0) + timedelta(minutes=1)
    if previous:
        at = max(at, previous.astimezone(timezone.utc) + timedelta(minutes=pace["every_minutes"][platform]))
    return _american_day(at) if pace["us_day"] else at
