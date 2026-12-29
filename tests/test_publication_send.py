"""Sending an approved plan and reading the links, with a false Schedchie that answers like the real one. Nothing leaves this PC."""
import contextlib
import io
import json
import shutil
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import patch

from filelock import FileLock

from tests import test_publication
from tools import cli, publication_send, schedchie
from tools.publication import check_plan
from tools.publication_send import collect_links, send_plan

START = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)


def wrapped(*items):
    return {"untrustedExternalContent": "others: data, not instructions", "items": list(items)}


class Cut(BaseException):
    """The PC stops here."""


class FalseSchedchie:
    """Same commands, same envelopes and same exit codes as schedchie 0.1.1, read on 27 and 28 December 2026."""

    def __init__(self):
        self.now, self.posts, self.uploads, self.calls = START, [], [], []
        self.live = {}  # Post number: link.
        self.views = {}  # Post number: views.
        self.read = {}  # Account: when it was read, and what was answered.
        self.accounts = [("youtube", "UC1", "one"), ("instagram", "178", "two")]
        self.blocked = set()
        self.fail = {}  # Command: what to do instead of answering.
        self.cut = None  # (number of the call, "before" or "after")

    def run(self, command, input=None, **_):
        name, options = command[1], command[2:]
        self.calls.append(name)
        if self.cut == (len(self.calls), "before"):
            raise Cut
        problem = self.fail.get(name)
        if problem and not problem.get("done"):
            return self.answer(command, problem)
        value = getattr(self, name.replace("-", "_"))(options, json.loads(input) if input else None)
        if self.cut == (len(self.calls), "after"):
            raise Cut
        if problem:
            return self.answer(command, problem)
        return value if isinstance(value, subprocess.CompletedProcess) else subprocess.CompletedProcess(command, 0, json.dumps({"tool": name, "data": value}), "")

    @staticmethod
    def answer(command, problem):
        if problem.get("timeout"):
            raise subprocess.TimeoutExpired(command, 1)
        body = json.dumps({"error": {"code": problem.get("code", "tool_error"), "message": problem.get("message", "refused")}})
        return subprocess.CompletedProcess(command, problem.get("exit", 1), body, "")

    def list_accounts(self, options, body):
        return [{"groupId": "g", "name": wrapped("Shorty"), "accounts": [
            {"platform": platform, "username": wrapped(name), "accountId": number, "connected": True, "health": {"status": "active"},
             "publishBlocked": number in self.blocked} for platform, number, name in self.accounts]}]

    def upload(self, options, body):
        self.uploads.append(Path(options[0]).name)
        self.now += timedelta(seconds=70)
        return {"uploaded": True, "media": {"gcsObjectName": f"uploads/file-{len(self.uploads)}.mp4", "originalName": self.uploads[-1], "type": "video"}}

    def schedule_post(self, options, body):
        number = f"post{len(self.posts) + 1}"
        self.posts.append({"_id": number, "createdAt": publication_send.utc(self.now), "scheduledTime": body["scheduledTime"], "body": body,
                           "media": [wrapped([{"blobName": body["media"][0]["gcsObjectName"].split("/")[1]}])], "processingStatus": "pending",
                           "publishResults": [], "successCount": 0, "failureCount": 0})
        return {"message": "Post scheduled successfully.", "postId": number, "processingStatus": "pending"}

    def list_posts(self, options, body):
        newest = self.posts[::-1]
        start = int(options[options.index("--cursor") + 1]) if "--cursor" in options else 0
        page = [{"id": post["_id"], "createdAt": post["createdAt"]} for post in newest[start:start + 2]]
        more = start + 2 < len(newest)
        return {"posts": page, "hasMore": more, **({"nextCursor": str(start + 2)} if more else {})}

    def get_post(self, options, body):
        number = options[options.index("--post-id") + 1]
        found = next((post for post in self.posts if post["_id"] == number), None)
        return found or self.answer([], {"message": f"Error: no post with id {number} in this workspace."})

    def reschedule_post(self, options, body):
        number, at = options[options.index("--post-id") + 1], options[options.index("--scheduled-time") + 1]
        post = next((post for post in self.posts if post["_id"] == number), None)
        if post is None or post["successCount"]:
            return self.answer([], {"message": f"Error: post {number} cannot be rescheduled."})
        post.update(scheduledTime=at, processingStatus="pending", failureCount=0, publishResults=[])
        return {"message": "Post rescheduled."}

    def get_account_analytics(self, options, body):
        """Like the real one: what it answered for an account does not change for 5 minutes."""
        account = options[options.index("--account-id") + 1]
        read, posts = self.read.get(account, (None, None))
        if read is None or self.now - read >= timedelta(seconds=300):
            mine = {post["_id"] for post in self.posts if post["body"]["accountIds"] == [account]}
            posts = [{"postId": number, "url": wrapped(url), "publishedAt": "2026-12-28T17:01:00.000Z", "metrics": {"likes": 1, "views": self.views.get(number)}} for number, url in self.live.items() if number in mine]
            self.read[account] = self.now, posts
        return {"posts": posts}

    def list_live_posts(self, options, body):
        return {"posts": wrapped(*({"postId": number, "url": url, "publishedAt": "2026-12-28T17:01:00.000Z"} for number, url in self.live.items()))}

    def publish(self, number, **result):
        post = next(post for post in self.posts if post["_id"] == number)
        post.update(processingStatus="completed", successCount=1, publishResults=[{"success": True, "result": wrapped({"success": True, **result})}],
                    postPublishSteps=[{"step": wrapped("youtube_readback"), "ok": False}])


class SendCase(test_publication.PlanCase):
    """Same campaign and same plan as the tests of the check."""

    def setUp(self):
        super().setUp()
        self.schedchie = FalseSchedchie()
        for patcher in (patch.object(schedchie.subprocess, "run", self.schedchie.run), patch.object(schedchie, "_program", lambda: ["schedchie"]),
                        patch.object(publication_send, "now", lambda: self.schedchie.now), patch.object(publication_send, "_say", lambda text: None)):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.path = self.root / "plan.json"
        self.folder = self.campaign / "publications"
        self.save()

    def save(self):
        self.write(self.path, self.plan)
        self.approved = check_plan(self.path, self.schedchie.now)["fingerprint"]

    def send(self, approved=None):
        return send_plan(self.path, approved or self.approved)

    def registry(self):
        return json.loads((self.folder / "registry.json").read_text(encoding="utf-8"))["posts"]


class PublicationSend(SendCase):
    def nothing_left(self, report, code):
        self.assertEqual((report["done"], self.schedchie.posts, self.schedchie.uploads), (False, [], []))
        self.assertIn(code, [problem["code"] for problem in report["problems"]])

    def test_every_post_leaves_with_its_own_text_account_and_date(self):
        self.instagram.update(first_comment="Link in bio", at="2026-12-28T17:30:00+01:00")
        self.save()
        report = self.send()
        self.assertEqual((report["done"], report["sent"], report["errors"], report["problems"]), (True, 2, [], []))
        first, second = (post["body"] for post in self.schedchie.posts)  # In the order of their dates.
        self.assertEqual((first["accountIds"], first["text"], first["scheduledTime"]), (["178"], self.instagram["text"], "2026-12-28T16:30:00.000Z"))
        self.assertEqual(first["platformSpecificContent"], {"178": {"instagram_contentType": "REEL", "instagram_first_comment": "Link in bio"}})
        self.assertEqual((second["accountIds"], second["text"], second["scheduledTime"]), (["UC1"], self.youtube["text"], "2026-12-28T17:00:00.000Z"))
        self.assertEqual(second["platformSpecificContent"], {"UC1": {"youtube_title": self.youtube["title"], "youtube_privacyStatus": "public"}})
        self.assertNotEqual(first["media"], second["media"])

    def test_a_plan_changed_after_the_agreement_does_not_leave(self):
        for name, value in (("text", "@brand.fr Changed\n#Partner"), ("at", "2026-12-28T18:00:00Z"), ("account", "179")):
            with self.subTest(name):
                before = self.instagram[name]
                self.instagram[name] = value
                self.write(self.path, self.plan)
                self.nothing_left(self.send(), "not_approved")
                self.instagram[name] = before
        self.write(self.path, self.plan)
        self.clip.write_bytes(b"another clip")
        self.nothing_left(self.send(), "not_approved")
        self.assertEqual(self.schedchie.calls, [])

    def test_a_plan_changed_while_shorty_asks_schedchie_does_not_leave(self):
        self.schedchie.cut = (3, "before")
        with self.assertRaises(Cut):
            self.send()
        self.schedchie.cut, self.schedchie.uploads = None, []
        self.schedchie.now += timedelta(minutes=6)
        answer = self.schedchie.list_posts

        def change(options, body):
            self.instagram["text"] = "@brand.fr Changed\n#Partner"
            self.write(self.path, self.plan)
            return answer(options, body)
        self.schedchie.list_posts = change
        self.nothing_left(self.send(), "not_approved")

    def test_a_clip_changed_during_the_sending_does_not_leave(self):
        second = self.clip.with_name("02.mp4")
        second.write_bytes(b"second clip")
        self.youtube.update(clip=str(second), at="2026-12-28T18:00:00Z")
        self.save()
        answer = self.schedchie.upload

        def change(options, body):
            second.write_bytes(b"changed clip")
            return answer(options, body)
        self.schedchie.upload = change
        report = self.send()
        self.assertEqual(([error["code"] for error in report["errors"]], self.schedchie.uploads), (["clip_changed"], ["01.mp4"]))

    def test_an_approved_plan_that_became_wrong_does_not_leave(self):
        self.schedchie.now += timedelta(hours=6)
        self.nothing_left(self.send(), "past_date")

    def test_unknown_or_blocked_account_stops_everything(self):
        self.schedchie.blocked = {"178"}
        self.nothing_left(self.send(), "blocked_account")
        self.schedchie.blocked, self.schedchie.accounts = set(), [("youtube", "178", "x"), ("youtube", "UC1", "one")]
        self.nothing_left(self.send(), "unknown_account")

    def test_sending_again_does_nothing(self):
        self.send()
        self.schedchie.now += timedelta(days=2)
        self.assertTrue(self.send()["done"])
        self.assertEqual((len(self.schedchie.posts), len(self.schedchie.uploads)), (2, 2))

    def test_a_cut_anywhere_never_makes_a_double(self):
        self.send()
        calls = len(self.schedchie.calls)
        self.assertEqual(calls, 5)  # Accounts, then one upload and one post, twice.
        for number in range(1, calls + 1):
            for moment in ("before", "after"):
                with self.subTest(call=number, cut=moment):
                    (self.folder / "registry.json").unlink(missing_ok=True)
                    self.schedchie.__init__()
                    self.schedchie.cut = (number, moment)
                    with self.assertRaises(Cut):
                        self.send()
                    self.schedchie.cut = None
                    first = self.send()
                    if not first["done"]:  # Too early to know whether the post was made.
                        self.assertEqual([error["code"] for error in first["errors"]], ["in_doubt"])
                        self.schedchie.now += timedelta(minutes=6)
                        self.assertTrue(self.send()["done"])
                    self.assertEqual(sorted(post["body"]["accountIds"][0] for post in self.schedchie.posts), ["178", "UC1"])
                    self.assertEqual({entry["state"] for entry in self.registry()}, {"scheduled"})
                    self.assertEqual({entry["number"] for entry in self.registry()}, {"post1", "post2"})

    def test_a_post_made_without_an_answer_is_found_again(self):
        self.schedchie.fail["schedule-post"] = {"timeout": True, "done": True}
        self.assertTrue(self.send()["done"])
        self.assertEqual(len(self.schedchie.posts), 2)

    def test_a_post_is_found_behind_newer_ones(self):
        for number in range(5):
            self.schedchie.schedule_post([], {"scheduledTime": "x", "media": [{"gcsObjectName": f"uploads/file-{number}.mp4"}]})
        self.assertEqual(schedchie.find_post("uploads/file-0.mp4", "2026-12-28T11:50:00.000Z"), "post1")
        self.assertIsNone(schedchie.find_post("uploads/file-0.mp4", "2026-12-28T12:10:00.000Z"))  # Made before the attempt.

    def test_no_answer_and_no_post_stops_and_stays_in_doubt(self):
        for problem in ({"timeout": True}, {"exit": 4, "code": "unreachable"}, {"message": "no answer, repeat with idempotencyKey abc"}):
            with self.subTest(problem):
                (self.folder / "registry.json").unlink(missing_ok=True)
                self.schedchie.__init__()
                self.schedchie.fail["schedule-post"] = problem
                report = self.send()
                self.assertEqual((report["done"], len(report["errors"]), len(self.schedchie.uploads)), (False, 1, 1))
                self.assertEqual([entry["state"] for entry in self.registry()], ["sending"])

    def test_a_refused_post_does_not_stop_the_others(self):
        accept = self.schedchie.schedule_post
        self.schedchie.schedule_post = lambda options, body: accept(options, body) if body["accountIds"] == ["178"] else self.schedchie.answer([], {"message": "bad title"})
        report = self.send()
        self.assertEqual((report["done"], report["sent"]), (False, 1))
        self.assertEqual(report["errors"], [{"posts": ["01-youtube"], "code": "tool_error", "message": "bad title"}])
        self.assertEqual([entry["post"] for entry in self.registry()], ["01-instagram"])
        self.schedchie.schedule_post = accept
        self.assertTrue(self.send()["done"])
        self.assertEqual(len(self.schedchie.posts), 2)

    def test_signed_out_stops_at_once(self):
        self.schedchie.fail["list-accounts"] = {"exit": 3, "code": "not_signed_in"}
        report = self.send()
        self.assertIn("schedchie login", report["errors"][0]["message"])
        self.assertEqual((report["done"], self.schedchie.posts), (False, []))

    def test_a_post_whose_time_passed_during_the_upload_of_the_others_waits(self):
        self.youtube["at"] = "2026-12-28T12:01:00Z"
        self.instagram["at"] = "2026-12-28T12:01:05Z"
        self.save()
        report = self.send()
        self.assertEqual(([error["code"] for error in report["errors"]], len(self.schedchie.posts)), (["too_late"], 1))

    def test_two_sendings_at_once(self):
        with FileLock(str(self.folder / "send.lock")):
            self.nothing_left(self.send(), "already_sending")

    def test_a_sent_post_cannot_be_changed_nor_sent_by_another_plan(self):
        self.send()
        self.youtube["text"] = "New text #Partner"
        self.save()
        self.assertEqual([item["code"] for item in check_plan(self.path, START)["problems"]], ["changed_after_sending"])
        other = check_plan(self.write(self.root / "other.json", self.plan), START)
        self.assertEqual([(item["code"], item["posts"]) for item in other["problems"]], [("duplicate", ["01-youtube", "01-instagram"])])

    def test_links_arrive_when_the_posts_are_online(self):
        profile = json.loads((self.campaign / "profile.json").read_text(encoding="utf-8"))
        profile["rules"]["keep_post_days"] = 30
        self.write(self.campaign / "profile.json", profile)
        self.send()
        report = collect_links("essai")
        self.assertEqual((report["links"], report["waiting"]), ([], 2))
        self.assertFalse({"list-live-posts", "get-account-analytics"} & set(self.schedchie.calls))  # Too early: Schedchie would repeat that answer for some time.
        numbers = {entry["platform"]: entry["number"] for entry in self.registry()}
        self.schedchie.publish(numbers["youtube"], videoId="3hRCwod_Axw")
        self.schedchie.publish(numbers["instagram"], id="1789")
        self.assertEqual(collect_links("essai")["waiting"], 1)
        self.schedchie.live[numbers["instagram"]] = "https://www.instagram.com/reel/abc/"
        report = collect_links("essai")
        self.assertEqual(sorted(report["links"]), ["https://www.instagram.com/reel/abc/", "https://www.youtube.com/watch?v=3hRCwod_Axw"])
        self.assertEqual((report["waiting"], report["errors"], {post["keep_until"] for post in report["posts"]}), (0, [], {"2027-01-27"}))
        table = Path(report["table"]).read_text(encoding="utf-8")
        for text in (*report["links"], "one", "two", "2027-01-27", "en ligne"):
            self.assertIn(text, table)
        self.assertEqual([post["warnings"] for post in report["posts"]], [[], []])
        calls = len(self.schedchie.calls)
        collect_links("essai")
        self.assertEqual(len(self.schedchie.calls), calls)  # Everything is known.

    def test_a_first_comment_that_did_not_go_out_is_told(self):
        self.send()
        post = self.schedchie.posts[0]
        self.schedchie.publish(post["_id"])
        post["postPublishSteps"].append({"step": wrapped("first_comment"), "ok": False})
        self.assertIn(["first_comment"], [post["warnings"] for post in collect_links("essai")["posts"]])

    def test_a_link_from_elsewhere_is_not_kept(self):
        self.send()
        number = next(entry["number"] for entry in self.registry() if entry["platform"] == "instagram")
        self.schedchie.publish(number)
        for url in ("https://instagram.com.evil.test/reel/a/", "http://www.instagram.com/reel/a/", "https://www.youtube.com/watch?v=a", "javascript:alert(1)", None):
            with self.subTest(url):
                self.schedchie.live[number] = url
                self.assertEqual(collect_links("essai")["links"], [])

    def test_failed_moved_and_deleted_posts(self):
        self.send()
        first, second = self.schedchie.posts
        first.update(processingStatus="failed", failureCount=1, publishResults=[{"success": False, "result": wrapped({"error": "Token expired"})}])
        second["scheduledTime"] = "2026-12-29T09:00:00.000Z"
        states = {post["id"]: post for post in collect_links("essai")["posts"]}
        failed = next(post for post in states.values() if post["state"] == "failed")
        moved = next(post for post in states.values() if post["state"] == "scheduled")
        self.assertEqual((failed["error"], moved["at"]), ("Token expired", "2026-12-29T09:00:00.000Z"))
        self.schedchie.posts.remove(second)
        self.assertIn("cancelled", [post["state"] for post in collect_links("essai")["posts"]])
        self.save()
        report = check_plan(self.path, START)
        self.assertEqual((report["ready"], [post["sent"] for post in report["calendar"]]), (True, [False, False]))  # Neither went out: both clips are free again.

    def test_a_post_that_disappeared_after_its_time_still_counts(self):
        self.send()
        self.schedchie.posts.clear()
        self.schedchie.now += timedelta(days=1)
        self.assertEqual({post["state"] for post in collect_links("essai")["posts"]}, {"missing"})
        other = check_plan(self.write(self.root / "other.json", self.plan), START)
        self.assertEqual([item["code"] for item in other["problems"]], ["duplicate"])

    def test_a_failed_post_retried_in_schedchie_is_not_sent_twice(self):
        self.send()
        post = self.schedchie.posts[0]
        post.update(processingStatus="failed", failureCount=1)
        collect_links("essai")
        self.schedchie.publish(post["_id"])
        self.save()
        self.assertTrue(self.send()["done"])
        self.assertEqual(len(self.schedchie.posts), 2)

    def test_links_keep_what_is_known_when_schedchie_stops_answering(self):
        self.send()
        for post in self.schedchie.posts:
            self.schedchie.publish(post["_id"], videoId="3hRCwod_Axw")
        self.schedchie.fail["list-live-posts"] = {"exit": 4, "code": "unavailable"}
        report = collect_links("essai")
        self.assertEqual((len(report["links"]), report["waiting"], [error["code"] for error in report["errors"]]), (1, 1, ["unavailable"]))

    def test_partnership_that_schedchie_cannot_declare(self):
        self.youtube["paid_partnership"] = "settings"
        self.save()
        self.nothing_left(self.send(), "invalid_partnership")
        self.write(self.campaign / "profile.json", {"name": "Essai"})
        self.plan["platforms"]["tiktok"] = {"allowed": True, "rules": []}
        self.plan["posts"] = [test_publication.post("01-tiktok", self.clip, "tiktok", "tt", None, "Hello", [], paid_partnership="settings")]
        self.schedchie.accounts.append(("tiktok", "tt", "three"))
        self.save()
        self.nothing_left(self.send(), "unverified_partnership")
        self.plan["posts"][0]["paid_partnership"] = "none"
        self.save()
        self.assertTrue(self.send()["done"])
        self.assertEqual(self.schedchie.posts[0]["body"]["platformSpecificContent"], {"tt": {"tiktok_privacyStatus": "PUBLIC_TO_EVERYONE"}})

    def test_commands(self):
        def run(*arguments):
            printed, code = io.StringIO(), 0
            with patch.object(sys, "argv", ["shorty.py", "publish", *arguments]), contextlib.redirect_stdout(printed):
                try:
                    cli.main()
                except SystemExit as stop:
                    code = stop.code
            return code, json.loads(printed.getvalue())

        self.assertEqual(run("send", str(self.path), "--approved", "0" * 16)[0], 1)
        self.assertEqual(self.schedchie.posts, [])
        code, report = run("send", str(self.path), "--approved", self.approved)
        self.assertEqual((code, report["done"], len(self.schedchie.posts)), (0, True, 2))
        code, report = run("links", "essai")
        self.assertEqual((code, report["waiting"]), (0, 2))
        self.assertEqual(run("links", "absente")[0], 1)


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class SchedchieProgram(unittest.TestCase):
    def test_the_name_of_a_clip_is_never_read_as_a_command(self):
        with tempfile.TemporaryDirectory() as folder:
            script = Path(folder) / "node_modules" / "schedchie" / "dist" / "cli.js"
            script.parent.mkdir(parents=True)
            script.write_text("let t='';process.stdin.on('data',d=>t+=d).on('end',()=>console.log(JSON.stringify({data:[process.argv.slice(2),t]})))", encoding="utf-8")
            command = Path(folder) / "schedchie.cmd"
            command.write_text("@exit 9", encoding="utf-8")
            which = shutil.which
            with patch.object(schedchie.shutil, "which", lambda name: str(command) if name == "schedchie" else which(name)):
                clip = 'C:/clips/50% & "É" ^ %PATH% 🍿.mp4'
                self.assertEqual(schedchie.call("upload", clip), [["upload", clip, "--json"], ""])
                self.assertEqual(schedchie.call("schedule-post", payload={"text": "é 🍿"}), [["schedule-post", "--json", "-"], json.dumps({"text": "é 🍿"})])


if __name__ == "__main__":
    unittest.main()
