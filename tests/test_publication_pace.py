"""A plan with a pace: the first post at once, then one per interval, never during the American night. Nothing leaves this PC."""
import unittest
from datetime import datetime, timedelta, timezone

from tests.test_publication_send import START, Cut, SendCase
from tools.publication import check_plan
from tools.publication_pace import next_slot

PACE = {"every_minutes": {"instagram": 60, "youtube": 120}, "us_day": True}


def at(text):
    return datetime.fromisoformat(text).replace(tzinfo=timezone.utc)


class Slots(unittest.TestCase):
    def slot(self, earliest, previous=None, platform="instagram", **changes):
        return next_slot({**PACE, **changes}, platform, previous and at(previous), at(earliest))

    def test_first_post_at_the_next_whole_minute(self):
        self.assertEqual(self.slot("2026-12-28T14:07:01"), at("2026-12-28T14:08"))
        self.assertEqual(self.slot("2026-12-28T14:07"), at("2026-12-28T14:07"))

    def test_interval_of_each_platform(self):
        self.assertEqual(self.slot("2026-12-28T14:00", "2026-12-28T14:07"), at("2026-12-28T15:07"))
        self.assertEqual(self.slot("2026-12-28T14:00", "2026-12-28T14:07", "youtube"), at("2026-12-28T16:07"))

    def test_an_old_post_does_not_delay_the_next_one(self):
        self.assertEqual(self.slot("2026-12-28T14:00", "2026-12-27T14:00"), at("2026-12-28T14:00"))

    def test_night_in_new_york_in_winter(self):
        self.assertEqual(self.slot("2026-12-29T05:00"), at("2026-12-29T05:00"))  # Midnight there.
        self.assertEqual(self.slot("2026-12-29T05:01"), at("2026-12-29T11:00"))
        self.assertEqual(self.slot("2026-12-29T10:59"), at("2026-12-29T11:00"))
        self.assertEqual(self.slot("2026-12-29T05:01", us_day=False), at("2026-12-29T05:01"))

    def test_night_in_new_york_in_summer_and_when_the_clocks_change(self):
        self.assertEqual(self.slot("2027-07-01T04:30"), at("2027-07-01T10:00"))
        self.assertEqual(self.slot("2027-03-14T06:00"), at("2027-03-14T10:00"))  # Summer time starts during that night.
        self.assertEqual(self.slot("2027-11-07T05:00"), at("2027-11-07T11:00"))  # And ends during this one.


class PaceSend(SendCase):
    """Three clips on Instagram and one on YouTube."""

    def setUp(self):
        super().setUp()
        self.plan["pace"] = PACE
        self.youtube["at"] = self.instagram["at"] = None
        for number in (2, 3):
            clip = self.clip.with_name(f"0{number}.mp4")
            clip.write_bytes(b"clip %d" % number)
            self.plan["posts"].append({**self.instagram, "id": f"0{number}-instagram", "clip": str(clip)})
        self.save()

    def times(self):
        return {entry["post"]: entry["at"][11:16] for entry in self.registry()}

    def test_starts_at_once_then_counts_the_intervals(self):
        report = check_plan(self.path, START)
        self.assertEqual((report["ready"], report["pace"]), (True, PACE))
        expected = {"01-youtube": "12:05", "01-instagram": "12:05", "02-instagram": "13:05", "03-instagram": "14:05"}
        self.assertEqual({post["id"]: post["at"][11:16] for post in report["calendar"]}, expected)
        report = self.send()
        self.assertEqual((report["done"], self.times()), (True, expected))
        self.assertEqual({post["id"]: post["at"][11:16] for post in report["calendar"]}, expected)
        self.assertEqual(sorted(post["body"]["scheduledTime"][11:16] for post in self.schedchie.posts), sorted(expected.values()))

    def test_the_agreement_holds_later_but_not_for_another_pace(self):
        self.schedchie.now += timedelta(hours=1)
        self.assertEqual(check_plan(self.path, self.schedchie.now)["fingerprint"], self.approved)
        self.plan["pace"] = {**PACE, "every_minutes": {"instagram": 30, "youtube": 120}}
        self.write(self.path, self.plan)
        self.assertEqual((self.send()["problems"][0]["code"], self.schedchie.posts), ("not_approved", []))

    def test_a_cut_keeps_the_intervals(self):
        for number in range(1, 13):
            for moment in ("before", "after"):
                with self.subTest(number=number, moment=moment):
                    self.setUp()
                    self.schedchie.cut = (number, moment)
                    try:
                        self.send()
                    except Cut:
                        self.schedchie.cut = None
                        self.schedchie.now += timedelta(hours=3)
                        self.assertTrue(self.send()["done"])
                    dates = sorted(post["body"]["scheduledTime"] for post in self.schedchie.posts if post["body"]["accountIds"] == ["178"])
                    dates = [datetime.fromisoformat(date.replace("Z", "+00:00")) for date in dates]
                    self.assertEqual((len(self.schedchie.posts), len(dates)), (4, 3))
                    self.assertTrue(all(after - before >= timedelta(hours=1) for before, after in zip(dates, dates[1:])), dates)

    def test_a_slow_upload_moves_the_first_post(self):
        answer = self.schedchie.upload

        def slow(options, body):
            self.schedchie.now += timedelta(minutes=9)
            return answer(options, body)
        self.schedchie.upload = slow
        self.assertTrue(self.send()["done"])
        self.assertEqual(self.times()["01-youtube"], "12:13")

    def test_a_second_plan_waits_for_the_posts_of_the_first(self):
        self.send()
        clip = self.clip.with_name("04.mp4")
        clip.write_bytes(b"clip 4")
        self.plan["posts"] = [{**self.instagram, "id": "04-instagram", "clip": str(clip)}]
        report = check_plan(self.write(self.root / "other.json", self.plan), START)
        self.assertEqual((report["ready"], report["calendar"][0]["at"][11:16]), (True, "15:05"))

    def test_a_date_or_a_wrong_pace_is_refused(self):
        self.youtube["at"] = "2026-12-28T17:00:00Z"
        self.refused("invalid_date", "01-youtube")
        self.youtube["at"] = None
        for pace in ({"us_day": True}, {**PACE, "every_minutes": {"instagram": 60}}, {**PACE, "every_minutes": {"instagram": -1, "youtube": 120}},
                     {**PACE, "hours": 2}, []):
            with self.subTest(pace):
                self.plan["pace"] = pace
                self.refused("invalid_plan", saying="pace")
