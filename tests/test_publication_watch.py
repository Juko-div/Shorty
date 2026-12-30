"""The follow-up of the posts by the application: few requests, each news told once, and the link within five minutes."""
import json
import unittest
from datetime import timedelta
from unittest.mock import patch

from tests.test_publication_send import START, SendCase
from tools import publication_send, publication_watch

REEL = "https://www.instagram.com/reel/abc/"


class WatchTests(SendCase):
    """Two posts, on YouTube then on Instagram, sent by a false Schedchie."""

    def setUp(self):
        super().setUp()
        home = patch.object(publication_watch, "HOME", self.root)
        home.start()
        self.addCleanup(home.stop)
        self.send()
        self.schedchie.calls.clear()
        self.numbers = {entry["platform"]: entry["number"] for entry in self.registry()}
        self.at = {entry["platform"]: publication_send.moment(entry["at"]) for entry in self.registry()}

    def look(self, at=None):
        if at:
            self.schedchie.now = at
        return publication_watch.look(self.schedchie.now)

    def follow(self, platform, until, online=None, link=None):
        """Look each time it is asked, as the application does. Return [(seconds after the hour of the post, news)]."""
        start, told = self.at[platform], []
        self.schedchie.now = start
        while (self.schedchie.now - start).total_seconds() <= until:
            now = (self.schedchie.now - start).total_seconds()
            if online is not None and now >= online and not self.post(platform)["successCount"]:
                self.schedchie.publish(self.numbers[platform])
            if link is not None and now >= link:
                self.schedchie.live[self.numbers[platform]] = REEL
            answer = self.look()
            told += [(now, item["kind"]) for item in answer["news"] if item["platform"] == platform]
            if answer["next"] is None:
                break
            self.schedchie.now += timedelta(seconds=max(5, answer["next"]))
        return told

    def post(self, platform):
        return next(post for post in self.schedchie.posts if post["_id"] == self.numbers[platform])

    def test_nothing_is_asked_before_the_first_post(self):
        answer = self.look(START)
        self.assertEqual((answer["news"], answer["error"], self.schedchie.calls), ([], None, []))
        first = min(self.at.values())
        self.assertAlmostEqual(answer["next"], (first - START).total_seconds() + 60, delta=1)

    def only(self, platform):
        path = self.campaign / "publications" / "registry.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        data["posts"] = [entry for entry in data["posts"] if entry["platform"] == platform]
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_the_link_comes_with_three_requests_at_most(self):
        self.only("instagram")
        self.assertEqual(self.follow("instagram", 3600, online=70, link=70), [(120, "link")])
        self.assertEqual(self.schedchie.calls, ["get-post", "get-post", "get-account-analytics"])
        self.assertEqual(self.look(self.schedchie.now + timedelta(days=2)), {"news": [], "next": None, "error": None, "urgent": False, "awake": False})
        self.assertEqual(len(self.schedchie.calls), 3)

    def test_wherever_the_post_goes_out_the_user_knows_within_five_minutes(self):
        self.only("instagram")
        for online in range(0, 241, 20):
            with self.subTest(online=online):
                self.post("instagram").update(processingStatus="pending", successCount=0, publishResults=[])
                self.schedchie.live.clear()
                self.schedchie.read.clear()
                self.forget()
                (seconds, kind), = self.follow("instagram", 1200, online=online, link=online)
                self.assertEqual(kind, "link")
                self.assertLessEqual(seconds - online, 300)

    def forget(self):
        path = self.campaign / "publications" / "registry.json"
        data = json.loads(path.read_text(encoding="utf-8"))
        for entry in data["posts"]:
            for name in ("asked_at", "read_at", "online_at", "told", "url", "published_at"):
                entry.pop(name, None)
            entry["state"] = "scheduled"
        path.write_text(json.dumps(data), encoding="utf-8")

    def test_a_late_link_is_told_once_then_the_link(self):
        self.only("instagram")
        told = self.follow("instagram", 4 * 3600, online=10, link=1500)
        self.assertEqual([kind for _, kind in told], ["late", "link"])
        self.assertLessEqual(told[0][0], 60 + 300 + 15)
        self.assertLessEqual(len(self.schedchie.calls), 16)

    def test_a_post_that_does_not_go_out_is_told_and_the_questions_stop(self):
        self.only("instagram")
        self.assertEqual(self.follow("instagram", 10 * 86400), [(300, "late")])
        self.assertLessEqual(len(self.schedchie.calls), len(publication_watch.STEPS))
        self.assertIsNone(self.look()["next"])

    def test_a_failure_is_told_once(self):
        self.only("instagram")
        self.post("instagram").update(processingStatus="failed", failureCount=1)
        self.assertEqual([item for item in self.follow("instagram", 3600) if item[1] == "failed"], [(60, "failed")])
        self.assertEqual(self.look()["news"], [])

    def refused(self, minutes, **changes):
        """The post was refused at its hour, after its second chance. Look every time it is asked during `minutes`, and return the news."""
        self.post("instagram").update(processingStatus="failed", failureCount=1, publishResults=[{"success": False, "error": "locked"}], **changes)
        entry, = self.registry()
        publication_send.keep(self.campaign / "publications", {**entry, "retried": {"at": entry["at"], "why": "locked"}})
        return self.follow("instagram", minutes * 60)

    def sent_again(self, at):
        """The user starts it again in Schedchie, which gives it a new hour."""
        self.post("instagram").update(scheduledTime=publication_send.utc(at), failureCount=0)
        self.schedchie.publish(self.numbers["instagram"])
        self.schedchie.live[self.numbers["instagram"]] = REEL

    def test_a_failed_post_sent_again_brings_its_link_within_five_minutes(self):
        """Seen on 28 December 2026: Instagram locked the account at 19:00, the post went out at 20:10 and nobody was told."""
        self.only("instagram")
        self.assertEqual(self.refused(70), [(60, "failed")])
        again = self.schedchie.now
        self.sent_again(again)
        found = None
        while found is None and self.schedchie.now - again < timedelta(minutes=10):
            answer = self.look()
            found = next((item["kind"] for item in answer["news"]), None)
            if found is None:
                self.schedchie.now += timedelta(seconds=max(5, answer["next"]))
        self.assertEqual(found, "link")
        self.assertLessEqual((self.schedchie.now - again).total_seconds(), 300)
        entry, = self.registry()
        self.assertEqual((entry["state"], entry["url"], entry.get("error")), ("published", REEL, None))

    def test_a_second_failure_is_told_too(self):
        self.only("instagram")
        self.refused(10)
        self.post("instagram").update(scheduledTime=publication_send.utc(self.schedchie.now))
        self.schedchie.now += timedelta(seconds=250)
        self.assertEqual([item["kind"] for item in self.look()["news"]], ["failed"])
        self.assertEqual(self.look()["news"], [])

    def test_a_failure_nobody_repairs_asks_little_then_stops(self):
        self.only("instagram")
        self.assertEqual(self.refused(10 * 24 * 60), [(60, "failed")])
        self.assertLessEqual(len(self.schedchie.calls), 45)
        self.assertIsNone(self.look()["next"])

    def test_what_happened_while_the_application_was_closed_is_told_at_once(self):
        for number in self.numbers.values():
            self.schedchie.publish(number, videoId="3hRCwod_Axw")
        self.schedchie.live[self.numbers["instagram"]] = REEL
        answer = self.look(max(self.at.values()) + timedelta(days=1))
        self.assertEqual({(item["kind"], item["platform"], item["link"]) for item in answer["news"]}, {("link", "youtube", True), ("link", "instagram", True)})
        self.assertEqual(self.schedchie.calls.count("get-account-analytics"), 1)

    def test_without_a_connection_nothing_is_lost(self):
        self.only("instagram")
        self.schedchie.publish(self.numbers["instagram"])
        self.schedchie.live[self.numbers["instagram"]] = REEL
        self.schedchie.fail["get-post"] = {"exit": 4, "code": "unavailable"}
        answer = self.look(self.at["instagram"] + timedelta(seconds=60))
        self.assertEqual((answer["news"], answer["error"]), ([], "unavailable"))
        answer = self.look(self.at["instagram"] + timedelta(seconds=300))
        self.assertEqual([(item["kind"], item["online"]) for item in answer["news"]], [("late", False)])
        self.schedchie.fail.clear()
        self.assertEqual([item["kind"] for item in self.look(self.at["instagram"] + timedelta(seconds=900))["news"]], ["link"])

    def test_a_link_pasted_by_hand_is_never_followed(self):
        folder = self.campaign / "publications"
        (folder / "registry.json").unlink()
        publication_send.add_link(folder, "clip.mp4", next(self.root.rglob("*.mp4")), REEL)
        self.assertEqual(self.look(START + timedelta(days=1)), {"news": [], "next": None, "error": None, "urgent": False, "awake": False})
        self.assertEqual(self.schedchie.calls, [])


if __name__ == "__main__":
    unittest.main()
