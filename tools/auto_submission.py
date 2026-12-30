"""Submit to Content Rewards, without the user, the posts that Shorty published in the campaigns where they turned it on.

One attempt at a time: the follow-up of the posts says when to try again. Nothing is tried after the thirty minutes that Content Rewards allows.
"""
import json
import re
from datetime import timedelta

import httpx

from tools import publication_send, rewards_account
from tools.content_rewards import RewardsError, connection
from tools.manifest import write_json
from tools.publication import moment, read_registry
from tools.publication_pace import patiently, utc
from tools.submission import limit, passing, try_once

SETTING = "rewards.json"  # In the publications of a campaign: where its posts are submitted, and since when.
AGAIN = timedelta(seconds=30)  # Between two attempts.
LATE = timedelta(minutes=15)  # Not submitted by then: the user still has the time to do it.
AWAKE = timedelta(hours=12)  # The PC stays awake for the posts of the coming night, not for those of next week.
REVIEW, REVIEWED = timedelta(hours=3), timedelta(days=14)  # Between two looks at the decisions, and until when.
CLOSED = ("creator_cap_reached", "creator_banned", "permission_denied", "insufficient_scope")  # The next post would be refused too.
REFRESH = timedelta(minutes=10)  # Between two readings of the platforms that a campaign takes.
WORDS = re.compile(r"[a-z0-9]+")


def read_setting(folder):
    try:
        data = json.loads((folder / SETTING).read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


def _save(folder, setting):
    folder.mkdir(parents=True, exist_ok=True)
    patiently(write_json, folder / SETTING, setting)
    return setting


def _open():
    """The campaigns that take posts now, as the user joined them."""
    with connection() as client:
        return [item for item in rewards_account.KeptAccess(client).campaigns() if item.get("status") == "active" and item.get("id")]


def choices(name):
    """[{id, name, platforms, likely}], the closest to `name` first. `likely` is for one campaign at most, when it stands out."""
    mine = set(WORDS.findall(name.lower()))

    def close(item):
        words = set(WORDS.findall(str(item.get("name")).lower()))
        return len(mine & words) / len(words) if words else 0
    found = sorted(_open(), key=close, reverse=True)
    clear = bool(found) and close(found[0]) >= 0.6 and (len(found) == 1 or close(found[0]) > close(found[1]))
    return [{"id": item["id"], "name": str(item.get("name")), "platforms": _platforms(item), "likely": clear and item is found[0]} for item in found]


def _platforms(item):
    return [platform.get("platform") for platform in item.get("platforms") or []]


def turn_on(folder, target):
    """The agreement of the user for every post that Shorty publishes in this campaign from now on."""
    found = next((item for item in _open() if item["id"] == target), None)
    if not found:
        raise RewardsError("unknown_campaign", "Cette campagne n'est plus ouverte dans ta liste Content Rewards")
    return _save(folder, {"on": True, "campaign": target, "name": str(found.get("name")), "platforms": _platforms(found), "since": utc(publication_send.now()), "read_at": utc(publication_send.now())})


def turn_off(folder, why=None):
    return _save(folder, {**read_setting(folder), "on": False, "stopped": why})


def _ours(entry):
    return not entry.get("by_hand") and not entry.get("link_by_hand") and bool(entry.get("number")) and entry["visibility"] == "public"


def owed(entry, setting):
    """Whether this post is online and still to submit. The ones that were out of time before the user agreed are not concerned."""
    return _concerned(entry, setting) and entry["platform"] in setting["platforms"]


def _concerned(entry, setting):
    return (bool(setting.get("on")) and _ours(entry) and entry["state"] == "published" and limit(entry) > moment(setting["since"])
            and (entry.get("submission") or {}).get("state") in (None, "sending"))


def _end(folder, entry, setting, state, code, reason):
    before = entry.get("submission") or {}
    publication_send.keep_submission(folder, entry["key"], {**before, "campaign": before.get("campaign") or setting["campaign"], "state": state, "code": code, "reason": reason, "auto": True})


def _refresh(folder, entries, now):
    """The campaign may take a platform that it refused when the user turned it on."""
    setting = read_setting(folder)
    if not any(_concerned(entry, setting) and entry["platform"] not in setting["platforms"] and now <= limit(entry) for entry in entries) or now < moment(setting["read_at"]) + REFRESH:
        return
    try:
        found = next((item for item in _open() if item["id"] == setting["campaign"]), None)
    except RewardsError:
        return
    if read_setting(folder) == setting:  # Unless the user changed it in the meantime.
        _save(folder, {**setting, "read_at": utc(now), **({"platforms": _platforms(found)} if found else {})})


def _again(folder, entry):
    """Whether the submission just before this one was refused too. Too many clips waiting, a closed campaign and an account that is not
    linked share one code: rather than guess from its words, two refusals in a row stop the campaign."""
    tried = sorted((sent for other in read_registry(folder) if (sent := other.get("submission") or {}).get("tried_at") and other["key"] != entry["key"]), key=lambda sent: sent["tried_at"])
    since = read_setting(folder)["since"]
    return bool(tried) and tried[-1]["state"] == "refused" and tried[-1]["tried_at"] >= since


def submit_due(folder, entries, now):
    """Try once each post that is ready. Return the dates to look again."""
    moments = []
    _refresh(folder, entries, now)
    for entry in entries:
        setting = read_setting(folder)
        if not owed(entry, setting):
            continue
        now = max(now, publication_send.now())  # The post before this one may have taken two minutes.
        before, end = entry.get("submission") or {}, limit(entry)
        if now > end:
            _end(folder, entry, setting, "missed", "no_answer" if before else "too_late", None)
        elif not entry.get("url"):
            moments.append(end + timedelta(seconds=1))
        elif before and now - moment(before["tried_at"]) < AGAIN:  # Every attempt changes the registry, which calls for a new look.
            moments.append(moment(before["tried_at"]) + AGAIN)
        else:
            moments += _try(folder, entry, setting, now, end)
        if now <= (late := moment(entry.get("published_at") or entry["at"]) + LATE):
            moments.append(late + timedelta(seconds=1))
    return moments


def _try(folder, entry, setting, now, end):
    try:
        with connection() as client:
            try_once(rewards_account.KeptAccess(client), folder, entry, setting["campaign"], auto=True)
    except RewardsError as error:
        if error.code == rewards_account.SIGNED_OUT or passing(error) or error.code in ("unreadable", "too_late"):
            return [min(now + AGAIN, end + timedelta(seconds=1))]
        if error.code in CLOSED or _again(folder, entry):
            turn_off(folder, {"code": error.code, "reason": str(error)[:300], "at": utc(now)})
    return []


def _pending(entry, now):
    sent = entry.get("submission") or {}
    return sent.get("state") == "submitted" and sent.get("status") == "pending" and bool(sent.get("id")) and now - moment(sent["submitted_at"]) < REVIEWED


def read_reviews(folder, entries, now):
    """What became of the submissions that wait for a decision. Return the dates to look again."""
    waiting = [entry for entry in entries if _pending(entry, now)]
    if not waiting or not rewards_account.state()["connected"]:
        return []
    asked = min(moment(entry["submission"].get("read_at") or entry["submission"]["submitted_at"]) for entry in waiting)
    if now < asked + REVIEW:
        return [asked + REVIEW]
    try:
        with connection() as client:
            found = rewards_account.KeptAccess(client).submissions({entry["submission"]["id"] for entry in waiting})
    except RewardsError:
        found = {}  # The decision is not urgent: the next look will do.
    for entry in waiting:
        seen = found.get(entry["submission"]["id"]) or {}
        change = {"status": seen["status"], "comment": str(seen.get("review_comment") or "")[:300] or None} if isinstance(seen.get("status"), str) else {}
        publication_send.keep_submission(folder, entry["key"], {**entry["submission"], **change, "read_at": utc(now)})
    return [now + REVIEW]


def stay_awake(folder, entries, now):
    """(whether the PC must stay awake for this campaign, when it will have to)."""
    setting = read_setting(folder)
    if not setting.get("on") or not rewards_account.state()["connected"]:
        return False, None
    coming = [moment(entry["at"]) for entry in entries if _ours(entry) and entry["state"] == "scheduled" and entry["platform"] in setting["platforms"] and not entry.get("held") and moment(entry["at"]) > now - timedelta(minutes=30)]
    if any(owed(entry, setting) for entry in entries) or any(at <= now + AWAKE for at in coming):
        return True, None
    return False, min(coming) - AWAKE if coming else None
