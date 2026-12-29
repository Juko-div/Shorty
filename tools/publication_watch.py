"""One look at the posts that are due, for the desktop application: `python -m tools.publication_watch`.

It answers in JSON what to tell the user and when to look again, then stops. Nothing leaves this PC while no post is due.
A connection may be slow and Schedchie counts the requests: each post is asked for a few times only, further and further apart,
and the links of an account are read once for all its posts. What was asked and told is kept in the registry of the campaign.
"""
import json
import os
import re
import sys
from datetime import timedelta
from pathlib import Path

from tools import app_campaigns, publication_send, publication_steer, publication_views
from tools.publication import PlanError, moment, read_registry
from tools.publication_pace import is_paused, paused_accounts, read_pause, read_rhythm, utc
from tools.schedchie import SchedchieError

HOME = Path(os.environ.get("SHORTY_HOME") or Path(__file__).resolve().parents[1])
STEPS = (60, 120, 210, 300, 600, 1200, 2400, 4800, 9600, 19200, 38400, 86400, 172800)  # Seconds after the hour of the post, then it is over.
CACHE = 310  # Schedchie answers the same thing for 300 seconds after it has read an account.
REPAIR, AGAIN = 7200, 240  # A post that failed is looked at this often, for this long: the user may start it again in Schedchie.
CUT = publication_send.UNSURE.total_seconds()  # Seconds before asking what became of a move that Shorty did not see to its end.
PAUSED = 120  # Seconds before moving again what still has an hour in a paused campaign.
URGENT = 1800  # Content Rewards wants the link within this time.
BACK = 86400  # A post that failed goes back to the end of the queue between LATE and this delay. Later, the user decides.
LATE = 300  # The user wants the link within five minutes, or to know why.


def _seconds(entry, name):
    return (moment(entry[name]) - moment(entry["at"])).total_seconds()


def due(entry):
    """When to ask about a post, or None when nothing more is expected."""
    if entry.get("moving"):
        return moment(entry["moving"]["asked_at"]) + timedelta(seconds=CUT)
    if entry.get("held") and entry["state"] == "scheduled":
        return moment(entry["at"]) - publication_steer.RENEW
    if entry.get("by_hand") or not entry.get("number") or entry.get("no_link") or entry["state"] not in ("scheduled", "published", "failed") or entry.get("url"):
        return None
    if entry["state"] == "failed":
        asked = moment(entry.get("asked_at") or entry["at"])
        known = moment(entry.get("failed_at") or utc(asked))
        if asked < known + timedelta(seconds=REPAIR):
            return asked + timedelta(seconds=AGAIN)
        return next((date for step in STEPS if (date := known + timedelta(seconds=step)) > asked), None)
    asked = _seconds(entry, "asked_at") if entry.get("asked_at") else 0
    step = next((step for step in STEPS if step > asked), None)
    if step is None:
        return None
    if entry.get("read_at"):  # It is online and its account was read without its link: the same question would bring the same answer.
        step = max(step, _seconds(entry, "read_at") + CACHE)
    return moment(entry["at"]) + timedelta(seconds=step)


def expects_link(account, now):
    """Whether a post of this account leaves soon or waits for its link: reading the account now would only delay that link."""
    for _, folder in app_campaigns.folders(HOME).values():
        try:
            entries = read_registry(folder)
        except PlanError:
            continue
        if any(entry["account"] == account and entry["state"] in ("scheduled", "published") and due(entry)
               and any(now - timedelta(seconds=URGENT) <= moment(date["at"]) <= now + timedelta(seconds=CACHE) for date in (entry, entry.get("moving")) if date) for entry in entries):
            return True
    return False


def put_back(folder, entry, now):
    """Whether a failure is certain and recent enough for the post to take its place again at the end of the queue, without the user."""
    if entry["state"] != "failed" or entry.get("by_hand") or not entry.get("number") or entry.get("moving") or entry.get("retried") or not entry.get("failed_at"):
        return False
    # The age counts from the hour of the post too: a failure found days later, when the PC comes back, is the user's to settle.
    return (LATE <= (now - moment(entry["failed_at"])).total_seconds() and (now - moment(entry["at"])).total_seconds() <= BACK and not is_paused(folder, entry["account"])
            and bool(read_rhythm(folder, entry["platform"], entry["account"])))


def _title(entry):
    """The title shown in the gallery, or the name of the file without its number."""
    file = HOME / entry["clip"]
    for folder in (file.parent, file.parent.parent):
        for item in app_campaigns.read(folder / ".manifests" / "captions_ready_to_post.json", list):
            if isinstance(item, dict) and item.get("title") and item.get("slug") in (file.stem, re.sub(r"_v\d+$", "", file.stem)):
                return item["title"]
    return re.sub(r"^\d+[_ ]", "", file.stem).replace("_", " ")


def _news(entry, now):
    """What the user does not know yet about a post, once each."""
    told = entry.get("told") or []
    if entry.get("by_hand") or not entry.get("number"):
        return None
    if entry["state"] in ("failed", "missing"):
        kind = "failed"
    elif entry["state"] == "published" and (entry.get("url") or entry.get("no_link")):
        kind = "link"
    elif due(entry) and (now - moment(entry.get("online_at") or entry["at"])).total_seconds() >= LATE:
        kind = "late"
    else:
        return None
    return None if kind in told else kind


def _told(kind, name, campaign, entry):
    return {"kind": kind, "campaign": name, "id": campaign, "title": _title(entry), "platform": entry["platform"],
            "account": entry.get("account_name"), "online": entry["state"] == "published", "link": bool(entry.get("url"))}


def _ask(entries, now):
    """The state of the due posts, then the links of those that are online."""
    errors, asked = [], []
    for entry in entries:
        try:
            follow = publication_send.follow(entry)
        except SchedchieError as error:
            errors.append(error.code)
            if error.stop:
                break
            continue
        if follow["state"] == "published" and entry["state"] != "published":
            follow["online_at"] = utc(now)
        if entry["state"] == "failed" and (follow["state"], follow["at"]) != ("failed", entry["at"]):  # Started again: all is news.
            follow = {**follow, "failed_at": None, "told": []}
        if follow["state"] == "failed" and not follow.get("failed_at"):
            follow["failed_at"] = utc(now)
        asked.append({**follow, "asked_at": utc(now)})
    ready = []
    for entry in asked:
        read = publication_views.last_read(HOME, entry["account"])
        if read and (now - read).total_seconds() < CACHE and entry["state"] == "published" and not entry.get("url"):
            entry["read_at"] = utc(read)  # The page read this account for its views: the same answer would come back.
        else:
            ready.append(entry)
    try:
        for entry in publication_send.add_live_links(ready):
            entry["read_at"] = utc(now)
    except SchedchieError as error:
        errors.append(error.code)
    return asked, errors


def look(now=None):
    """{"news": what to tell, "next": seconds before the next look or None, "error": why Schedchie did not answer}."""
    now, news, moments, errors = now or publication_send.now(), [], [], []
    for campaign, (name, folder) in app_campaigns.folders(HOME).items():
        try:
            entries = read_registry(folder)
        except PlanError:  # The page « Campaigns » says it.
            continue
        for account in (*((None,) if read_pause(folder) else ()), *paused_accounts(folder)):
            if publication_steer.leaving(entries, account):  # Schedchie did not answer, or this post was being sent.
                if not errors:
                    errors = [item["why"] for item in publication_steer.pause(folder, account, again=True) if item.get("stop")]
                    entries = read_registry(folder)
                if publication_steer.leaving(entries, account):
                    moments.append(now + timedelta(seconds=PAUSED))
        waiting = [entry for entry in entries if (at := due(entry)) and at <= now]
        reserve = [entry for entry in waiting if entry.get("held") and not entry.get("moving")]
        if reserve and not errors:  # Their date comes close, and they must not leave alone.
            refused = publication_steer.steer(folder, [{"key": entry["key"], "when": "reserve"} for entry in reserve])
            errors = [item["why"] for item in refused]
            entries = read_registry(folder)
        waiting = [entry for entry in waiting if entry not in reserve]
        if waiting and not errors:
            asked, errors = _ask(waiting, now)
            for entry in asked:
                publication_send.keep(folder, entry)
            entries = read_registry(folder)
        for entry in [entry for entry in entries if put_back(folder, entry, now)]:
            if errors:
                break
            try:
                if publication_steer.put_back(folder, entry["key"]):
                    news.append(_told("again", name, campaign, entry))
            except SchedchieError as error:
                errors = [error.code] if error.stop else []
            entries = read_registry(folder)
        for entry in entries:
            if kind := _news(entry, now):
                news.append(_told(kind, name, campaign, entry))
                publication_send.keep(folder, {**entry, "told": [*(entry.get("told") or []), kind]})
            if at := due(entry):
                moments.append(at)
                if _news({**entry, "told": []}, now) is None and (late := moment(entry.get("online_at") or entry["at"]) + timedelta(seconds=LATE)) > now:
                    moments.append(late)
    return {"news": news, "next": max(0, round((min(moments) - now).total_seconds())) if moments else None, "error": errors[0] if errors else None}


if __name__ == "__main__":
    sys.stdout.reconfigure(encoding="utf-8")
    print(json.dumps(look(), ensure_ascii=False))
