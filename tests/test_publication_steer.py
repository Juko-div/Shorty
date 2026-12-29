"""Publishing now, changing the hour and the reserve, with a false Schedchie. Nothing leaves this PC."""
import json
from datetime import timedelta
from threading import Timer
from unittest.mock import patch

from tests.test_publication_send import START, Cut, SendCase
from tools import app_campaigns, app_service, publication_send, publication_steer, publication_watch
from tools.publication import last_post, moment
from tools.publication_pace import read_pause, read_rhythm, save_rhythm, utc
from tools.publication_steer import after_pause, pause, proposal, resume, steer, waiting
from tools.schedchie import SchedchieError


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
        self.assertTrue(app_campaigns._post(self.entry(), {})["held"])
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


OFF = {"exit": 4, "code": "network"}
LOST = {"reschedule-post": {"timeout": True, "done": True}, "get-post": OFF}  # Schedchie does it, and no answer comes back.


class Doubt(SteerCase):
    """Moves whose answer was lost."""

    def soonest(self):
        return min(moment(post["scheduledTime"]) for post in self.schedchie.posts) - self.schedchie.now

    def test_a_pause_catches_a_post_that_may_be_leaving(self):
        for retried in (False, True):
            with self.subTest(retried=retried):
                self.setUp()
                self.move("reserve"), self.move("reserve", "instagram")
                self.schedchie.fail = dict(LOST)
                self.move("now")
                self.assertTrue(app_campaigns._post(self.entry(), {})["unsure"])
                if retried:  # The pause meets the same trouble, and does not forget the doubt.
                    self.schedchie.fail = {"reschedule-post": OFF, "get-post": OFF}
                    self.assertTrue(pause(self.folder)[0]["stop"])
                self.schedchie.fail.clear()
                self.assertLess(self.soonest(), timedelta(minutes=4))
                if retried:
                    publication_watch.look(self.schedchie.now)
                else:
                    self.assertEqual(pause(self.folder), [])
                self.assertGreater(self.soonest(), timedelta(days=300))
                self.assertTrue(self.entry()["held"] and self.same_date() and "moving" not in self.entry())

    def test_the_reserve_asked_again_is_asked_for_real(self):
        self.move("reserve")
        self.schedchie.fail = dict(LOST)
        self.move("now")
        self.schedchie.fail.clear()
        self.assertEqual((self.move("reserve"), self.same_date(), self.entry()["held"]), ([], True, True))

    def test_a_resume_that_stops_half_way_puts_all_back(self):
        save_rhythm(self.folder, {self.entry()["account"]: 60})
        for fail in (LOST, {"reschedule-post": OFF, "get-post": OFF}):
            for before in (0, 1):
                with self.subTest(fail=fail["reschedule-post"], before=before):
                    pause(self.folder)
                    kept, moves = read_pause(self.folder), after_pause(self.folder)
                    real, count = self.schedchie.reschedule_post, []

                    def move(options, body):
                        count.append(1)
                        if len(count) == before:
                            self.schedchie.fail = dict(fail)
                        return real(options, body)

                    self.schedchie.fail = {} if before else dict(fail)
                    with patch.object(self.schedchie, "reschedule_post", move):
                        self.assertTrue(resume(self.folder, moves)[-1]["stop"])
                    self.assertEqual((len(moves), read_pause(self.folder)), (2, kept))
                    self.schedchie.fail.clear()
                    publication_watch.look(self.schedchie.now)
                    self.assertGreater(self.soonest(), timedelta(days=300))
                    self.assertEqual(len(after_pause(self.folder)), 2)
                    self.schedchie.now += timedelta(minutes=10)

    def test_what_schedchie_does_late_is_not_lost(self):
        self.move("reserve")
        self.schedchie.fail = {"reschedule-post": {"timeout": True}}
        self.assertTrue(self.move("now")[0]["stop"])
        self.schedchie.fail.clear()
        self.real()["scheduledTime"] = utc(self.schedchie.now + timedelta(minutes=3))  # Done after Shorty asked.
        self.schedchie.publish(self.entry()["number"], url="https://www.youtube.com/watch?v=abcdefghijk")
        self.schedchie.now += timedelta(seconds=241)
        publication_watch.look(self.schedchie.now)
        self.assertEqual((self.entry()["state"], self.entry()["url"]), ("published", "https://www.youtube.com/watch?v=abcdefghijk"))

    def test_the_former_date_is_believed_after_four_minutes(self):
        before = self.entry()["at"]
        self.schedchie.fail = {"reschedule-post": {"timeout": True}}
        self.move("reserve")
        self.schedchie.fail.clear()
        self.assertIn("moving", publication_send.follow(self.entry()))
        self.schedchie.now += timedelta(minutes=4)
        publication_watch.look(self.schedchie.now)
        self.assertEqual((self.entry()["at"], "moving" in self.entry(), self.same_date()), (before, False, True))

    def test_what_is_read_during_a_move_does_not_undo_it(self):
        self.move("reserve")
        learnt, real = [], self.schedchie.reschedule_post

        def move(options, body):
            learnt.append(publication_send.follow(self.entry()))
            return real(options, body)

        with patch.object(self.schedchie, "reschedule_post", move):
            self.move("now")
        publication_send.keep(self.folder, learnt[0])
        self.assertEqual((self.same_date(), self.entry().get("held")), (True, None))

    def test_the_follow_up_does_not_pause_again_after_a_resume(self):
        self.schedchie.fail = {"reschedule-post": OFF, "get-post": OFF}
        pause(self.folder)
        self.schedchie.fail.clear()
        resume(self.folder, [])
        self.assertEqual((pause(self.folder, again=True), read_pause(self.folder)), ([], None))


class EachButton(SteerCase):
    """Publish, another hour and the reserve, for a post in reserve, with an hour, or that failed."""

    def test_accepted_refused_without_answer_or_already_out(self):
        for before in ("held", "hour", "failed"):
            for when in ("now", "hour", "reserve"):
                for case in ("accepted", "refused", "no answer", "out"):
                    if (before, when) == ("held", "reserve"):
                        continue
                    with self.subTest(before=before, when=when, case=case):
                        self.setUp()
                        if before == "held":
                            self.move("reserve")
                        if before == "failed":
                            self.real().update(processingStatus="failed", failureCount=1)
                            publication_send.keep(self.folder, publication_send.follow(self.entry()))
                        old = self.entry()
                        if case == "out":
                            self.schedchie.publish(old["number"], url="https://www.youtube.com/watch?v=abcdefghijk")
                        self.schedchie.fail = {"refused": {"reschedule-post": {"message": "no"}}, "no answer": {"reschedule-post": OFF, "get-post": OFF}}.get(case, {})
                        refused = self.move(utc(self.schedchie.now + timedelta(hours=9)) if when == "hour" else when)
                        new = self.entry()
                        self.assertEqual([item["why"] for item in refused], {"accepted": [], "refused": ["tool_error"], "no answer": ["network"], "out": ["left"]}[case])
                        if case == "accepted":
                            self.assertEqual((new["state"], bool(new.get("held")), self.same_date()), ("scheduled", when == "reserve", True))
                        elif case == "out":
                            self.assertEqual(new["state"], "published")
                        else:
                            self.assertEqual([new.get(name) for name in ("state", "at", "held")], [old.get(name) for name in ("state", "at", "held")])
                        self.assertEqual(("moving" in new, len(self.schedchie.posts)), (case == "no answer", 2))

    def test_a_rhythm_that_schedchie_does_not_confirm_is_not_kept(self):
        account = self.entry("instagram")["account"]
        for fail, kept in ({"message": "no"}, 60), (OFF, 60), (None, 0):
            self.schedchie.fail = {"reschedule-post": fail, "get-post": OFF} if fail else {}
            steer(self.folder, proposal(self.folder, account, 0), {account: 0})
            self.assertEqual((read_rhythm(self.folder, "instagram", account), bool(self.entry("instagram").get("held"))), (kept, not kept))

    def test_a_failed_post_whose_clip_was_sent_again_stays_there(self):
        self.real().update(processingStatus="failed", failureCount=1)
        publication_send.keep(self.folder, publication_send.follow(self.entry()))
        key = self.entry()["key"]
        self.assertTrue(self.send()["done"])
        self.schedchie.calls.clear()
        self.assertEqual([item["why"] for item in steer(self.folder, [{"key": key, "when": "now"}])], ["double"])
        self.assertEqual(self.schedchie.calls, [])

    def test_the_reserve_does_not_move_the_next_posts(self):
        first = self.entry("instagram")
        self.schedchie.schedule_post([], {"scheduledTime": utc(moment(first["at"]) + timedelta(hours=1)), "media": [{"gcsObjectName": "uploads/next"}], "accountIds": ["178"]})
        after = self.schedchie.posts[-1]
        publication_send.keep(self.folder, {**first, "key": "next", "number": after["_id"], "at": after["scheduledTime"]})
        hour = after["scheduledTime"]
        self.assertEqual(self.move("reserve", "instagram"), [])
        kept = next(entry for entry in self.registry() if entry["key"] == "next")
        self.assertEqual((after["scheduledTime"], kept["at"], kept.get("held")), (hour, hour, None))
        self.assertEqual(last_post(self.registry(), "178"), moment(hour))

    def test_a_program_that_reads_the_registry_does_not_stop_a_move(self):
        reader = (self.folder / "registry.json").open(encoding="utf-8")
        timer = Timer(0.3, reader.close)
        timer.start()
        self.assertEqual(self.move("reserve"), [])
        timer.join()
        self.assertTrue(self.entry()["held"])


class Pause(SteerCase):
    def held(self):
        return {entry["platform"]: bool(entry.get("held")) for entry in self.registry()}

    def test_everything_goes_to_the_reserve_and_nothing_comes_out(self):
        self.assertEqual(pause(self.folder), [])
        self.assertEqual((self.held(), len(read_pause(self.folder)["moved"])), ({"youtube": True, "instagram": True}, 2))
        self.schedchie.calls.clear()
        later = utc(self.schedchie.now + timedelta(hours=3))
        self.assertEqual([self.move(when)[0]["why"] for when in ("now", later)], ["paused", "paused"])
        self.assertEqual((self.move("reserve"), pause(self.folder), self.schedchie.calls), ([], [], []))
        self.assertEqual(len(read_pause(self.folder)["moved"]), 2)

    def test_after_it_automatic_accounts_get_hours_and_the_others_stay(self):
        pause(self.folder)
        self.schedchie.now += timedelta(days=2)
        moves = after_pause(self.folder)
        self.assertEqual([move["key"] for move in moves], [self.entry("instagram")["key"]])
        self.assertEqual((resume(self.folder, moves), read_pause(self.folder)), ([], None))
        self.assertEqual((self.held(), self.entry("instagram")["at"], self.same_date("instagram")), ({"youtube": True, "instagram": False}, moves[0]["when"], True))
        self.assertEqual(len(self.schedchie.posts), 2)

    def test_hours_after_it_keep_the_order_the_interval_and_the_american_night(self):
        entry = self.entry("instagram")
        for number in range(1, 4):
            self.schedchie.schedule_post([], {"scheduledTime": utc(self.schedchie.now + timedelta(hours=number)), "media": [{"gcsObjectName": f"uploads/x{number}"}], "accountIds": ["178"]})
            publication_send.keep(self.folder, {**entry, "key": f"more{number}", "number": self.schedchie.posts[-1]["_id"], "at": self.schedchie.posts[-1]["scheduledTime"]})
        before = [item["key"] for item in waiting(self.registry(), entry["account"])]
        pause(self.folder)
        self.schedchie.now = moment("2026-12-30T03:10:00.000Z")  # 22:10 in New York.
        moves = after_pause(self.folder)
        self.assertEqual([move["key"] for move in moves], before)
        self.assertEqual([move["when"][5:16] for move in moves], ["12-30T03:15", "12-30T04:15", "12-30T11:00", "12-30T12:00"])

    def test_what_was_in_reserve_before_stays_there(self):
        self.move("reserve", "instagram")
        pause(self.folder)
        self.assertEqual((after_pause(self.folder), resume(self.folder, []), read_pause(self.folder)), ([], [], None))
        self.assertTrue(self.entry("instagram")["held"])

    def test_what_could_not_be_moved_is_tried_again_alone(self):
        self.schedchie.fail = {"reschedule-post": {"exit": 4, "code": "network"}, "get-post": {"exit": 4, "code": "network"}}
        self.assertTrue(pause(self.folder)[0]["stop"])
        self.assertEqual((len(read_pause(self.folder)["moved"]), self.held()), (2, {"youtube": False, "instagram": False}))
        self.assertEqual(publication_watch.look(self.schedchie.now)["error"], "network")
        self.schedchie.fail.clear()
        self.assertIsNone(publication_watch.look(self.schedchie.now)["error"])
        self.assertEqual(self.held(), {"youtube": True, "instagram": True})

    def test_a_refusal_is_asked_again_every_two_minutes(self):
        self.schedchie.fail["reschedule-post"] = {"message": "not today"}
        self.assertEqual(len(pause(self.folder)), 2)
        self.assertLessEqual(publication_watch.look(self.schedchie.now)["next"], 120)

    def test_without_an_answer_the_pause_goes_on(self):
        pause(self.folder)
        kept, moves = read_pause(self.folder), after_pause(self.folder)
        self.schedchie.fail = {"reschedule-post": {"exit": 4, "code": "network"}, "get-post": {"exit": 4, "code": "network"}}
        self.assertTrue(resume(self.folder, moves)[0]["stop"])
        self.assertEqual(read_pause(self.folder), kept)

    def test_hours_shown_too_long_ago_keep_the_pause(self):
        pause(self.folder)
        moves = after_pause(self.folder)
        self.schedchie.now += timedelta(minutes=10)
        self.assertEqual(([item["why"] for item in resume(self.folder, moves)], read_pause(self.folder) is None, self.held()["instagram"]), (["too_soon"], False, True))

    def test_a_cut_during_either_never_loses_a_post_nor_lets_one_leave(self):
        pause(self.folder)
        moves = after_pause(self.folder)
        self.schedchie.cut = len(self.schedchie.calls) + 1, "before"
        with self.assertRaises(Cut):
            resume(self.folder, moves)
        self.schedchie.cut = None
        self.assertEqual((read_pause(self.folder), len(self.registry())), (None, 2))
        self.assertGreater(min(moment(post["scheduledTime"]) for post in self.schedchie.posts), self.schedchie.now + timedelta(days=300))

    def test_an_unreadable_file_still_means_a_pause(self):
        (self.folder / "pause.json").write_text("{", encoding="utf-8")
        self.assertEqual((self.move("now")[0]["why"], read_pause(self.folder)), ("paused", {"since": None, "moved": []}))

    def test_the_rhythm_chosen_by_the_user_counts_after_it(self):
        pause(self.folder)
        save_rhythm(self.folder, {self.entry("instagram")["account"]: 0})
        self.assertEqual(after_pause(self.folder), [])


class PauseOfOneAccount(SteerCase):
    def setUp(self):
        super().setUp()
        self.account = self.entry("instagram")["account"]

    def held(self):
        return {entry["platform"]: bool(entry.get("held")) for entry in self.registry()}

    def test_only_this_account_stops_and_starts_again(self):
        self.assertEqual(pause(self.folder, self.account), [])
        self.assertEqual((self.held(), read_pause(self.folder), len(read_pause(self.folder, self.account)["moved"])), ({"youtube": False, "instagram": True}, None, 1))
        self.assertEqual([self.move("now", "instagram")[0]["why"], self.move("now")], ["paused", []])
        moves = after_pause(self.folder, self.account)
        self.assertEqual((len(moves), resume(self.folder, moves, self.account), read_pause(self.folder, self.account)), (1, [], None))
        self.assertEqual((self.held()["instagram"], self.same_date("instagram"), (self.folder / "pause.json").exists()), (False, True, False))

    def test_it_outlasts_the_pause_of_the_campaign(self):
        pause(self.folder, self.account)
        pause(self.folder)
        self.assertEqual(resume(self.folder, [], self.account)[0]["why"], "paused")
        self.assertEqual((after_pause(self.folder), resume(self.folder, [])), ([], []))
        self.assertEqual((read_pause(self.folder), bool(read_pause(self.folder, self.account)), self.held()["instagram"]), (None, True, True))

    def test_what_could_not_be_moved_is_tried_again_alone(self):
        self.schedchie.fail = dict(LOST)
        self.assertTrue(pause(self.folder, self.account)[0]["stop"])
        self.schedchie.fail.clear()
        publication_watch.look(self.schedchie.now)
        self.assertEqual(self.held(), {"youtube": False, "instagram": True})

    def test_the_campaign_goes_on_without_this_account(self):
        pause(self.folder)
        pause(self.folder, self.account)
        self.assertEqual((after_pause(self.folder), resume(self.folder, [])), ([], []))
        self.assertEqual((read_pause(self.folder), self.held()["instagram"]), (None, True))

    def test_a_plan_for_this_account_waits_and_the_page_says_it(self):
        self.assertEqual(app_campaigns.campaigns(self.root, [])[0]["paused_accounts"], {})
        pause(self.folder, self.account)
        shown = next(campaign for campaign in app_campaigns.campaigns(self.root, []) if campaign["id"] == self.campaign.name)
        self.assertEqual((shown["paused"], list(shown["paused_accounts"])), (None, [self.account]))
        (self.folder / "registry.json").unlink()
        problem, = [problem for problem in self.send()["problems"] if problem["code"] == "paused"]
        self.assertEqual(len(problem["posts"]), 1)


class BackInTheQueue(SteerCase):
    """A post that fails takes the hour that follows the last one of its account."""

    def setUp(self):
        super().setUp()
        entry = self.entry("instagram")
        self.at, self.account = moment(entry["at"]), entry["account"]
        save_rhythm(self.folder, {self.account: 120})
        self.last = moment("2026-12-29T17:00:00.000Z")
        self.schedchie.schedule_post([], {"scheduledTime": utc(self.last), "media": [{"gcsObjectName": "uploads/last"}], "accountIds": [self.account]})
        publication_send.keep(self.folder, {**entry, "key": "last", "clip": "output/another.mp4", "sha256": "0", "number": self.schedchie.posts[-1]["_id"], "at": utc(self.last)})
        self.key = entry["key"]

    def fails(self):
        self.real("instagram").update(processingStatus="failed", failureCount=1, publishResults=[{"success": False, "error": "locked"}])

    def wait(self, minutes):
        """Look each time it is asked. Return the news about this account."""
        end, told = self.schedchie.now + timedelta(minutes=minutes), []
        while self.schedchie.now < end:
            answer = publication_watch.look(self.schedchie.now)
            told += [item["kind"] for item in answer["news"] if item["platform"] == "instagram"]
            self.schedchie.now += timedelta(seconds=min(300, max(5, answer["next"] or 300)))
        return told

    def test_last_at_17_every_two_hours_gives_19(self):
        self.fails()
        self.schedchie.now = self.at + timedelta(seconds=60)
        self.assertEqual(self.wait(4), ["failed"])
        self.assertEqual(self.entry("instagram")["state"], "failed")
        self.assertEqual(self.wait(8), ["again"])
        entry = self.entry("instagram")
        self.assertEqual((entry["key"], entry["state"], entry["at"], self.same_date("instagram")), (self.key, "scheduled", "2026-12-29T19:00:00.000Z", True))
        self.assertEqual((entry["retried"]["why"], app_campaigns._post(entry, {})["again"], len(self.schedchie.posts)), ("locked", True, 3))

    def test_only_once_then_the_user_decides(self):
        self.fails()
        self.schedchie.now = self.at + timedelta(seconds=60)
        self.wait(12)
        self.fails()
        self.schedchie.now = moment(self.entry("instagram")["at"]) + timedelta(seconds=60)
        self.schedchie.calls.clear()
        self.assertEqual([kind for kind in self.wait(60) if kind != "late"], ["failed"])
        self.assertEqual((self.entry("instagram")["state"], self.schedchie.calls.count("reschedule-post")), ("failed", 0))

    def test_the_cases_left_to_the_user(self):
        for case in ("by hand", "paused", "account paused", "old", "seen", "refused", "sent again"):
            with self.subTest(case=case):
                self.setUp()
                self.fails()
                self.schedchie.now = self.at + timedelta(seconds=60)
                self.wait(3)
                if case == "by hand":
                    save_rhythm(self.folder, {self.account: 0})
                if case == "paused":
                    pause(self.folder)
                if case == "account paused":
                    pause(self.folder, self.account)
                if case == "old":
                    self.schedchie.now += timedelta(days=2)
                if case == "seen":  # Schedchie says that it failed, and the account shows it.
                    self.schedchie.live[self.entry("instagram")["number"]] = "https://www.instagram.com/reel/abc/"
                if case == "refused":
                    self.schedchie.fail["reschedule-post"] = {"message": "no"}
                if case == "sent again":
                    publication_send.keep(self.folder, {**self.entry("instagram"), "key": "other", "number": "other", "state": "scheduled", "at": utc(self.last)})
                self.schedchie.calls.clear()
                self.assertNotIn("again", self.wait(40))
                entry = self.entry("instagram")
                self.assertEqual((entry["key"], entry["state"], moment(entry["at"])), (self.key, "failed", self.at))
                self.assertLessEqual(self.schedchie.calls.count("reschedule-post"), 1)
                self.assertEqual(app_campaigns._post(entry, {})["seen"], case == "seen")
                self.assertEqual(bool(entry.get("retried")), case in ("seen", "refused", "sent again"))  # Settled, so not looked at again each time.

    def test_a_failure_found_days_later_waits_for_the_user(self):
        self.fails()
        self.schedchie.now = self.at + timedelta(days=3)  # The PC was off.
        self.assertNotIn("again", self.wait(40))
        entry = self.entry("instagram")
        self.assertEqual((entry["state"], moment(entry["at"])), ("failed", self.at))
        self.assertGreater(moment(entry["failed_at"]), self.at + timedelta(days=2))
        self.assertNotIn("reschedule-post", self.schedchie.calls)

    def test_without_an_answer_it_is_tried_again(self):
        self.fails()
        self.schedchie.now = self.at + timedelta(seconds=60)
        self.wait(3)
        self.schedchie.fail = {"reschedule-post": OFF, "get-post": OFF}
        self.wait(10)
        self.assertEqual(self.entry("instagram")["state"], "failed")
        self.schedchie.fail.clear()
        self.assertEqual(self.wait(15), ["again"])
        self.assertEqual(self.entry("instagram")["at"], "2026-12-29T19:00:00.000Z")

    def test_done_without_an_answer_it_keeps_its_second_chance_only(self):
        self.fails()
        self.schedchie.now = self.at + timedelta(seconds=60)
        self.wait(3)
        self.schedchie.fail = dict(LOST)
        self.schedchie.calls.clear()
        with self.assertRaises(SchedchieError):
            publication_steer.put_back(self.folder, self.key)
        self.assertTrue(self.entry("instagram")["moving"])
        self.schedchie.fail.clear()
        self.wait(12)
        self.assertEqual(self.schedchie.calls.count("reschedule-post"), 1)
        self.assertEqual((self.entry("instagram")["state"], self.same_date("instagram"), bool(self.entry("instagram").get("retried"))), ("scheduled", True, True))


class PlanDuringAPause(SendCase):
    def test_nothing_is_sent(self):
        self.folder.mkdir(parents=True, exist_ok=True)
        pause(self.folder)
        report = self.send()
        self.assertEqual(([problem["code"] for problem in report["problems"]], self.schedchie.posts, self.schedchie.uploads), (["paused"], [], []))
        resume(self.folder, [])
        self.assertTrue(self.send()["done"])

    def test_a_pause_during_the_upload_stops_the_sending(self):
        upload = self.schedchie.upload

        def paused(options, body):
            pause(self.folder)
            return upload(options, body)

        with patch.object(self.schedchie, "upload", paused):
            report = self.send()
        self.assertEqual(([error["code"] for error in report["errors"]], self.schedchie.posts, self.registry() if (self.folder / "registry.json").exists() else []), (["paused"], [], []))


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

    def test_the_page_pauses_and_resumes(self):
        name = self.campaign.name
        for request in ({"demande": "pause"}, {"demande": "resume", "moves": None}):
            if "moves" in request:
                request["moves"] = self.ask(demande="after_pause", campaign=name)
            number = self.ask(campaign=name, **request)
            app_service._mover.submit(lambda: None).result(timeout=30)
            batch = self.ask(demande="steered", number=number)
            self.assertEqual((batch["refused"], batch["over"], read_pause(self.folder) is not None), ([], True, request["demande"] == "pause"))
        self.assertIsNone(self.entry("instagram").get("held"))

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
