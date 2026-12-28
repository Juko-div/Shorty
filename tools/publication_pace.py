"""When each post leaves, for a plan that gives a pace instead of dates: at once, then one post per interval on each account."""
from datetime import datetime, timedelta, timezone

LEAD = timedelta(minutes=5)  # Between the sending and the first post.
MARGIN = timedelta(minutes=2)  # When the upload took longer than LEAD.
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


def next_slot(pace, platform, previous, earliest):
    """`previous` is the last post of the account, or None. Whole minutes, never before `earliest`."""
    at = earliest.astimezone(timezone.utc)
    if at.second or at.microsecond:
        at = at.replace(second=0, microsecond=0) + timedelta(minutes=1)
    if previous:
        at = max(at, previous.astimezone(timezone.utc) + timedelta(minutes=pace["every_minutes"][platform]))
    return _american_day(at) if pace["us_day"] else at
