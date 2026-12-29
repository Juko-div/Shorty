"""Send a plan that the user agreed to, then bring back the links. The user can also give the link of a clip posted by hand.

The registry is written before and after each post, so that a cut never makes a double.
"""
import re
import sys
from concurrent.futures import ThreadPoolExecutor
from datetime import datetime, timedelta, timezone
from uuid import uuid4

from filelock import FileLock, Timeout

from tools import schedchie
from tools.manifest import get_cached_file_digest, write_json
from tools.publication import BY_HAND, GONE, REGISTRY, REGISTRY_SCHEMA, clip_path, examine, last_post, moment, publications_folder, read_registry
from tools.publication_pace import FAR, LEAD, MARGIN, is_paused, next_slot, patiently, save_rhythm, utc
from tools.schedchie import SchedchieError, video_link

# After a cut, Schedchie may still be creating the post. Before this delay, not finding it proves nothing.
IN_DOUBT = timedelta(minutes=5)
UNSURE = timedelta(minutes=4)  # The same for a move: before this delay, the former date proves nothing.
OF_A_DATE = ("asked_at", "read_at", "online_at", "failed_at", "told", "error", "retried")  # What was learnt about the former date of a post.
CLOCKS = timedelta(minutes=10)  # The clock of this PC and the one of Schedchie may differ.
STATES = {"sending": "envoi à vérifier", "scheduled": "programmé", "published": "en ligne", "failed": "échec",
          "cancelled": "supprimé de Schedchie avant son départ", "missing": "introuvable dans Schedchie"}


def now():
    return datetime.now(timezone.utc)


def _say(text):
    print(text, file=sys.stderr, flush=True)


def _write(folder, change):
    """One change to the registry, on its latest content."""
    folder.mkdir(parents=True, exist_ok=True)
    with FileLock(str(folder / "registry.lock"), timeout=30):
        patiently(write_json, folder / REGISTRY, {"schema": REGISTRY_SCHEMA, "posts": change(read_registry(folder))})


def keep(folder, entry):
    """What was learnt about a post. If the user moved it in the meantime, this is about its former date and says nothing any more."""
    def change(posts):
        known = [post.get("key") for post in posts]
        return [{**entry, **_submitted(post)} if post.get("key") == entry["key"] and post.get("steered") == entry.get("steered") else post
                for post in posts] + ([] if entry["key"] in known else [entry])
    _write(folder, change)


def replace(folder, entry):
    """The same when the user moves the post: it wins over what was being learnt."""
    _write(folder, lambda posts: [{**entry, **_submitted(post)} if post.get("key") == entry["key"] else post for post in posts])


def _submitted(post):
    """The registry knows best: `entry` may have been read before the post was submitted to Content Rewards."""
    return {"submission": post["submission"]} if "submission" in post else {}


def keep_submission(folder, key, submission):
    _write(folder, lambda posts: [{**post, "submission": submission} if post.get("key") == key else post for post in posts])


def _forget(folder, entry):
    _write(folder, lambda posts: [post for post in posts if post.get("key") != entry["key"]])


def _settle(folder, entry, certain=False):
    """An attempt without an answer: ask Schedchie whether the post exists. Return its state, or None when it was never made."""
    number = schedchie.find_post(entry["media"], utc(moment(entry["tried_at"]) - CLOCKS))
    if number:
        entry.update(state="scheduled", number=number)
        keep(folder, entry)
    elif certain or now() - moment(entry["tried_at"]) > IN_DOUBT:
        _forget(folder, entry)
        return None
    return entry["state"]


def _account_problems(leaving):
    known = schedchie.accounts()
    for item in leaving:
        post = item["post"]
        account = known.get(post["account"])
        if account is None or account.get("platform") != post["platform"]:
            yield "unknown_account", f"Compte {post['platform']} absent de Schedchie : {post['account']}", post["id"]
        elif account.get("publishBlocked") or not account.get("connected", True) or (account.get("health") or {}).get("status", "active") != "active":
            yield "blocked_account", f"Schedchie ne peut pas publier sur {account.get('username')} : le reconnecter", post["id"]
        else:
            item["account_name"] = str(account.get("username"))
        if post["platform"] == "tiktok" and post["paid_partnership"] == "settings":
            yield "unverified_partnership", "Cet outil Schedchie ne dit pas comment déclarer un partenariat sur TikTok", post["id"]


def _not_paused(folder, account):
    if is_paused(folder, account):
        raise SchedchieError("paused", "La campagne ou ce compte vient d'être mis en pause : la reprendre, puis relancer l'envoi", certain=True)


def _send(folder, item, begun):
    """Upload one clip and schedule its post, whose date is then in item["at"]. Raise SchedchieError otherwise."""
    post, clip, pace = item["post"], clip_path(item["post"]["clip"]), item["pace"]
    _not_paused(folder, post["account"])
    if not pace and moment(post["at"]) <= now():
        raise SchedchieError("too_late", f"L'heure du post est passée pendant l'envoi : {post['at']}", certain=True, stop=False)
    if not clip.is_file() or get_cached_file_digest(clip) != item["sha256"]:
        raise SchedchieError("clip_changed", "Le clip a changé depuis le contrôle", certain=True, stop=False)
    media = schedchie.upload(clip)
    _not_paused(folder, post["account"])
    if item["held"]:
        item["at"] = utc(now() + FAR)
    elif pace:  # Counted from what really left, once the upload is over: a cut or a slow upload moves what follows.
        item["at"] = utc(next_slot(pace, post["platform"], last_post(read_registry(folder), post["account"]), max(begun + LEAD, now() + MARGIN)))
    entry = {"key": uuid4().hex, "plan": item["plan"], "post": post["id"], "content": item["content"], "clip": post["clip"], "sha256": item["sha256"],
             "platform": post["platform"], "account": post["account"], "account_name": item["account_name"], "visibility": post["visibility"],
             "at": utc(moment(item["at"])), "state": "sending", "media": media["gcsObjectName"], "tried_at": utc(now()),
             **({"held": True} if item["held"] else {})}
    keep(folder, entry)
    try:
        entry["number"] = schedchie.schedule({**post, "at": entry["at"]}, media)
    except SchedchieError as error:
        if _settle(folder, entry, error.certain) == "scheduled":
            return
        raise
    entry["state"] = "scheduled"
    keep(folder, entry)


def _report(path, errors=()):
    report, _, leaving = examine(path, now())
    report["errors"] = list(errors)
    report["sent"] = sum(item["sent"] for item in leaving)
    report["done"] = bool(leaving) and report["sent"] == len(leaving)
    return report


def _refuse(report, code, message, posts=()):
    report["problems"].append({"code": code, "message": message, "posts": list(posts)})
    report.update(ready=False, errors=[], sent=sum(post["sent"] for post in report["calendar"]), done=False)
    return report


def send_plan(path, approved):
    """Schedule every post of the plan. `approved` is the fingerprint of what the user agreed to. Run it again to resume."""
    report, folder, leaving = examine(path, now())
    if not leaving:
        return _refuse(report, "nothing_to_send", "Le plan ne peut pas être lu")
    if approved != report["fingerprint"]:
        return _refuse(report, "not_approved", "Le plan ou un clip a changé depuis l'accord : montrer à nouveau le calendrier et redemander l'accord")
    if any(problem["code"] == "unreadable_registry" for problem in report["problems"]):
        return _refuse(report, "nothing_to_send", "Le registre doit être réparé avant tout envoi")
    folder.mkdir(parents=True, exist_ok=True)
    try:
        with FileLock(str(folder / "send.lock"), timeout=0):
            return _send_all(path, approved, folder)
    except Timeout:
        return _refuse(report, "already_sending", "Un envoi de cette campagne est déjà en cours")


def _send_all(path, approved, folder):
    errors, begun = [], now()

    def failed(posts, error):
        errors.append({"posts": posts, "code": error.code, "message": str(error)})

    try:
        for entry in read_registry(folder):
            if entry["state"] == "failed" and entry.get("number"):
                keep(folder, follow(entry))  # Retried in Schedchie since then, it may be online.
            if entry["state"] == "sending" and _settle(folder, entry) == "sending":
                failed([entry["post"]], SchedchieError("in_doubt", "Post coupé pendant son envoi : relancer dans 5 minutes pour savoir s'il existe"))
        report, _, leaving = examine(path, now())  # Another run may have changed the registry, or the plan, meanwhile.
        if report["fingerprint"] != approved:
            return _refuse(report, "not_approved", "Le plan ou un clip a changé pendant l'envoi : redemander l'accord")
        doubtful = {name for error in errors for name in error["posts"]}
        waiting = [item for item in leaving if not item["sent"] and not (item["entry"] and item["post"]["id"] in doubtful)]
        if not report["ready"]:
            return {**_report(path, errors), "done": False}
        problems = list(_account_problems(waiting)) if waiting else []
    except SchedchieError as error:
        failed([], error)
        return _report(path, errors)
    if problems:
        for code, message, name in problems:
            _refuse(report, code, message, [name])
        return report
    if waiting and report["pace"]:  # The page of the campaign shows what the user just agreed to.
        save_rhythm(folder, {item["post"]["account"]: report["pace"]["every_minutes"][item["post"]["platform"]] for item in waiting})
    for number, item in enumerate(sorted(waiting, key=lambda item: (item["held"], moment(item["at"]) if item["at"] else begun)), 1):
        name = item["post"]["id"]
        _say(f"{number}/{len(waiting)} · {name} : envoi de la vidéo")
        try:
            _send(folder, item, begun)
            _say(f"{number}/{len(waiting)} · {name} : " + ("en attente, sans heure" if item["held"] else f"programmé pour {item['at']}"))
        except SchedchieError as error:
            failed([name], error)
            _say(f"{number}/{len(waiting)} · {name} : {error}")
            if error.stop:
                break
    return _report(path, errors)


def _values(data, names):
    """Every value held under one of these names, wherever it is in the answer."""
    if isinstance(data, dict):
        yield from (value for name, value in data.items() if name in names)
        data = list(data.values())
    for item in data if isinstance(data, list) else ():
        yield from _values(item, names)


def follow(entry):
    """What became of a scheduled post."""
    post, moving = schedchie.get_post(entry["number"]), entry.get("moving")
    reserves = [moment(date["at"]) for date in (entry, moving) if date and date.get("held")]
    entry = {name: value for name, value in entry.items() if name not in ("moving", "held")}
    if post is None:
        return {**entry, "state": "cancelled" if moment(entry["at"]) > now() else "missing"}
    entry = {name: value for name, value in entry.items() if name != "error"}  # A post started again may have repaired it.
    changes, results = {}, post.get("publishResults") or []
    if post.get("scheduledTime"):
        changes["at"] = post["scheduledTime"]  # It may have been moved in Schedchie.
        if moving and moment(post["scheduledTime"]) == moment(moving["at"]):  # What was known concerned its former date.
            entry = {name: value for name, value in entry.items() if name not in OF_A_DATE}
            if moving.get("retried"):
                entry["retried"] = moving["retried"]
    # A first comment that did not go out, for example. This readback fails even on a good video.
    steps = [str(step.get("step")) for step in post.get("postPublishSteps") or [] if isinstance(step, dict) and step.get("ok") is False]
    changes["warnings"] = [step for step in steps if step != "youtube_readback"]
    if post.get("successCount"):
        changes["state"] = "published"
        links = [url for url in _values(results, ("url", "permalink", "publicUrl", "shareUrl")) if schedchie.is_link(entry["platform"], url)]
        videos = [name for name in _values(results, ("videoId",)) if isinstance(name, str) and re.fullmatch(r"[\w-]{11}", name)]
        if links:
            changes["url"] = links[0]
        elif entry["platform"] == "youtube" and videos:
            changes["url"] = f"https://www.youtube.com/watch?v={videos[0]}"
        elif None in _values(results, ("publicUrl",)):
            changes["no_link"] = True  # TikTok never gives the address of some posts.
    elif post.get("failureCount") or post.get("processingStatus") == "failed":
        reasons = [text for text in _values(results, ("error", "message", "reason")) if isinstance(text, str)]
        changes.update(state="failed", error=reasons[0][:300] if reasons else "Schedchie ne donne pas la raison")
    else:
        changes["state"] = "scheduled"
        if moment(changes.get("at") or entry["at"]) in reserves:
            changes["held"] = True
    if moving and changes["state"] != "published" and moment(changes.get("at") or entry["at"]) != moment(moving["at"]) and now() - moment(moving["asked_at"]) < UNSURE:
        changes["moving"] = moving  # Schedchie may still be doing it.
    return {**entry, **changes}


def seen_online(entry, known):
    """Whether a video came out on the account at the hour of a post that failed: Schedchie may be wrong, and a second try would make a double.

    `known` holds the numbers of the other posts."""
    at = moment(entry["at"])
    for item in schedchie.account_posts(entry["account"], max(0, (now() - at).days) + 2):
        date = moment(str(item.get("publishedAt")))
        if item.get("postId") == entry["number"] or (item.get("postId") not in known and date and at - timedelta(minutes=2) <= date <= at + timedelta(minutes=20)):
            return True
    return False


def add_live_links(entries):
    """Look for the links on the platforms themselves, for the posts whose answer did not give one. Return those posts.

    One question per account, answered at once. The second one, limited to one answer every 30 minutes, is only for what is still missing."""
    without = [entry for entry in entries if entry["state"] == "published" and not entry.get("url") and not entry.get("no_link")]
    since = min((moment(entry["at"]) - timedelta(days=1) for entry in without), default=None)

    def complete(live):
        for entry in without:
            url, date = live.get(entry["number"], (None, None))
            if not entry.get("url") and schedchie.is_link(entry["platform"], url):
                entry.update(url=url, published_at=date or entry["at"])

    for account in dict.fromkeys(entry["account"] for entry in without):
        try:
            complete(schedchie.account_links(account, min(366, (now() - since).days + 1)))
        except SchedchieError as error:
            if error.stop:
                raise
    if any(not entry.get("url") for entry in without):
        complete(schedchie.live_links(since.strftime("%Y-%m-%d")))
    return without


def _keep_until(entry, days):
    if entry["state"] != "published" or not isinstance(days, int):
        return None
    return (moment(entry.get("published_at") or entry["at"]) + timedelta(days=days)).strftime("%Y-%m-%d")


def add_link(folder, clip, file, url):
    """Keep the link of a clip that the user posted without Shorty. `clip` is its name in the registry. Return the key to undo it."""
    found = video_link(url)
    if not found:
        raise ValueError("not_a_video")
    (platform, link, account), sha256 = found, get_cached_file_digest(file)
    same = [entry for entry in read_registry(folder) if entry["platform"] == platform and entry["state"] not in GONE]
    if any(entry.get("url") == link for entry in same):
        raise ValueError("known_link")
    # A post of Shorty that is online without a link: TikTok never gives some of them.
    entry = next((entry for entry in same if entry["sha256"] == sha256 and entry["state"] == "published" and not entry.get("url")), None)
    if entry:
        entry = {**entry, "url": link, "link_by_hand": True}
    else:
        entry = {"key": uuid4().hex, "plan": None, "post": None, "clip": clip, "sha256": sha256, "platform": platform, "account": BY_HAND,
                 "account_name": account, "visibility": "public", "at": utc(now()), "state": "published", "url": link, "by_hand": True}
    keep(folder, entry)
    return entry["key"]


def remove_link(folder, key):
    """Take back a link given by hand. A post made by Shorty stays in the registry."""
    entry = next((entry for entry in read_registry(folder) if entry.get("key") == key), {})
    if entry.get("by_hand"):
        _forget(folder, entry)
    elif entry.get("link_by_hand"):
        keep(folder, {name: value for name, value in entry.items() if name not in ("url", "link_by_hand")})


def _table(campaign, posts):
    def cell(text):
        return str(text or "").replace("|", "\\|").replace("\n", " ")

    lines = [f"# Publications · {campaign}", "", "Écrit par `shorty.py publish links`. Heures en UTC.", "",
             "| Clip | Plateforme | Compte | Date | État | Lien | En ligne jusqu'au |", "|---|---|---|---|---|---|---|"]
    for post in posts:
        link = post["url"] or ("à copier depuis TikTok" if post["no_link"] else "")
        lines.append("| " + " | ".join(cell(text) for text in (clip_path(post["clip"]).stem, post["platform"], post["account"], post["at"] and post["at"][:16].replace("T", " "),
                                                                "en attente, sans heure" if post["held"] else STATES.get(post["state"], post["state"]), link, post["keep_until"])) + " |")
    return "\n".join(lines) + "\n"


def collect_links(campaign):
    """Ask Schedchie what became of each post, keep it in the registry, and write the table of links."""
    profile, folder = publications_folder(campaign)
    errors, entries = [], read_registry(folder)
    try:
        if any(entry["state"] == "sending" for entry in entries):
            try:
                with FileLock(str(folder / "send.lock"), timeout=0):
                    for entry in entries:
                        if entry["state"] == "sending":
                            _settle(folder, entry)
            except Timeout:
                pass  # They are being sent right now.
            entries = read_registry(folder)
        followed = [entry for entry in entries if entry.get("number") and (entry["state"] in ("scheduled", "missing", "failed") or
                                                                           entry["state"] == "published" and not entry.get("url") and not entry.get("no_link"))]
        with ThreadPoolExecutor(4) as pool:
            followed = list(pool.map(follow, followed))
        for entry in followed:  # What is known so far stays, even if the next question fails.
            keep(folder, entry)
        add_live_links(followed)
        for entry in followed:
            keep(folder, entry)
    except SchedchieError as error:
        errors.append({"code": error.code, "message": str(error)})
    rules = profile["rules"] if isinstance(profile.get("rules"), dict) else {}
    days = rules.get("keep_post_days", profile.get("keep_post_days"))
    posts = [{"id": entry.get("post"), "clip": entry["clip"], "platform": entry["platform"], "account": entry.get("account_name") or entry["account"],
              "visibility": entry["visibility"], "at": None if entry.get("held") else entry.get("at"), "held": bool(entry.get("held")), "state": entry["state"], "url": entry.get("url"),
              "no_link": bool(entry.get("no_link")), "keep_until": _keep_until(entry, days), "error": entry.get("error") if entry["state"] == "failed" else None,
              "warnings": entry.get("warnings") or []}
             for entry in sorted(read_registry(folder), key=lambda entry: entry.get("at") or "")]
    table = folder / "LINKS.md"
    if posts:
        table.write_text(_table(campaign, posts), encoding="utf-8")
    return {"campaign": campaign, "posts": posts, "links": [post["url"] for post in posts if post["url"]],
            "waiting": sum(post["state"] in ("sending", "scheduled") and not post["held"] or post["state"] == "published" and not post["url"] and not post["no_link"] for post in posts),
            "table": str(table) if posts else None, "errors": errors}

