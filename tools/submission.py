"""Submit the link of a post made by Shorty to a campaign of Content Rewards, for the person who asked it.

The registry keeps the key of the attempt before anything leaves, so that a cut never makes a double.
"""
import time
from datetime import timedelta
from uuid import uuid4

import httpx
from filelock import FileLock

from tools import publication_send
from tools.content_rewards import SUBMIT, Access, RewardsError, connection
from tools.publication import BY_HAND, GONE, moment, publications_folder, read_registry
from tools.publication_pace import utc

WINDOW = timedelta(minutes=30)  # Terms of Content Rewards, 7.12: an older post is refused.
WAIT, AGAIN = 10, 20  # Seconds between two looks at the registry, and between two attempts.
PASSING = ("network", "timeout", "service_unavailable", "internal_error", "upstream_unavailable", "rate_limited", "temporarily_unavailable", "server_error", "http_403")  # 403 without a reason: their firewall.
OPEN = ("unreadable", "signed_out")  # An answer that says nothing, or a post that never left: the attempt stays open.


def _find(folder, name):
    found = [entry for entry in read_registry(folder) if entry.get("key") == name or entry.get("post") == name and entry["state"] not in GONE]
    if len(found) != 1:
        raise RewardsError("unknown_post", f"{len(found)} post(s) de Shorty pour {name} dans cette campagne")
    return found[0]


def limit(entry):
    return moment(entry.get("published_at") or entry["at"]) + WINDOW


def _check(entry):
    """Why this post cannot be submitted, whatever happens next."""
    if entry.get("by_hand") or entry["account"] == BY_HAND:
        raise RewardsError("not_ours", "Ce lien a été collé à la main : Shorty ne le soumet pas")
    if entry["visibility"] != "public":
        raise RewardsError("private", "Ce post n'est pas public")
    if (entry.get("submission") or {}).get("state") == "submitted":
        raise RewardsError("already_submitted", "Ce post est déjà soumis")
    if publication_send.now() > limit(entry):
        raise RewardsError("too_late", "Ce post est en ligne depuis plus de 30 minutes, ou n'est jamais parti : Content Rewards le refuserait")


def _campaign(access, number, platform):
    found = next((item for item in access.campaigns() if item.get("id") == number), None)
    if not found:
        raise RewardsError("unknown_campaign", "Cette campagne n'est pas dans ta liste Content Rewards")
    if found.get("status") != "active":
        raise RewardsError("closed_campaign", f"La campagne {found.get('name')} est en pause")
    if platform not in [item.get("platform") for item in found.get("platforms") or []]:
        raise RewardsError("wrong_platform", f"La campagne {found.get('name')} n'accepte pas {platform}")
    return found


def _link(folder, key, say):
    """The post with its link, as soon as the application found it."""
    told = False
    while True:
        entry = _find(folder, key)
        _check(entry)
        if entry["state"] == "published" and entry.get("url"):
            return entry
        if not told:
            say(f"J'attends le lien du post prévu à {entry['at'][11:16]} GMT. Laisse cette fenêtre et Shorty ouverts, et le PC allumé.")
            told = True
        time.sleep(WAIT)


def passing(error):
    """Whether the same attempt may work a little later."""
    return error.code in PASSING or error.code.startswith("http_5")


def try_once(access, folder, entry, campaign, **about):
    """One attempt, written in the registry before it leaves and after its answer. Return it once it is accepted."""
    with FileLock(str(folder / "submission.lock"), timeout=300):  # A command of the user and the application may want the same post.
        return _attempt(access, folder, _find(folder, entry["key"]), campaign, about)


def _attempt(access, folder, entry, campaign, about):
    before = entry.get("submission") or {}
    if before.get("state") == "submitted":
        return before
    try:
        access.token()  # Without a connection nothing leaves, and nothing is written as if it had.
    except httpx.HTTPError as error:
        raise RewardsError("network", f"Content Rewards ne répond pas ({type(error).__name__})") from None
    if publication_send.now() > limit(entry):
        raise RewardsError("too_late", "Ce post est en ligne depuis plus de 30 minutes")
    # An attempt without an answer keeps its key. A refusal ends its own: Content Rewards asks for a new one.
    same = before.get("state") == "sending" and before.get("campaign") == campaign
    attempt = {"campaign": campaign, "key": before["key"] if same else f"shorty-{uuid4().hex}", "state": "sending", "tried_at": utc(publication_send.now()), **about}
    publication_send.keep_submission(folder, entry["key"], attempt)
    try:
        try:
            done = access.submit(campaign, entry["url"], attempt["key"])
        except httpx.HTTPError as error:
            raise RewardsError("network", f"Content Rewards ne répond pas ({type(error).__name__})") from None
    except RewardsError as error:
        if not passing(error) and error.code not in OPEN:
            publication_send.keep_submission(folder, entry["key"], {**attempt, "state": "refused", "code": error.code, "reason": str(error)[:300]})
        raise
    attempt.update(state="submitted", id=done.get("id"), status=done.get("status"), submitted_at=utc(publication_send.now()))
    publication_send.keep_submission(folder, entry["key"], attempt)
    return attempt


def _send(access, folder, entry, campaign, say):
    while True:
        try:
            return try_once(access, folder, entry, campaign)
        except RewardsError as error:
            if not passing(error) or publication_send.now() + timedelta(seconds=AGAIN) > limit(entry):
                raise
            say(f"{error}. Je réessaie dans {AGAIN} s, sans risque de doublon.")
            time.sleep(AGAIN)
            entry = _find(folder, entry["key"])


def submit_post(campaign, post, target, say=print):
    """Submit one post, chosen by the person. Wait for its link if needed. Return (post, campaign of Content Rewards, attempt)."""
    _, folder = publications_folder(campaign)
    entry = _find(folder, post)
    _check(entry)
    with connection() as client, Access(client, SUBMIT, say) as access:
        found = _campaign(access, target, entry["platform"])
        say(f"Connecté. Campagne : {found.get('name')}.")
        entry = _link(folder, entry["key"], say)
        say(f"Je soumets {entry['url']}")
        return entry, found, _send(access, folder, entry, target, say)
