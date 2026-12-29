"""The plan written by shorty-publisher, read and checked before anything leaves. Nothing here calls Schedchie."""
import hashlib
import json
import os
import re
from datetime import datetime, timezone
from pathlib import Path

from tools.campaign import load_campaign_profile
from tools.manifest import get_cached_file_digest
from tools.publication_pace import LEAD, is_paused, next_slot, utc

ROOT = Path(__file__).resolve().parents[1]
SCHEMA = "shorty.publication/v1"
REGISTRY = "registry.json"  # In campaigns/<id>/publications/: every post that left, all plans together.
REGISTRY_SCHEMA = "shorty.publications/v1"
# A title counts characters, a YouTube description counts bytes.
LIMITS = {"youtube": {"title": 100, "text": 5000}, "tiktok": {"text": 2200, "hashtags": 5}, "instagram": {"text": 2200, "hashtags": 5}}
PLACES = ("title", "text", "first_line", "first_hashtag", "first_comment")
GONE = ("failed", "cancelled")  # These posts never went out: their clip is free again.
BY_HAND = "by-hand"  # The account of a post that the user made without Shorty: its real number is unknown.
HASHTAG = re.compile(r"(?<!\w)#\w+")


class PlanError(ValueError):
    """The file cannot be used at all. `reasons` lists everything that is wrong with it."""

    def __init__(self, reasons):
        super().__init__(" ; ".join(reasons))
        self.reasons = reasons


def _text(value):
    return isinstance(value, str) and bool(value.strip())


def _text_or_null(value):
    return value is None or isinstance(value, str)


def _words(value):
    return isinstance(value, list) and all(_text(item) for item in value)


def _count(value):
    return isinstance(value, int) and not isinstance(value, bool) and value >= 0


def _one_of(*names):
    def known(value):
        return isinstance(value, str) and value in names
    known.wanted = "attend " + ", ".join(names)
    return known


def _is(kind):
    return lambda value: isinstance(value, kind)


PLAN = {"schema": _one_of(SCHEMA), "campaign": _text, "platforms": _is(dict), "posts": _is(list), "questions": _is(list)}
PACE = {"every_minutes": lambda value: isinstance(value, dict) and all(name in LIMITS and _count(minutes) for name, minutes in value.items()),  # 0: in reserve, the user says when each one leaves.
        "us_day": _is(bool)}
PLATFORM = {"allowed": _is(bool), "rules": _is(list)}
RULE = {"id": _text, "rule": _text, "check": _is(list)}
CHECK = {"in": _one_of(*PLACES)}
CHECK_OPTIONS = {"must": _words, "must_not": _words, "max_length": _count, "max_hashtags": _count}
POST = {"id": _text, "clip": _text, "platform": _one_of(*LIMITS), "account": _text_or_null, "title": _text_or_null, "text": _is(str),
        "first_comment": _text_or_null, "visibility": _one_of("public", "unlisted", "private"),
        "paid_partnership": _one_of("settings", "manual", "none"), "at": _text_or_null, "rules": _is(list)}
JUDGED = {"rule": _text, "state": _one_of("ok", "fixed", "ask", "manual")}
QUESTION = {"id": _text, "blocking": _is(bool), "question": _text, "posts": _words}
ANSWER = {"answer": _text_or_null}
POSTED = {"clip": _text, "sha256": _text, "platform": _one_of(*LIMITS), "account": _text, "visibility": _text, "state": _text}


def _faults(where, data, fields, options=None, closed=False):
    if not isinstance(data, dict):
        return [f"{where} : un objet est attendu"]
    options = options or {}
    found = [f"{where}.{name} : absent" for name in fields if name not in data]
    found += [f"{where}.{name} : {getattr(valid, 'wanted', 'valeur incorrecte')}" for name, valid in {**fields, **options}.items()
              if name in data and not valid(data[name])]
    # A misspelt check would pass without having checked anything.
    return found + ([f"{where}.{name} : inconnu" for name in data if name not in fields and name not in options] if closed else [])


def _twice(where, items):
    names = [item["id"] for item in items if isinstance(item, dict) and _text(item.get("id"))]
    return [f"{where} : « {name} » apparaît deux fois" for name in dict.fromkeys(names) if names.count(name) > 1]


def _load(path):
    try:
        return json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except OSError as error:
        raise PlanError([f"Fichier illisible : {path} ({error.strerror})"]) from None
    except ValueError as error:
        raise PlanError([f"JSON illisible : {path} ({error})"]) from None


def _sheet_faults(where, sheet):
    faults = _faults(where, sheet, PLATFORM)
    if faults:
        return faults
    for number, rule in enumerate(sheet["rules"]):
        wrong = _faults(f"{where}.rules[{number}]", rule, RULE)
        faults += wrong
        for item in [] if wrong else rule["check"]:
            faults += _faults(f"{where}.{rule['id']}.check", item, CHECK, CHECK_OPTIONS, closed=True)
    return faults + _twice(f"{where}.rules", sheet["rules"])


def read_plan(path):
    """The plan, sure to have every field that Shorty uses, with the right kind of value."""
    plan = _load(path)
    faults = _faults("plan", plan, PLAN)
    if faults:
        raise PlanError(faults)
    for name, sheet in plan["platforms"].items():
        faults += [f"platforms.{name} : plateforme inconnue, attend {', '.join(LIMITS)}"] if name not in LIMITS else []
        faults += _sheet_faults(f"platforms.{name}", sheet)
    for number, post in enumerate(plan["posts"]):
        wrong = _faults(f"posts[{number}]", post, POST)
        faults += wrong
        for item in [] if wrong else post["rules"]:
            faults += _faults(f"posts[{number}].rules", item, JUDGED)
    for number, question in enumerate(plan["questions"]):
        faults += _faults(f"questions[{number}]", question, QUESTION, ANSWER)
    faults += _twice("posts", plan["posts"])
    if plan.get("pace") is not None:
        wrong = _faults("pace", plan["pace"], PACE, closed=True)
        used = dict.fromkeys(post["platform"] for post in plan["posts"] if not _faults("", post, POST))
        faults += wrong or [f"pace.every_minutes.{name} : absent" for name in used if name not in plan["pace"]["every_minutes"]]
    if not plan["posts"]:
        faults.append("plan.posts : aucun post")
    known = {post["id"] for post in plan["posts"] if isinstance(post, dict) and _text(post.get("id"))}
    faults += [f"questions.{question['id']} : post inconnu « {post} »" for question in plan["questions"] if not _faults("", question, QUESTION)
               for post in question["posts"] if post not in known]
    if faults:
        raise PlanError(faults)
    return plan


def read_registry(folder):
    """Posts already sent for this campaign. An unreadable file is an error: it would hide a double."""
    path = Path(folder) / REGISTRY
    if not path.exists():
        return []
    data = _load(path)
    faults = _faults("registre", data, {"schema": _one_of(REGISTRY_SCHEMA), "posts": _is(list)})
    for number, post in enumerate([] if faults else data["posts"]):
        faults += _faults(f"registre.posts[{number}]", post, POSTED)
    if faults:
        raise PlanError(faults)
    return data["posts"]


def clip_path(clip):
    """A clip of the plan is relative to the repository, or absolute."""
    return (ROOT / clip).resolve()


def _origin(clip):
    """A corrected clip (corrections/NAME_v2.mp4) counts as the clip that it corrects."""
    path = clip_path(clip)
    corrected = re.fullmatch(r"(.+)_v\d+", path.stem)
    if path.parent.name == "corrections" and corrected:
        path = path.parent.parent / (corrected[1] + path.suffix)
    return os.path.normcase(path)


def _units(text):
    """Length as the platforms count it: an emoji is worth two."""
    return len(text.encode("utf-16-le", "surrogatepass")) // 2


def _has(word, text):
    """The whole word or mention. @greglav is not in @GregLavI, nor @the.room in @the.room.podcast."""
    before = r"(?<!\w)" if re.match(r"[\w@#]", word) else ""
    after = (r"(?![.-]?\w)" if word.startswith("@") else r"(?!\w)") if re.search(r"\w$", word) else ""
    return bool(re.search(before + re.escape(word) + after, text, re.I))


def _part(post, place):
    text = post["text"]
    if place == "first_line":
        return text.split("\n", 1)[0]
    if place == "first_hashtag":
        found = HASHTAG.search(text)
        return found.group() if found else ""
    return post[place] or ""


def _rules(post, sheet, open_questions):
    """Every rule was judged, and what a machine can verify is true."""
    judged = [item["rule"] for item in post["rules"]]
    wanted = [rule["id"] for rule in sheet["rules"]]
    for name in wanted:
        if judged.count(name) != 1:
            yield "unjudged_rule", f"Règle « {name} » : {'jugée plusieurs fois' if name in judged else 'non jugée'}"
    for name in judged:
        if name not in wanted:
            yield "unjudged_rule", f"Règle « {name} » : absente des règles de la plateforme"
    asked = any(not question["posts"] or post["id"] in question["posts"] for question in open_questions)
    for item in post["rules"]:
        if item["state"] == "ask" and not asked:
            yield "unjudged_rule", f"Règle « {item['rule']} » : à trancher, mais aucune question ne la pose"
    for rule in sheet["rules"]:
        for item in rule["check"]:
            place, text = item["in"], _part(post, item["in"])
            for word in item.get("must", []):
                if not _has(word, text):
                    yield "rule_broken", f"Règle « {rule['id']} » : « {word} » manque dans {place}"
            for word in item.get("must_not", []):
                if _has(word, text):
                    yield "rule_broken", f"Règle « {rule['id']} » : « {word} » ne doit pas être dans {place}"
            if "max_length" in item and _units(text) > item["max_length"]:
                yield "too_long", f"Règle « {rule['id']} » : {place} dépasse {item['max_length']} caractères"
            if "max_hashtags" in item and len(HASHTAG.findall(text)) > item["max_hashtags"]:
                yield "too_many_hashtags", f"Règle « {rule['id']} » : plus de {item['max_hashtags']} hashtags dans {place}"


def _platform(post):
    """Limits of the platform, whatever the plan says."""
    name, title, text = post["platform"], post["title"], post["text"]
    limits = LIMITS[name]
    if post["paid_partnership"] == "settings" and name != "tiktok":
        yield "invalid_partnership", f"Schedchie ne sait pas déclarer un partenariat sur {name} : à régler à la main"
    if name == "youtube":
        if not _text(title) or _units(title) > limits["title"] or set("<>") & set(title):
            yield "invalid_title", f"YouTube veut un titre de {limits['title']} caractères au plus, sans < ni >"
        if len(text.encode("utf-8", "surrogatepass")) > limits["text"]:
            yield "too_long", f"Description YouTube de plus de {limits['text']} octets"
        return
    if title is not None:
        yield "invalid_title", f"Pas de titre sur {name} : le texte serait perdu"
    if _units(text) > limits["text"]:
        yield "too_long", f"Légende {name} de plus de {limits['text']} caractères"
    if len(HASHTAG.findall(text)) > limits["hashtags"]:
        yield "too_many_hashtags", f"Plus de {limits['hashtags']} hashtags sur {name}"
    if name == "tiktok" and post["visibility"] == "unlisted":
        yield "invalid_visibility", "TikTok n'a pas de vidéo non répertoriée"
    if post["visibility"] != "public" and (name == "instagram" or post["paid_partnership"] != "none"):
        yield "invalid_visibility", ("Instagram ne publie qu'en public" if name == "instagram" else "TikTok refuse un post de marque privé")


def _listed(value):
    return [str(item) for item in value] if isinstance(value, list) else [value] if isinstance(value, str) else []


def _campaign(post, profile):
    """What the profile says, even when the plan forgot it."""
    rules = profile["rules"] if isinstance(profile.get("rules"), dict) else {}
    name, text = post["platform"], "\n".join(filter(None, (post["title"], post["text"])))
    allowed = _listed(rules.get("platforms"))
    if allowed and not any(name in item.lower() for item in allowed):
        yield "platform_refused", f"Le profil de la campagne n'autorise pas {name}"
    by_platform = profile["mentions_platforms"] if isinstance(profile.get("mentions_platforms"), dict) else {}
    own = _listed(by_platform.get(name)) if by_platform else _listed(profile.get("mentions"))
    for word in own:
        if not _has(word, text):
            yield "missing_mention", f"Mention de la campagne absente sur {name} : {word}"
    if name in by_platform:
        known = {word.casefold() for word in own}
        for word in dict.fromkeys(word for other in by_platform.values() for word in _listed(other)):
            if word.casefold() not in known and _has(word, text):
                yield "foreign_mention", f"{word} est la mention d'une autre plateforme, pas de {name}"
    for word in _listed(rules.get("required_hashtags")):
        if not _has(word, text):
            yield "missing_hashtag", f"Hashtag obligatoire absent : {word}"


def moment(text):
    """The date as a moment in time, or None when it is unreadable or has no time zone."""
    try:
        at = datetime.fromisoformat(text.replace("Z", "+00:00"))
    except ValueError:
        return None
    return at if at.tzinfo else None


def _moment(post, now, pace):
    if pace:
        return [("invalid_date", f"Le rythme du plan fixe les heures, « at » doit rester vide : {post['at']}")] if post["at"] is not None else []
    if post["at"] is None:
        return [("invalid_date", "Aucune date")]
    at = moment(post["at"])
    if at is None:
        return [("invalid_date", f"Date illisible ou sans fuseau : {post['at']}, attend 2026-12-28T17:00:00Z")]
    return [("past_date", f"Date passée : {post['at']}")] if at <= now else []


def doubles(post, earlier, sent):
    """The same clip twice on one account, in this plan or already sent. A failed post or a private trial does not count."""
    if post["account"] is None:
        return
    place, origin = (post["platform"], post["account"]), _origin(post["clip"])
    for other in earlier:
        if (other["platform"], other["account"]) == place and _origin(other["clip"]) == origin:
            yield "duplicate", f"Même clip et même compte que le post « {other['id']} » de ce plan"
    path = clip_path(post["clip"])
    for other in sent:
        if (other["platform"], other["account"]) == place and other["state"] not in GONE and other["visibility"] != "private" and (
                _origin(other["clip"]) == origin or (path.is_file() and get_cached_file_digest(path) == other["sha256"])):
            yield "duplicate", "Clip déjà programmé ou publié sur ce compte"
            return


def _by_hand(post, sent):
    """A clip that the user posted without Shorty, on an account that only they can name."""
    path = clip_path(post["clip"])
    return any(other["platform"] == post["platform"] and other["account"] == BY_HAND and (
        _origin(other["clip"]) == _origin(post["clip"]) or (path.is_file() and get_cached_file_digest(path) == other["sha256"])) for other in sent)


def _post(post, plan, profile, open_questions, now):
    if not clip_path(post["clip"]).is_file():
        yield "missing_clip", f"Fichier absent : {post['clip']}"
    if not _text(post["account"]):
        yield "missing_account", f"Aucun compte {post['platform']} choisi"
    sheet = plan["platforms"].get(post["platform"])
    if sheet is None or not sheet["allowed"]:
        yield "platform_refused", f"{post['platform']} : {'aucune règle dans le plan' if sheet is None else 'refusée par le plan'}"
    if sheet is not None:
        yield from _rules(post, sheet, open_questions)
    yield from _platform(post)
    yield from _campaign(post, profile)
    yield from _moment(post, now, plan.get("pace"))


def publications_folder(campaign):
    """The profile of a campaign, and the folder that holds its plans, its registry and its links."""
    profile = load_campaign_profile(campaign)
    path = Path(profile["_file_path"])
    return profile, (path.parent if path.name == "profile.json" else path.with_suffix("")) / "publications"


def _hash(data):
    return hashlib.sha256(json.dumps(data, ensure_ascii=False, sort_keys=True).encode("utf-8", "surrogatepass")).hexdigest()


def _leaving(plan, folder, path, sent):
    """Each post with what leaves of it, and what the registry already knows about it."""
    path = Path(path).resolve()
    name = path.relative_to(folder.resolve()).as_posix() if path.is_relative_to(folder.resolve()) else str(path)
    known = {entry["post"]: entry for entry in sent if entry.get("plan") == name and entry["state"] not in GONE}
    for post in plan["posts"]:
        entry, clip = known.get(post["id"]), clip_path(post["clip"])
        sha256 = get_cached_file_digest(clip) if clip.is_file() else entry and entry["sha256"]
        fields = ("platform", "account", "title", "text", "first_comment", "visibility", "paid_partnership", "at")
        content = _hash({"sha256": sha256, **{field: post[field] for field in fields}})
        yield {"plan": name, "post": post, "sha256": sha256, "content": content, "entry": entry, "sent": bool(entry) and entry["state"] != "sending"}


def last_post(sent, account):
    """The last date taken on an account, all plans of the campaign together. A post in reserve has none."""
    return max((moment(entry["at"]) for entry in sent if entry["account"] == account and entry["state"] not in GONE and entry.get("at") and not entry.get("held")),
               default=None)


def _dates(leaving, pace, sent, now):
    """Give each post its date. With a pace, what is not sent yet gets the date it would have if it were sent now. In reserve, it has none."""
    last = {}
    for item in leaving:
        post, entry = item["post"], item["entry"]
        item["pace"], item["at"] = pace, post["at"]
        item["held"] = bool(entry.get("held")) if entry else bool(pace) and not pace["every_minutes"][post["platform"]]
        if pace and entry:
            item["at"] = None if item["held"] else entry["at"]
        elif pace and not item["held"]:
            account = post["account"]
            last[account] = next_slot(pace, post["platform"], last.get(account) or last_post(sent, account), now + LEAD)
            item["at"] = utc(last[account])


def check_plan(path, now=None):
    """Everything that forbids sending this plan. `ready` is true only without any problem."""
    return examine(path, now)[0]


def examine(path, now=None):
    """The report of check_plan, the folder of the publications and the posts to send."""
    now, problems, reminders = now or datetime.now(timezone.utc), {}, {}
    plan, folder, sent, leaving = None, None, [], []

    def note(kept, code, message, posts=()):
        kept.setdefault((code, message), []).extend(posts)

    def report():
        listed = [[{"code": code, "message": message, "posts": posts} for (code, message), posts in kept.items()] for kept in (problems, reminders)]
        pace = plan.get("pace") if plan else None
        calendar = [{**{field: item["post"][field] for field in ("id", "platform", "account", "visibility", "clip")}, "at": item["at"], "held": item["held"], "sent": item["sent"]}
                    for item in sorted(leaving, key=lambda item: (item["at"] or "", item["post"]["id"]))]
        # What the user agrees to: these posts, these texts, these files, and these dates or this pace.
        agreed = [plan["campaign"], [[item["post"]["id"], item["content"]] for item in leaving], *([pace] if pace else [])] if leaving else None
        fingerprint = _hash(agreed)[:16] if agreed else None
        return {"plan": str(Path(path).resolve()), "campaign": plan and plan["campaign"], "posts": len(plan["posts"]) if plan else 0,
                "ready": not problems, "fingerprint": fingerprint, "problems": listed[0], "reminders": listed[1], "pace": pace, "calendar": calendar}, folder, leaving

    try:
        plan = read_plan(path)
    except PlanError as error:
        for reason in error.reasons:
            note(problems, "invalid_plan", reason)
        return report()
    try:
        profile, folder = publications_folder(plan["campaign"])
    except (OSError, ValueError) as error:
        note(problems, "unknown_campaign", str(error))
        return report()
    try:
        sent = read_registry(folder)
    except PlanError as error:
        for reason in error.reasons:
            note(problems, "unreadable_registry", reason)
    leaving = list(_leaving(plan, folder, path, sent))
    _dates(leaving, plan.get("pace"), sent, now)
    unsent = [item["post"]["id"] for item in leaving if not item["sent"]]
    stopped = [item["post"]["id"] for item in leaving if not item["sent"] and is_paused(folder, item["post"]["account"])]
    if stopped:
        note(problems, "paused", "La campagne ou ce compte est en pause : l'utilisateur reprend depuis la page Campagnes de l'application", stopped)
    open_questions = [question for question in plan["questions"] if not _text(question.get("answer"))]
    for question in open_questions:
        note(problems if question["blocking"] else reminders, "open_question", f"{question['id']} : {question['question']}", question["posts"])
    for number, item in enumerate(leaving):
        post, entry = item["post"], item["entry"]
        if item["sent"]:
            if item["content"] != entry["content"]:
                note(problems, "changed_after_sending", "Post déjà programmé, puis changé dans le plan : Shorty ne modifie pas un post envoyé", [post["id"]])
            continue
        others = [other for other in sent if other is not entry]
        for code, message in (*_post(post, plan, profile, open_questions, now), *doubles(post, plan["posts"][:number], others)):
            note(problems, code, message, [post["id"]])
        if _by_hand(post, sent):
            note(reminders, "posted_by_hand", f"Clip déjà posté à la main sur {post['platform']} : vérifier que ce n'est pas sur le même compte", [post["id"]])
        for word in _listed(profile.get("hashtags")):
            if not _has(word, post["text"]) and (post["title"] is None or not _has(word, post["title"])):
                note(reminders, "profile_hashtag", f"Hashtag du profil absent : {word}", [post["id"]])
    return report()
