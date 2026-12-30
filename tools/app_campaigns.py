"""What the page « Campaigns » of the application shows: the clips of each campaign, where they were posted and their links.

The clips are those of the gallery. The posts come from the registry of each campaign: Schedchie is not asked anything here.
"""
import json
from pathlib import Path

from tools import auto_submission, rewards_account
from tools.publication import PlanError, REGISTRY, read_registry
from tools.publication_pace import paused_accounts, read_pause, read_rhythm
from tools.publication_views import of_post

STAGES = {"sending": "scheduled", "scheduled": "scheduled", "published": "posted", "failed": "failed", "missing": "failed"}


def read(file, kind=dict):
    try:
        data = json.loads(file.read_text(encoding="utf-8"))
        return data if isinstance(data, kind) else kind()
    except (OSError, ValueError):  # Absent, or being written.
        return kind()


def folders(home):
    """{id: (name, folder of the publications)} of every campaign that has a profile."""
    places = {file.stem: (file, file.with_suffix("")) for file in sorted((home / "campaigns").glob("*.json"))}
    places.update((file.parent.name, (file, file.parent)) for file in sorted((home / "campaigns").glob("*/profile.json")))
    return {name: (read(file).get("name") or name, folder / "publications") for name, (file, folder) in places.items()}


def _identity(file):
    """The same for two names of one file: a delivery folder holds links to the clips of the gallery."""
    try:
        state = file.stat()
    except OSError:  # The clip was removed, its post stays.
        return str(file)
    return state.st_dev, state.st_ino


def _planned(folder):
    """The clips that the plans of a campaign want to post."""
    for file in sorted(folder.glob("*/plan.json")):
        posts = read(file).get("posts")
        yield from (post["clip"] for post in posts if isinstance(post, dict) and isinstance(post.get("clip"), str)) if isinstance(posts, list) else ()


def _submission(entry, setting):
    """What to say about Content Rewards, or None when this post does not concern it."""
    sent = entry.get("submission") or {}
    if auto_submission.owed(entry, setting):
        return {"state": "waiting", "reason": None}
    if not sent.get("state"):
        return None
    status = {"approved": "approved", "rejected": "rejected"}.get(sent.get("status"))
    return {"state": status or sent["state"], "reason": sent.get("comment") if status else sent.get("reason"), "code": sent.get("code")}


def _post(entry, views, setting=None):
    by_hand = bool(entry.get("by_hand"))
    return {"key": entry.get("key"), "platform": entry["platform"], "account_id": None if by_hand else entry["account"], "account": entry.get("account_name") or (None if by_hand else entry["account"]),
            "at": entry.get("published_at") or entry.get("at"), "state": entry["state"], "url": entry.get("url"), "no_link": bool(entry.get("no_link")), "held": bool(entry.get("held")), "unsure": bool(entry.get("moving")),
            "again": bool(entry.get("retried")), "seen": bool((entry.get("retried") or {}).get("seen")),
            "by_hand": by_hand or bool(entry.get("link_by_hand")), "error": entry.get("error") if entry["state"] == "failed" else None,
            "private": entry["visibility"] == "private", "submission": _submission(entry, setting or {}), "views": of_post(views, entry) if entry["state"] == "published" else None}


def _stages(posts):
    """Where a clip appears. A private trial does not make it posted, and a post removed before it went out leaves it to post."""
    seen = {"reserve" if post["held"] else STAGES[post["state"]] for post in posts if not post["private"] and post["state"] in STAGES}
    return sorted(seen | (set() if seen & {"scheduled", "reserve", "posted"} else {"todo"}))


def _latest(shown):
    """The clips that have a post come first, the latest one on top. The others keep the order of the gallery."""
    return max((post["at"] or "" for post in shown[1]), default="")


def campaigns(home, clips, views=None):
    """Every campaign that has clips or posts, in the order of the gallery. `views` is what publication_views knows."""
    shown, owner = {}, {}
    for clip in clips:
        for version in clip["versions"]:
            owner[_identity(home / version["file"])] = clip
        if not clip["trial"]:
            shown.setdefault(clip["campaign"], {})[clip["id"]] = (clip, [])
    known, errors, rhythms, pauses, stopped = folders(home), {}, {}, {}, {}
    settings, account = {name: auto_submission.read_setting(folder) for name, folder in known.values()}, rewards_account.state()
    for name, folder in known.values():
        if not folder.is_dir():
            continue
        try:
            sent = read_registry(folder) if (folder / REGISTRY).exists() else []
        except PlanError:
            sent, errors[name] = [], True
        rhythms[name] = {entry["account"]: read_rhythm(folder, entry["platform"], entry["account"]) for entry in sent if not entry.get("by_hand")}
        pauses[name], stopped[name] = read_pause(folder), {account: {"since": pause.get("since")} for account, pause in paused_accounts(folder).items()}
        for file, entry in [*((file, None) for file in _planned(folder)), *((entry["clip"], entry) for entry in sent)]:
            clip = owner.get(_identity(home / file))
            if clip is None and entry is None:
                continue
            clip = clip or {"id": f"gone {file}", "gone": True, "versions": [{"file": file, "title": Path(file).stem.replace("_", " ")}]}
            posts = shown.setdefault(name, {}).setdefault(clip["id"], (clip, []))[1]
            if entry:
                posts.append(_post(entry, views or {}, settings.get(name, {})))
    ids = {name: number for number, (name, _) in known.items()}
    return [{"id": ids.get(name), "name": name, "unreadable": name in errors, "rhythms": rhythms.get(name, {}), "read": {account: {"at": views[account].get("read_at"), "error": views[account].get("error")} for account in rhythms.get(name, {}) if account in (views or {})},
             "rewards": {**{key: settings.get(name, {}).get(key) for key in ("on", "campaign", "name", "platforms", "stopped")}, "account": account},
             "paused": pauses.get(name) and {"since": pauses[name]["since"]}, "paused_accounts": stopped.get(name, {}), "clips": [
        {"id": clip["id"], "gone": bool(clip.get("gone")), "title": clip["versions"][0]["title"], "file": clip["versions"][0]["file"],
         "picture": clip["versions"][0].get("picture"), "posts": sorted(posts, key=lambda post: post["at"] or ""), "stages": _stages(posts)}
        for clip, posts in sorted(found.values(), key=_latest, reverse=True)]} for name, found in shown.items()]
