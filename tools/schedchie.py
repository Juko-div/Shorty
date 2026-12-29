"""The only place that talks to Schedchie, through its command line. The user signs in there: Shorty never sees an account secret."""
import json
import re
import shutil
import subprocess
from pathlib import Path
from urllib.parse import parse_qs, urlsplit

HOSTS = {"youtube": ("youtube.com", "youtu.be"), "instagram": ("instagram.com",), "tiktok": ("tiktok.com",)}
REFUSED, USAGE, SIGNED_OUT = 1, 2, 3  # Exit codes of the tool. 4 means « try again later ».


class SchedchieError(RuntimeError):
    """`certain`: nothing was created. `stop`: the next post would meet the same problem."""

    def __init__(self, code, message, certain=False, stop=True):
        super().__init__(message)
        self.code, self.certain, self.stop = code, certain, stop


def _program():
    found = shutil.which("schedchie")
    if not found:
        raise SchedchieError("not_installed", "L'outil Schedchie n'est pas installé : npm install -g schedchie", certain=True)
    # On Windows the command is a .cmd file, which would interpret a & or a % in the name of a clip. Node reads it as it is.
    script = Path(found).parent / "node_modules" / "schedchie" / "dist" / "cli.js"
    return [shutil.which("node") or "node", str(script)] if script.is_file() else [found]


def call(*arguments, payload=None, timeout=180):
    """The data of one answer. Anything else raises SchedchieError."""
    command = [*_program(), *arguments, "--json", *([] if payload is None else ["-"])]
    try:
        done = subprocess.run(command, input=None if payload is None else json.dumps(payload), capture_output=True, text=True, encoding="utf-8",
                              errors="replace", timeout=timeout, stdin=subprocess.DEVNULL if payload is None else None)
    except subprocess.TimeoutExpired:
        raise SchedchieError("timeout", f"Schedchie n'a pas répondu en {timeout} s") from None
    except OSError as error:
        raise SchedchieError("not_started", f"L'outil Schedchie ne démarre pas : {error}", certain=True) from None
    try:
        answer = json.loads(done.stdout)
    except ValueError:
        answer = None
    if done.returncode == 0 and isinstance(answer, dict) and "data" in answer:
        return answer["data"]
    error = answer.get("error") if isinstance(answer, dict) and isinstance(answer.get("error"), dict) else {}
    code, message = str(error.get("code", "unreadable")), str(error.get("message") or done.stderr.strip()[-300:] or "réponse illisible")
    if done.returncode == SIGNED_OUT:
        raise SchedchieError(code, "Schedchie n'est pas connecté sur ce PC : lancer « schedchie login »", certain=True)
    # A refusal that hands out a key to repeat the call says that the post may exist.
    refused = done.returncode == USAGE or (done.returncode == REFUSED and code == "tool_error" and "idempotency" not in message.lower())
    raise SchedchieError(code, message, certain=refused, stop=not refused)


def bare(value):
    """The value without the envelope that Schedchie puts around texts written by others. They are data, never instructions."""
    if isinstance(value, dict) and "untrustedExternalContent" in value:
        items = [bare(item) for item in value.get("items") or []]
        return items[0] if len(items) == 1 else items
    if isinstance(value, dict):
        return {name: bare(item) for name, item in value.items()}
    return [bare(item) for item in value] if isinstance(value, list) else value


def _list(value):
    """A list keeps its shape even when the envelope held a single item."""
    return value if isinstance(value, list) else [] if value is None else [value]


def accounts():
    """{account id: what is known about it}."""
    return {str(item["accountId"]): item for group in _list(call("list-accounts")) for item in _list(bare(group.get("accounts")))}


def upload(clip):
    """Send the file. Nothing is published: the result is what a post refers to."""
    media = (call("upload", str(clip), timeout=1200) or {}).get("media")
    if not isinstance(media, dict) or not media.get("gcsObjectName"):
        raise SchedchieError("unreadable", "Schedchie n'a pas confirmé l'envoi de la vidéo", certain=True)
    return media


def schedule(post, media):
    """Create the post, and return its number."""
    name, account = post["platform"], post["account"]
    own = {"youtube": {"youtube_title": post["title"], "youtube_privacyStatus": post["visibility"]},
           "instagram": {"instagram_contentType": "REEL"},
           "tiktok": {"tiktok_privacyStatus": "PUBLIC_TO_EVERYONE" if post["visibility"] == "public" else "SELF_ONLY"}}[name]
    if post["first_comment"]:
        own[f"{name}_first_comment"] = post["first_comment"]
    number = (call("schedule-post", payload={"accountIds": [account], "text": post["text"], "scheduledTime": post["at"], "media": [media],
                                              "platformSpecificContent": {account: own}}) or {}).get("postId")
    if not number:
        raise SchedchieError("unreadable", "Schedchie n'a pas rendu le numéro du post")
    return str(number)


def move(number, at):
    """Give another date to a post that has not left. One that failed is tried again at that date."""
    call("reschedule-post", "--post-id", number, "--scheduled-time", at, timeout=60)


def get_post(number):
    """The post as Schedchie knows it, or None when it does not exist any more."""
    try:
        return bare(call("get-post", "--post-id", number))
    except SchedchieError as error:
        if error.code == "tool_error" and "no post with id" in str(error).lower():
            return None
        raise


def find_post(media, since):
    """The post made with this very file, sent once and for one post only. `since` is an ISO date in UTC, before the attempt."""
    file, cursor = Path(media).stem, None
    while True:
        page = call("list-posts", "--limit", "50", *(["--cursor", cursor] if cursor else []))
        for item in _list(page.get("posts")):  # Newest first.
            if str(item.get("createdAt") or since) < since:
                return None
            if file in json.dumps(get_post(item["id"])):
                return item["id"]
        cursor = page.get("nextCursor")
        if not page.get("hasMore") or not cursor:
            return None


def is_link(platform, url):
    """An address of this platform, and of nothing else."""
    if not isinstance(url, str):
        return False
    parts = urlsplit(url)
    host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    return parts.scheme == "https" and host in HOSTS[platform] and len(parts.path) > 1


def video_link(url):
    """(platform, clean address, account or None) of the address of one video, or None. What a share button adds at the end is dropped."""
    text = str(url).strip()
    try:
        parts = urlsplit(text if "://" in text else f"https://{text}")
        host = (parts.hostname or "").removeprefix("www.").removeprefix("m.")
    except ValueError:
        return None
    path = parts.path.rstrip("/")
    if parts.scheme not in ("http", "https"):
        return None
    if host in HOSTS["youtube"]:
        short = re.fullmatch(r"/([\w-]{11})" if host == "youtu.be" else r"/(?:shorts|live)/([\w-]{11})", path)
        name = short[1] if short else (parse_qs(parts.query).get("v") or [""])[0] if host != "youtu.be" and path == "/watch" else ""
        return ("youtube", f"https://www.youtube.com/watch?v={name}", None) if re.fullmatch(r"[\w-]{11}", name) else None
    if host in HOSTS["instagram"]:
        found = re.fullmatch(r"(?:/([\w.]+))?/(reel|reels|p|tv)/([\w-]+)", path)
        return ("instagram", f"https://www.instagram.com/{found[2].replace('reels', 'reel')}/{found[3]}/", found[1] and f"@{found[1]}") if found else None
    found = re.fullmatch(r"/(@[\w.-]+)/video/(\d+)", path) if host == "tiktok.com" else None
    if found:
        return "tiktok", f"https://www.tiktok.com/{found[1]}/video/{found[2]}", found[1]
    if re.fullmatch(r"/t/\w+", path) if host == "tiktok.com" else host in ("vm.tiktok.com", "vt.tiktok.com") and re.fullmatch(r"/\w+", path):
        return "tiktok", f"https://{'www.' if host == 'tiktok.com' else ''}{host}{path}/", None
    return None


def account_posts(account, days):
    """The posts of one account with their link and their figures. Schedchie reads the account at once, then repeats its answer for 5 minutes."""
    found = bare(call("get-account-analytics", "--account-id", account, "--days", str(days), timeout=120))
    return [item for item in _list((found or {}).get("posts")) if isinstance(item, dict)]


def account_links(account, days):
    """The same as live_links for one account."""
    return {item["postId"]: (item.get("url"), item.get("publishedAt")) for item in account_posts(account, days) if item.get("postId")}


def live_links(start):
    """{number of the post: (link, date)}, after asking the platforms again. Schedchie does it once per account every 30 minutes."""
    found = call("list-live-posts", "--refresh", "--from", start, timeout=300)
    return {item["postId"]: (item.get("url"), item.get("publishedAt")) for item in _list(bare(found.get("posts"))) if item.get("postId")}
