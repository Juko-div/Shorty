"""Submitting alone to a false Content Rewards: once per post, only where the user agreed, never after thirty minutes."""
import json
import os
import unittest
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
from unittest.mock import patch

import httpx

from tests.test_content_rewards import SECRETS, FalseRewards
from tests.test_publication_send import START, Cut, SendCase
from tools import app_campaigns, app_service, auto_submission, content_rewards, publication_send, publication_watch, rewards_account, submission
from tools.content_rewards import RewardsError
from tools.publication import moment

REEL = "https://www.instagram.com/reel/abc/"


class Connected(SendCase):
    """Two posts sent by a false Schedchie. The user connected their account, and turned the submission on for this campaign."""

    def setUp(self):
        super().setUp()
        self.rewards = FalseRewards()
        for patcher in (patch.object(content_rewards, "_client", lambda: httpx.Client(transport=httpx.MockTransport(self.rewards))),
                        patch.object(content_rewards.webbrowser, "open", self.rewards.open), patch.object(content_rewards.time, "sleep", lambda _: None),
                        patch.object(publication_watch, "HOME", self.root), patch.object(app_service, "HOME", self.root),
                        patch.dict(os.environ, {"SHORTY_ACCOUNT": str(self.root / "account")})):
            patcher.start()
            self.addCleanup(patcher.stop)
        self.schedchie.now = START
        self.send()
        rewards_account.connect()
        auto_submission.turn_on(self.folder, "cmp_1")
        self.at = moment(self.entry()["at"])
        self.news = []

    def entry(self, platform="instagram"):
        return next(entry for entry in self.registry() if entry["platform"] == platform)

    def online(self, **changes):
        publication_send.keep(self.folder, {**self.entry(), "state": "published", "url": REEL, "published_at": self.entry()["at"], **changes})

    def look(self, minutes=None):
        if minutes is not None:
            self.schedchie.now = self.at + timedelta(minutes=minutes)
        answer = publication_watch.look(self.schedchie.now)
        self.news += [item["kind"] for item in answer["news"] if item["platform"] != "youtube"]
        return answer

    def follow(self, until):
        """Look each time it is asked, as the application does."""
        while self.schedchie.now <= self.at + timedelta(minutes=until):
            answer = self.look()
            if answer["next"] is None:
                break
            self.schedchie.now += timedelta(seconds=max(5, answer["next"]))

    def sent(self):
        return [(item["campaign"], item["url"]) for item in self.rewards.submissions.values()]

    def submission(self):
        return self.entry().get("submission") or {}


class AutoSubmissionTests(Connected):
    def test_the_link_is_submitted_as_soon_as_it_is_there(self):
        number = self.entry()["number"]
        self.schedchie.now = self.at
        self.schedchie.publish(number)
        self.schedchie.live[number] = REEL
        self.follow(5)
        self.assertEqual(self.sent(), [("cmp_1", REEL)])
        self.assertLessEqual(moment(self.submission()["submitted_at"]) - self.at, timedelta(minutes=5))
        self.follow(60)
        self.assertEqual((len(self.sent()), self.news), (1, ["submitted"]))

    def test_nothing_leaves_without_the_agreement_of_the_user(self):
        for case in ("never on", "turned off", "by hand", "link by hand", "private", "online too long before"):
            with self.subTest(case):
                self.rewards.submissions.clear()
                (self.folder / "rewards.json").unlink(missing_ok=True)
                publication_send.keep_submission(self.folder, self.entry()["key"], None)
                self.schedchie.now = self.at if case != "online too long before" else self.at + timedelta(minutes=31)
                if case != "never on":
                    auto_submission.turn_on(self.folder, "cmp_1")
                if case == "turned off":
                    auto_submission.turn_off(self.folder)
                self.online(by_hand=case == "by hand", link_by_hand=case == "link by hand", visibility="private" if case == "private" else "public")
                self.look(2 if case != "online too long before" else 32)
                self.assertEqual((self.sent(), self.submission()), ([], {}))

    def test_a_failure_is_tried_again_without_a_double(self):
        self.online()
        self.rewards.answers = [{"code": "timeout", "detail": "Wait."}, httpx.ReadTimeout("lost"), {"code": "http_503", "detail": "Wait."}]
        self.schedchie.now = self.at + timedelta(minutes=2)
        self.follow(6)
        self.assertEqual((self.sent(), self.submission()["state"]), ([("cmp_1", REEL)], "submitted"))

    def test_every_change_of_the_registry_calls_a_look_but_not_an_attempt(self):
        self.online()
        self.rewards.answers = [{"code": "service_unavailable", "detail": "Wait."}] * 9
        self.look(2)
        first = self.submission()
        self.schedchie.now += timedelta(seconds=5)
        self.look()
        self.assertEqual((self.submission(), len(self.rewards.answers)), (first, 8))

    def test_a_lasting_failure_is_told_in_time_then_stops_at_thirty_minutes(self):
        self.online()
        self.rewards.answers = [{"code": "service_unavailable", "detail": "Wait."}] * 500
        self.schedchie.now = self.at + timedelta(minutes=2)
        while self.schedchie.now < self.at + timedelta(minutes=16):
            self.assertTrue(self.look()["urgent"])
            self.schedchie.now += timedelta(seconds=30)
        self.assertIn("unsubmitted", self.news)
        self.follow(90)
        self.assertEqual((self.submission()["state"], self.news.count("missed"), self.news.count("unsubmitted")), ("missed", 1, 1))
        self.assertLessEqual(moment(self.submission()["tried_at"]), self.at + timedelta(minutes=30))

    def test_a_link_found_too_late_is_not_submitted(self):
        self.online(url=None)
        self.look(5)
        self.look(31)
        self.online(submission=self.submission())
        self.look(32)
        self.assertEqual((self.sent(), self.submission()["state"], self.news.count("missed")), ([], "missed", 1))

    def test_a_refusal_is_kept_with_its_reason_and_not_tried_again(self):
        self.online()
        self.rewards.answers = [{"code": "conflict", "detail": "This account is not linked."}]
        self.look(2)
        self.follow(40)
        self.assertEqual((self.sent(), self.submission()["state"], self.news), ([], "refused", ["refused"]))
        self.assertIn("not linked", self.submission()["reason"])
        self.assertTrue(auto_submission.read_setting(self.folder)["on"])

    def other(self, key, minutes, **submission):
        """Another post of this account, online `minutes` after the first one."""
        at = publication_send.utc(self.at + timedelta(minutes=minutes))
        publication_send.keep(self.folder, {**self.entry(), "key": key, "url": f"{REEL}{key}", "at": at, "published_at": at, "told": [], "submission": submission or None})

    def test_a_campaign_that_takes_nothing_more_is_turned_off(self):
        self.online()
        self.rewards.answers = [{"code": "creator_cap_reached", "detail": "Cap."}]
        self.look(2)
        setting = auto_submission.read_setting(self.folder)
        self.assertEqual((setting["on"], setting["stopped"]["code"], self.news), (False, "creator_cap_reached", ["refused"]))

    def test_too_many_clips_waiting_stops_the_campaign_at_the_second_refusal(self):
        """Content Rewards says « conflict », as for a post already submitted: one refusal alone does not stop anything."""
        self.online()
        self.rewards.answers = [{"code": "conflict", "detail": "Too many submissions wait."}] * 9
        self.look(2)
        self.assertTrue(auto_submission.read_setting(self.folder)["on"])
        self.other("second", 60)
        self.look(62)
        self.assertEqual((auto_submission.read_setting(self.folder)["on"], auto_submission.read_setting(self.folder)["stopped"]["code"]), (False, "conflict"))
        self.other("third", 120)
        self.look(122)
        self.assertEqual(len(self.rewards.answers), 7)
        auto_submission.turn_on(self.folder, "cmp_1")
        self.other("fourth", 180)
        self.look(182)
        self.assertTrue(auto_submission.read_setting(self.folder)["on"])  # The user started again: the count too.

    def test_two_refusals_apart_do_not_stop_the_campaign(self):
        self.online()
        no = {"code": "conflict", "detail": "Already submitted."}
        self.rewards.answers = [no, None, no]
        self.look(2)
        for number in (1, 2):
            self.other(f"post{number}", number * 60)
            self.look(number * 60 + 2)
        self.assertEqual((auto_submission.read_setting(self.folder)["on"], len(self.sent()), self.rewards.answers), (True, 1, []))

    def test_a_platform_that_the_campaign_does_not_take_is_left_alone(self):
        youtube = self.entry("youtube")
        publication_send.keep(self.folder, {**youtube, "state": "published", "url": "https://youtu.be/a", "published_at": youtube["at"]})
        self.schedchie.now = moment(youtube["at"]) + timedelta(minutes=2)
        self.assertEqual([item["kind"] for item in self.look()["news"] if item["platform"] == "youtube"], ["link"])
        self.assertEqual((self.sent(), self.entry("youtube").get("submission")), ([], None))
        self.rewards.campaigns[1]["platforms"].append({"platform": "youtube"})  # The campaign takes it later.
        self.schedchie.now += timedelta(minutes=11)
        self.look()
        self.assertEqual(self.sent(), [("cmp_1", "https://youtu.be/a")])

    def test_a_long_answer_does_not_push_the_next_post_out_of_time(self):
        self.online()
        self.other("second", 0)
        real = content_rewards.Access.submit

        def slow(access, *arguments):
            done = real(access, *arguments)
            self.schedchie.now += timedelta(minutes=2)
            return done
        with patch.object(content_rewards.Access, "submit", slow):
            self.look(29)
        self.assertEqual(len(self.sent()), 1)
        self.assertEqual(sorted(entry["submission"]["state"] for entry in self.registry() if entry["platform"] == "instagram"), ["missed", "submitted"])

    def test_the_firewall_is_a_passing_failure(self):
        self.online()
        self.rewards.answers = [{"code": "http_403", "detail": "Blocked."}]
        self.look(2)
        self.look(3)
        self.assertEqual(self.sent(), [("cmp_1", REEL)])

    def test_a_command_that_read_an_old_registry_makes_no_double(self):
        self.online()
        old = self.entry()
        self.look(2)
        with rewards_account.connection() as client:
            done = submission.try_once(rewards_account.KeptAccess(client), self.folder, old, "cmp_1")
        self.assertEqual((done["state"], len(self.sent()), self.submission()["state"]), ("submitted", 1, "submitted"))

    def test_a_cut_before_or_after_the_submission_makes_one_only(self):
        for when in ("before", "after"):
            with self.subTest(when):
                self.rewards.submissions.clear()
                publication_send.keep_submission(self.folder, self.entry()["key"], None)
                self.online()
                real = content_rewards.Access.submit

                def cut(access, *arguments):
                    if when == "after":
                        real(access, *arguments)
                    raise Cut

                with patch.object(content_rewards.Access, "submit", cut), self.assertRaises(Cut):
                    self.look(2)
                self.look(3)
                self.assertEqual((self.sent(), self.submission()["state"]), ([("cmp_1", REEL)], "submitted"))

    def test_the_decision_is_read_and_a_rejection_told_once(self):
        self.online()
        self.look(2)
        next(iter(self.rewards.submissions.values())).update(status="rejected", comment="Wrong hook")
        self.look(60)
        self.assertEqual(self.submission()["status"], "pending")
        self.look(60 * 4)
        self.look(60 * 8)
        self.assertEqual((self.submission()["status"], self.submission()["comment"], self.news), ("rejected", "Wrong hook", ["submitted", "rejected"]))

    def test_the_pc_stays_awake_for_the_coming_night_only(self):
        self.assertFalse(self.look(-13 * 60)["awake"])  # The post on YouTube, which this campaign does not take, changes nothing.
        self.assertLessEqual(self.look(-13 * 60)["next"], 3600)
        self.assertTrue(self.look(-11 * 60)["awake"])
        self.online()
        self.look(2)
        self.assertFalse(self.look(3)["awake"])
        auto_submission.turn_off(self.folder)
        self.assertFalse(self.look(-60)["awake"])

    def test_the_page_says_where_each_submission_is(self):
        def shown():
            clips = [{"id": "a", "campaign": "One", "trial": False, "versions": [{"file": self.entry()["clip"], "title": "A"}]}]
            campaign = next(item for item in app_campaigns.campaigns(self.root, clips) if item["id"] == "essai")
            return campaign["rewards"], next(post["submission"] for clip in campaign["clips"] for post in clip["posts"] if post["platform"] == "instagram")
        self.schedchie.now = self.at + timedelta(minutes=2)
        self.assertIsNone(shown()[1])
        self.online()
        self.assertEqual((shown()[1]["state"], shown()[0]["on"], shown()[0]["account"]["connected"]), ("waiting", True, True))
        self.look()
        self.assertEqual(shown()[1]["state"], "submitted")
        self.assertNotIn("secret", json.dumps(shown()))


class AccountTests(Connected):
    def test_the_connection_is_unreadable_on_the_disk(self):
        self.online()
        self.look(2)
        for file in self.root.rglob("*"):
            if file.is_file():
                for secret in SECRETS:
                    self.assertNotIn(secret.encode(), file.read_bytes(), file)
        self.assertNotIn("secret", json.dumps(rewards_account.state()))

    def test_each_authorization_is_used_once(self):
        """The false server refuses one that comes back, as the real one does."""
        for hours in range(1, 6):
            self.schedchie.now = START + timedelta(hours=hours)
            self.assertEqual(len(auto_submission.choices("x")), 3)
        self.assertEqual(self.rewards.renewed, 5)
        auto_submission.choices("x")
        self.assertEqual(self.rewards.renewed, 5)  # Still good for a few minutes.

    def test_a_token_that_ends_early_is_replaced(self):
        self.rewards.expired = 1
        self.assertEqual(len(auto_submission.choices("x")), 3)
        self.assertTrue(rewards_account.state()["connected"])

    def test_a_connection_that_is_over_is_told_once_and_nothing_is_lost(self):
        self.online()
        self.rewards.renewed = 7  # What this PC keeps does not work any more.
        self.look(2)
        self.look(3)
        self.assertEqual((self.news.count("signed_out"), rewards_account.state()["lost"], self.sent()), (1, True, []))
        self.rewards.renewed = 0
        rewards_account.connect()
        self.look(6)
        self.assertEqual(self.sent(), [("cmp_1", REEL)])

    def test_a_cut_network_does_not_end_the_connection(self):
        self.online()
        self.rewards.down = "/oauth2/token"
        self.look(2)
        self.assertTrue(rewards_account.state()["connected"])
        self.rewards.down = None
        self.look(4)
        self.assertEqual(self.sent(), [("cmp_1", REEL)])

    def test_ninety_days_then_the_user_signs_in_again(self):
        self.schedchie.now = START + timedelta(days=91)
        self.assertEqual((rewards_account.state()["connected"], rewards_account.state()["lost"]), (False, True))
        with self.assertRaises(RewardsError) as refused:
            auto_submission.choices("x")
        self.assertEqual(refused.exception.code, "signed_out")

    def test_an_unused_connection_is_kept_alive(self):
        publication_send._write(self.folder, lambda posts: [])
        for _ in range(12):  # Only the date that each look asks for.
            self.schedchie.now += timedelta(seconds=self.look()["next"])
            if self.schedchie.now > START + timedelta(days=60):
                break
        self.assertTrue(rewards_account.state()["connected"])
        self.assertGreaterEqual(self.rewards.renewed, 4)
        self.assertEqual(self.news, [])

    def test_the_end_is_told_before_and_after_even_without_a_post(self):
        publication_send._write(self.folder, lambda posts: [])
        dates = {}
        while (answer := self.look())["next"]:
            for item in answer["news"]:
                dates.setdefault(item["kind"], []).append((self.schedchie.now - START).days)
            self.schedchie.now += timedelta(seconds=max(5, answer["next"]))
        dates.update({item["kind"]: [(self.schedchie.now - START).days] for item in answer["news"]})
        self.assertEqual((dates, self.look()["news"]), ({"ending": [87], "signed_out": [90]}, []))

    def test_two_looks_at_once_renew_once(self):
        self.schedchie.now = START + timedelta(hours=1)
        with rewards_account.connection() as client, ThreadPoolExecutor(6) as pool:
            tokens = list(pool.map(lambda _: rewards_account.KeptAccess(client).token(), range(6)))
        self.assertEqual((len(set(tokens)), self.rewards.renewed), (1, 1))

    def test_a_renewal_without_an_answer_is_told_and_nothing_is_written_as_sent(self):
        self.online()
        self.rewards.lost = [httpx.ReadTimeout("lost")]
        self.look(2)
        self.assertEqual(self.submission(), {})
        self.look(3)
        self.look(32)
        self.assertEqual((self.news.count("signed_out"), self.submission()["state"], self.submission()["code"]), (1, "missed", "too_late"))

    def test_cutting_the_access_stops_the_next_submission(self):
        self.assertTrue(rewards_account.disconnect())
        self.assertIn("refresh-secret", self.rewards.revoked)
        self.online()
        self.look(2)
        self.assertEqual((self.sent(), rewards_account.state()["connected"]), ([], False))

    def test_the_access_is_forgotten_here_even_without_an_answer(self):
        self.rewards.revoke_status = 500
        self.assertFalse(rewards_account.disconnect())
        self.assertFalse(rewards_account.state()["connected"])

    def test_the_closest_campaign_is_proposed_only_when_it_stands_out(self):
        self.rewards.campaigns = [{"id": f"cmp_{name}", "name": name, "status": status, "platforms": []} for name, status in
                                  (("Other", "active"), ("CAYLUS GTA 6", "active"), ("Caylus GTA 6 old", "paused"))]
        self.assertEqual([(item["name"], item["likely"]) for item in auto_submission.choices("Caylus GTA 6 x Good Kernel")], [("CAYLUS GTA 6", True), ("Other", False)])
        self.assertFalse(any(item["likely"] for item in auto_submission.choices("Hey Girls Podcast")))
        with self.assertRaises(RewardsError):
            auto_submission.turn_on(self.folder, "cmp_Caylus GTA 6 old")


if __name__ == "__main__":
    unittest.main()
