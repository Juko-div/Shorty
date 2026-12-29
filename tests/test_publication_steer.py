"""Publishing now, changing the hour and the reserve, with a false Schedchie. Nothing leaves this PC."""
import json
from datetime import timedelta
from unittest.mock import patch

from tests.test_publication_send import START, Cut, SendCase
from tools import app_campaigns, app_service, publication_send, publication_steer, publication_watch
from tools.publication import last_post, moment
from tools.publication_pace import read_rhythm, utc
from tools.publication_steer import proposal, steer, waiting


class SteerCase(SendCase):
    """One post on YouTube and one on Instagram, both waiting for their hour."""

    def setUp(self):
        super().setUp()
        self.send()
        self.schedchie.calls.clear()
        home = patch.object(publication_watch, "HOME", self.root)
        home.start()
        self.addCleanup(home.stop)

    def entry(self, platform="youtube"):
        return next(entry for entry in self.registry() if entry["platform"] == platform)

    def real(self, platform="youtube"):
        number = self.entry(platform)["number"]
        return next(post for post in self.schedchie.posts if post["_id"] == number)

    def move(self, when, platform="youtube"):
        return steer(self.folder, [{"key": self.entry(platform)["key"], "when": when}])

    def same_date(self, platform="youtube"):
        return moment(self.entry(platform)["at"]) == moment(self.real(platform)["scheduledTime"])


class Buttons(SteerCase):
    def test_publish_leaves_in_three_minutes_with_one_request(self):
        now = self.schedchie.now
        self.assertEqual(self.move("now"), [])
        self.assertEqual((moment(self.real()["scheduledTime"]), self.schedchie.calls), (now + timedelta(minutes=3), ["reschedule-post"]))
        self.assertTrue(self.same_date())
        self.assertNotIn("moving", self.entry())

    def test_a_second_click_changes_nothing(self):
        self.move("now")
        self.schedchie.now += timedelta(seconds=2)
        before = self.real()["scheduledTime"]
        self.assertEqual((self.move("now"), self.real()["scheduledTime"], self.schedchie.calls), ([], before, ["reschedule-post"]))
        self.assertEqual(len(self.schedchie.posts), 2)

    def test_reserve_then_publish_then_cancel(self):
        for when, held in (("reserve", True), ("now", False), ("reserve", True)):
            self.assertEqual(self.move(when), [])
            self.assertEqual((bool(self.entry().get("held")), self.entry()["state"], self.same_date()), (held, "scheduled", True))
        self.assertGreater(moment(self.entry()["at"]), self.schedchie.now + timedelta(days=364))

    def test_another_hour(self):
        at = utc(self.schedchie.now + timedelta(hours=9))
        self.assertEqual((self.move(at), self.entry()["at"], self.same_date()), ([], at, True))

    def test_an_hour_too_close_or_past_moves_nothing_of_the_batch(self):
        far, near = utc(self.schedchie.now + timedelta(hours=3)), utc(self.schedchie.now + timedelta(minutes=2))
        moves = [{"key": self.entry("instagram")["key"], "when": far}, {"key": self.entry()["key"], "when": near}]
        self.assertEqual([item["why"] for item in steer(self.folder, moves)], ["too_soon", "too_soon"])
        self.assertEqual(self.schedchie.calls, [])

    def test_a_post_that_failed_is_tried_again(self):
        self.real().update(processingStatus="failed", failureCount=1)
        publication_send.keep(self.folder, {**publication_send.follow(self.entry()), "told": ["failed"], "failed_at": utc(self.schedchie.now)})
        self.assertEqual((self.entry()["state"], self.move("now"), self.entry()["state"]), ("failed", [], "scheduled"))
        self.assertFalse({"told", "failed_at", "error"} & set(self.entry()))

    def test_a_post_already_out_stays_and_the_registry_learns_it(self):
        self.schedchie.publish(self.entry()["number"], url="https://www.youtube.com/watch?v=abcdefghijk")
        self.assertEqual([item["why"] for item in self.move("reserve")], ["left"])
        self.assertEqual((self.entry()["state"], self.entry().get("held")), ("published", None))

    def test_a_post_removed_from_schedchie(self):
        self.schedchie.posts.remove(self.real())
        self.assertEqual([item["why"] for item in self.move("now")], ["gone"])

    def test_a_post_whose_hour_has_come_is_not_touched(self):
        self.schedchie.now = moment(self.entry()["at"])
        self.assertEqual(([item["why"] for item in self.move("reserve")], self.schedchie.calls), (["left"], []))


class Troubles(SteerCase):
    def test_refused_by_schedchie_keeps_the_former_state(self):
        self.move("reserve")
        before = self.entry()["at"]
        self.schedchie.fail["reschedule-post"] = {"message": "not today"}
        refused = self.move("now")
        self.assertEqual((refused[0]["why"], refused[0]["message"]), ("tool_error", "not today"))
        self.assertEqual((self.entry()["held"], self.entry()["at"], "moving" in self.entry()), (True, before, False))

    def test_done_but_the_answer_was_lost(self):
        self.schedchie.fail["reschedule-post"] = {"timeout": True, "done": True}
        self.assertEqual((self.move("reserve"), self.entry()["held"], self.same_date()), ([], True, True))

    def test_no_answer_at_all_is_settled_by_the_follow_up(self):
        self.schedchie.fail = {"reschedule-post": {"timeout": True, "done": True}, "get-post": {"exit": 4, "code": "network"}}
        self.assertTrue(self.move("now")[0]["stop"])
        self.assertIn("moving", self.entry())
        self.schedchie.fail.clear()
        self.schedchie.now += timedelta(seconds=241)
        publication_watch.look(self.schedchie.now)
        self.assertEqual(("moving" in self.entry(), self.same_date()), (False, True))

    def test_a_cut_never_hides_a_post_that_leaves(self):
        for cut in ("before", "after"):
            for when in ("now", "reserve"):
                with self.subTest(cut=cut, when=when):
                    self.setUp()
                    self.schedchie.cut = (1, cut)
                    with self.assertRaises(Cut):
                        self.move(when)
                    self.schedchie.cut = None
                    self.schedchie.now += timedelta(seconds=241)
                    self.assertLessEqual(publication_watch.due(self.entry()), self.schedchie.now)
                    publication_watch.look(self.schedchie.now)
                    self.assertEqual((self.same_date(), "moving" in self.entry(), bool(self.entry().get("held"))),
                                     (True, False, cut == "after" and when == "reserve"))

    def test_what_was_being_learnt_does_not_undo_a_move(self):
        learnt = publication_send.follow(self.entry())
        self.move("reserve")
        publication_send.keep(self.folder, {**learnt, "asked_at": utc(self.schedchie.now)})
        self.assertEqual((self.entry()["held"], self.same_date()), (True, True))


class Reserve(SteerCase):
    def test_no_hour_counts_and_nothing_is_asked(self):
        self.move("reserve")
        self.assertIsNone(last_post(self.registry(), self.entry()["account"]))
        self.schedchie.calls.clear()
        publication_watch.look(self.schedchie.now)
        self.assertEqual(self.schedchie.calls, [])

    def test_its_date_is_pushed_back_before_it_comes(self):
        self.move("reserve")
        self.schedchie.publish(self.entry("instagram")["number"], url="https://www.instagram.com/reel/abc/")
        self.schedchie.now = moment(self.entry()["at"]) - timedelta(days=29)
        publication_watch.look(self.schedchie.now)
        self.assertGreater(moment(self.real()["scheduledTime"]), self.schedchie.now + timedelta(days=364))
        self.assertTrue(self.entry()["held"] and self.same_date())

    def test_moved_in_schedchie_it_leaves_the_reserve(self):
        self.move("reserve")
        self.real()["scheduledTime"] = utc(self.schedchie.now + timedelta(hours=1))
        self.assertNotIn("held", publication_send.follow(self.entry()))

    def test_the_page_and_the_links_say_it(self):
        self.move("reserve")
        self.assertTrue(app_campaigns._post(self.entry())["held"])
        shown = next(post for post in publication_send.collect_links("essai")["posts"] if post["platform"] == "youtube")
        self.assertEqual((shown["held"], shown["at"]), (True, None))


class Rhythm(SteerCase):
    def test_by_default_youtube_is_by_hand_and_instagram_every_hour(self):
        self.assertEqual([read_rhythm(self.folder, name, "x") for name in ("youtube", "instagram", "tiktok")], [0, 60, 120])

    def test_by_hand_puts_everything_in_reserve(self):
        account = self.entry("instagram")["account"]
        moves = proposal(self.folder, account, 0)
        self.assertEqual(moves, [{"key": self.entry("instagram")["key"], "when": "reserve"}])
        self.assertEqual(steer(self.folder, moves, {account: 0}), [])
        self.assertEqual((read_rhythm(self.folder, "instagram", account), proposal(self.folder, account, 0)), (0, []))

    def test_hours_are_shown_before_anything_moves_then_kept_as_shown(self):
        account = self.entry("instagram")["account"]
        self.move("reserve", "instagram")
        self.schedchie.calls.clear()
        moves = proposal(self.folder, account, 60)
        self.assertEqual((moves[0]["when"], self.schedchie.calls), (utc(START + timedelta(minutes=8)), []))  # 2 min 20 of uploads, then 5 minutes.
        steer(self.folder, moves, {account: 60})
        self.assertEqual((self.entry("instagram")["at"], self.entry("instagram").get("held")), (moves[0]["when"], None))

    def test_reserve_comes_after_what_already_has_an_hour(self):
        self.move("reserve")
        entries = [{**self.entry(), "key": "a"}, {**self.entry("instagram"), "account": self.entry()["account"], "key": "b"}]
        self.assertEqual([entry["key"] for entry in waiting(entries, self.entry()["account"])], ["b", "a"])


class FromTheApplication(SteerCase):
    def ask(self, **request):
        with patch.object(app_service, "HOME", self.root):
            return app_service.answer(json.dumps(request))["resultat"]

    def test_the_page_asks_then_follows_the_batch(self):
        name, entry = self.campaign.name, self.entry("instagram")
        moves = self.ask(demande="rhythm", campaign=name, account=entry["account"], minutes=0)
        number = self.ask(demande="steer", campaign=name, moves=[*moves, {"key": "unknown", "when": "now"}], rhythm={entry["account"]: 0})
        app_service._mover.submit(lambda: None).result(timeout=30)
        batch = self.ask(demande="steered", number=number)
        self.assertEqual(batch, {"done": [entry["key"]], "refused": [{"key": "unknown", "why": "gone"}], "over": True})
        self.assertTrue(self.entry("instagram")["held"])

    def test_a_request_that_makes_no_sense_ends_too(self):
        number = self.ask(demande="steer", campaign=self.campaign.name, moves=[{"key": self.entry()["key"], "when": "tomorrow"}])
        app_service._mover.submit(lambda: None).result(timeout=30)
        batch = self.ask(demande="steered", number=number)
        self.assertEqual((batch["over"], batch["refused"][0]["why"], self.schedchie.calls), (True, "error", []))


class PlanInReserve(SendCase):
    def test_a_plan_by_hand_goes_to_the_reserve_and_the_rest_keeps_its_pace(self):
        self.plan["pace"] = {"every_minutes": {"youtube": 0, "instagram": 60}, "us_day": True}
        self.youtube["at"] = self.instagram["at"] = None
        self.save()
        self.assertEqual(self.send()["done"], True)
        posts = {entry["platform"]: entry for entry in self.registry()}
        self.assertEqual((posts["youtube"].get("held"), posts["instagram"].get("held")), (True, None))
        self.assertGreater(moment(self.schedchie.posts[-1]["scheduledTime"]), START + timedelta(days=364))
        self.assertEqual((read_rhythm(self.folder, "youtube", posts["youtube"]["account"]), self.send()["sent"]), (0, 2))
