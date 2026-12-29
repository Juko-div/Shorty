"""The views of the posts that are online, read from Schedchie while the page of their campaign is shown.

One request gives all the posts of an account. The figures are kept on this PC, for every campaign together, in `campaigns/.views/views.json`.
"""
import json
from datetime import timedelta

from tools import publication_send, schedchie
from tools.manifest import write_json
from tools.publication import moment
from tools.publication_pace import patiently, utc
from tools.schedchie import SchedchieError, video_link

EVERY = timedelta(minutes=10)  # Between two requests about one account, whatever the page asks.
LATER = 120  # Seconds before looking again whether an account can be read, when one of its posts is waiting for its link.


def _file(home):
    return home / "campaigns" / ".views" / "views.json"  # Not beside the profiles: each file there is a campaign.


def load(home):
    """{account: {"asked_at", "read_at", "error", "posts": {number or link of the post: views}}}"""
    try:
        data = json.loads(_file(home).read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return {account: known for account, known in data.items() if isinstance(known, dict)} if isinstance(data, dict) else {}


def _keep(home, account, **changes):
    file, known = _file(home), load(home)
    file.parent.mkdir(parents=True, exist_ok=True)
    patiently(write_json, file, {**known, account: {**known.get(account, {}), **changes}})


def _date(known, name):
    return moment(known[name]) if isinstance(known.get(name), str) else None


def last_read(home, account):
    """When Schedchie last answered about this account. It repeats that answer for five minutes."""
    return _date(load(home).get(account, {}), "read_at")


def of_post(known, entry):
    """The views of a post, or None when they were never read."""
    names = [entry.get("number"), entry.get("url")]
    return next((views for account in known.values() for name in names if name and (views := (account.get("posts") or {}).get(name)) is not None), None)


def _posts(account, days):
    found = {}
    for item in schedchie.account_posts(account, days):
        views, link = (item.get("metrics") or {}).get("views"), video_link(item.get("url") or "")
        if isinstance(views, (int, float)) and not isinstance(views, bool):
            found.update((name, int(views)) for name in (item.get("postId"), link and link[1]) if name)
    return found


def _online(entries):
    return [entry for entry in entries if entry["state"] == "published" and entry.get("number")]


def read(home, entries, busy=lambda account: False, everywhere=()):
    """Read again the accounts whose figures are more than ten minutes old. Return the seconds before the next time, or None.

    `busy` says that an account must be left alone: the link of a new post is expected from the same request.
    `everywhere` holds the posts of all the campaigns: one reading serves all those of an account, so it goes back to the oldest."""
    waits = []
    for account in dict.fromkeys(entry["account"] for entry in _online(entries)):
        now, known = publication_send.now(), load(home).get(account, {})
        asked = _date(known, "asked_at")
        if asked and now - asked < EVERY:
            waits.append((asked + EVERY - now).total_seconds())
            continue
        if busy(account):
            waits.append(LATER)
            continue
        _keep(home, account, asked_at=utc(now))
        oldest = min(moment(entry["at"]) for entry in _online([*entries, *everywhere]) if entry["account"] == account)
        try:
            posts = _posts(account, min(366, (now - oldest).days + 2))
            _keep(home, account, read_at=utc(publication_send.now()), error=None, posts={**(known.get("posts") or {}), **posts})
        except SchedchieError as error:  # The former figures stay, with their hour.
            _keep(home, account, error=str(error))
        waits.append(EVERY.total_seconds())
    return max(5, round(min(waits))) if waits else None
