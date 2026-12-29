"""Submitting one post to a false Content Rewards: accepted, refused, cut, late. Nothing leaves this PC."""
import contextlib
import io
import types
import unittest
from datetime import timedelta
from unittest.mock import patch

import httpx

from tests.test_content_rewards import SECRETS, FalseRewards
from tests.test_publication_send import Cut, SendCase
from tools import cli, content_rewards, publication_send, submission

REEL = "https://www.instagram.com/reel/abc/"


class SubmissionTests(SendCase):
    """Two posts sent for 17:00. The one on Instagram is the one to submit."""

    def setUp(self):
        super().setUp()
        self.rewards = FalseRewards()
        for patcher in (patch.object(content_rewards, "_client", lambda: httpx.Client(transport=httpx.MockTransport(self.rewards))),
                        patch.object(content_rewards.webbrowser, "open", self.rewards.open),
                        patch.object(submission, "time", types.SimpleNamespace(sleep=self.sleep))):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.send()
        self.hour = publication_send.moment(self.entry()["at"])
        self.online_at = None
        self.schedchie.now = self.hour + timedelta(minutes=2)

    def sleep(self, seconds):
        self.schedchie.now += timedelta(seconds=seconds)
        if self.online_at and self.schedchie.now >= self.online_at and not self.entry().get("url"):
            self.online()

    def entry(self):
        return next(entry for entry in self.registry() if entry["platform"] == "instagram")

    def online(self, **changes):
        publication_send.keep(self.folder, {**self.entry(), "state": "published", "url": REEL, **changes})

    def command(self, post="01-instagram", target="cmp_1"):
        out, code = io.StringIO(), 0
        with contextlib.redirect_stdout(out):
            arguments = cli.build_parser().parse_args(["rewards", "submit", "essai", post, "--to", target])
            try:
                arguments.func(arguments)
            except SystemExit as stop:
                code = stop.code
        saved = (self.folder / "registry.json").read_text(encoding="utf-8")
        for secret in SECRETS:
            self.assertNotIn(secret, out.getvalue())
            self.assertNotIn(secret, saved)
        return code, out.getvalue()

    def sent(self):
        return [(item["campaign"], item["url"]) for item in self.rewards.submissions.values()]

    def refused(self, code, **online):
        self.online(**online)
        exit_code, text = self.command()
        self.assertEqual(exit_code, 1)
        self.assertIn(f"({code})", text)
        self.assertEqual(self.sent(), [])

    def test_submits_one_post_then_gives_the_access_back(self):
        self.online()
        code, text = self.command()
        self.assertEqual(code, 0, text)
        self.assertIn("en attente de validation. Numéro : sub_1", text)
        self.assertEqual(self.sent(), [("cmp_1", REEL)])
        done = self.entry()["submission"]
        self.assertEqual((done["state"], done["id"], done["campaign"]), ("submitted", "sub_1", "cmp_1"))
        self.assertEqual(self.rewards.revoked, ["refresh-secret"])
        self.assertNotIn("submission", next(entry for entry in self.registry() if entry["platform"] == "youtube"))

    def test_started_before_the_post_it_waits_for_its_link(self):
        self.schedchie.now = self.hour - timedelta(minutes=20)
        self.online_at = self.hour + timedelta(minutes=3)
        self.assertEqual(self.command()[0], 0)
        self.assertEqual(self.sent(), [("cmp_1", REEL)])
        self.assertLess(self.schedchie.now - self.online_at, timedelta(seconds=30))

    def test_a_long_wait_renews_the_access_once_per_use(self):
        self.online()
        with patch.object(content_rewards, "FRESH", -1):
            self.assertEqual(self.command()[0], 0)
        self.assertGreaterEqual(self.rewards.renewed, 2)
        self.assertEqual(self.rewards.revoked, [f"refresh-secret-{self.rewards.renewed}"])

    def test_a_post_that_never_leaves_is_not_submitted(self):
        code, text = self.command()
        self.assertEqual(code, 1)
        self.assertIn("(too_late)", text)
        self.assertEqual((self.sent(), len(self.rewards.revoked)), ([], 1))

    def test_what_must_not_be_submitted(self):
        self.refused("private", visibility="private")
        self.refused("not_ours", visibility="public", by_hand=True)
        self.refused("too_late", by_hand=False, published_at="2026-12-28T16:00:00.000Z")
        self.assertEqual(self.rewards.asked, [])  # Nobody is asked to sign in for nothing.

    def test_the_campaign_must_take_this_post(self):
        self.rewards.campaigns[1]["status"] = "paused"
        self.refused("closed_campaign")
        self.rewards.campaigns[1].update(status="active", platforms=[{"platform": "tiktok"}])
        self.refused("wrong_platform")
        self.rewards.campaigns.pop(1)
        self.refused("unknown_campaign")

    def test_without_the_right_to_submit_nothing_is_tried(self):
        self.rewards.scope = "campaigns:read submissions:read"
        self.refused("insufficient_scope")
        self.assertEqual(len(self.rewards.revoked), 1)

    def test_a_refusal_is_kept_with_its_reason_and_not_tried_again(self):
        self.online()
        for code in ("conflict", "permission_denied", "invalid_request"):
            with self.subTest(code=code):
                self.rewards.answers = [{"code": code, "detail": "Because."}, {"code": "never", "detail": "asked"}]
                exit_code, text = self.command()
                self.assertEqual((exit_code, len(self.rewards.answers)), (1, 1))
                self.assertIn("Because.", text)
                done = self.entry()["submission"]
                self.assertEqual((done["state"], done["code"]), ("refused", code))

    def test_a_passing_failure_is_tried_again_without_a_double(self):
        self.online()
        self.rewards.answers = [{"code": "timeout", "detail": "Wait."}, httpx.ReadTimeout("lost")]
        self.assertEqual(self.command()[0], 0)
        self.assertEqual(self.sent(), [("cmp_1", REEL)])

    def test_a_lasting_failure_stops_at_thirty_minutes(self):
        self.online()
        self.rewards.answers = [{"code": "service_unavailable", "detail": "Wait."}] * 200
        self.assertEqual(self.command()[0], 1)
        self.assertLessEqual(self.schedchie.now, self.hour + timedelta(minutes=30))
        self.assertEqual(self.entry()["submission"]["state"], "sending")

    def test_a_cut_before_or_after_the_submission_makes_one_only(self):
        for moment in ("before", "after"):
            with self.subTest(moment=moment):
                self.rewards.submissions.clear()
                self.online()
                publication_send.keep_submission(self.folder, self.entry()["key"], {})
                real = content_rewards.Access.submit

                def cut(access, *arguments):
                    if moment == "after":
                        real(access, *arguments)
                    raise Cut

                with patch.object(content_rewards.Access, "submit", cut), self.assertRaises(Cut):
                    self.command()
                self.assertEqual(self.command()[0], 0)
                self.assertEqual(self.sent(), [("cmp_1", REEL)])

    def test_a_submitted_post_is_not_submitted_twice(self):
        self.online()
        self.command()
        code, text = self.command()
        self.assertEqual(code, 1)
        self.assertIn("(already_submitted)", text)
        self.assertEqual(len(self.sent()), 1)

    def test_the_follow_up_does_not_erase_the_submission(self):
        """The application may write what it read before the submission."""
        self.online()
        old = self.entry()
        self.command()
        publication_send.keep(self.folder, {**old, "told": ["link"]})
        self.assertEqual((self.entry()["told"], self.entry()["submission"]["state"]), (["link"], "submitted"))

    def test_an_unknown_post_or_campaign(self):
        self.assertIn("(unknown_post)", self.command(post="99-instagram")[1])
        with contextlib.redirect_stdout(io.StringIO()) as out, self.assertRaises(SystemExit):
            arguments = cli.build_parser().parse_args(["rewards", "submit", "nowhere", "01-instagram", "--to", "cmp_1"])
            arguments.func(arguments)
        self.assertIn("nowhere", out.getvalue())


if __name__ == "__main__":
    unittest.main()
