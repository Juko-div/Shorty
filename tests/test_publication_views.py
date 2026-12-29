"""The views of the posts that are online: few requests, former figures kept, and never at the cost of a link."""
import json
from datetime import timedelta
from unittest.mock import patch

from tests.test_publication_send import SendCase
from tools import app_campaigns, app_service, publication_send, publication_steer, publication_views, publication_watch, schedchie
from tools.publication import moment

SHORT, REEL = "https://www.youtube.com/watch?v=3hRCwod_Axw", "https://www.instagram.com/reel/abc/"
ASK = "get-account-analytics"


class ViewsTests(SendCase):
    """Two posts online with their links, on YouTube and on Instagram, for a false Schedchie."""

    def setUp(self):
        super().setUp()
        for module in (publication_watch, app_service):
            home = patch.object(module, "HOME", self.root)
            home.start()
            self.addCleanup(home.stop)
        self.send()
        self.numbers = {entry["platform"]: entry["number"] for entry in self.registry()}
        self.schedchie.publish(self.numbers["youtube"], videoId="3hRCwod_Axw")
        self.schedchie.publish(self.numbers["instagram"])
        self.schedchie.live = {self.numbers["youtube"]: SHORT, self.numbers["instagram"]: REEL}
        self.schedchie.views = {self.numbers["youtube"]: 953, self.numbers["instagram"]: 0}
        self.schedchie.now = max(moment(entry["at"]) for entry in self.registry()) + timedelta(minutes=2)
        publication_watch.look(self.schedchie.now)
        self.schedchie.now += timedelta(minutes=6)
        self.schedchie.calls.clear()

    def read(self):
        now = self.schedchie.now
        return publication_views.read(self.root, self.registry(), lambda account: publication_watch.expects_link(account, now))

    def shown(self):
        known = publication_views.load(self.root)
        return {entry["platform"]: publication_views.of_post(known, entry) for entry in self.registry()}

    def test_one_request_per_account_every_ten_minutes(self):
        self.assertEqual((self.shown(), self.read()), ({"youtube": None, "instagram": None}, 600))
        self.assertEqual((self.shown(), self.schedchie.calls), ({"youtube": 953, "instagram": 0}, [ASK, ASK]))
        for minutes in (0, 3, 6):
            self.schedchie.now += timedelta(minutes=minutes)
            self.assertLessEqual(self.read(), 600)
        self.assertEqual(self.schedchie.calls, [ASK, ASK])
        self.schedchie.now += timedelta(minutes=1)
        self.schedchie.views[self.numbers["instagram"]] = 135
        self.read()
        self.assertEqual((self.shown()["instagram"], self.schedchie.calls), (135, [ASK] * 4))

    def test_an_hour_on_the_page_costs_twelve_requests(self):
        end = self.schedchie.now + timedelta(hours=1)
        while self.schedchie.now < end:
            self.schedchie.now += timedelta(seconds=self.read())
        self.assertEqual(self.schedchie.calls, [ASK] * 12)

    def test_without_an_answer_the_former_figures_stay_and_nothing_insists(self):
        self.read()
        before = publication_views.load(self.root)["178"]["read_at"]
        self.schedchie.now += timedelta(minutes=11)
        self.schedchie.fail[ASK] = {"exit": 4, "code": "network", "message": "fetch failed"}
        self.read(), self.read()
        known = publication_views.load(self.root)["178"]
        self.assertEqual((self.shown()["youtube"], known["read_at"], known["error"], self.schedchie.calls), (953, before, "fetch failed", [ASK] * 4))
        self.schedchie.fail.clear()
        self.schedchie.now += timedelta(minutes=11)
        self.read()
        self.assertIsNone(publication_views.load(self.root)["178"]["error"])

    def entry(self, **changes):
        entry = {**next(entry for entry in self.registry() if entry["platform"] == "instagram"), "key": "next", **changes}
        return {name: value for name, value in entry.items() if value is not None}

    def test_an_account_whose_post_is_leaving_is_left_alone(self):
        for minutes, state, url, asked in ((4, "scheduled", None, 0), (-3, "published", None, 0), (-3, "published", REEL, 1), (30, "scheduled", None, 1), (-90, "published", None, 1)):
            with self.subTest(minutes=minutes, state=state, url=url):
                (self.root / "campaigns" / ".views" / "views.json").unlink(missing_ok=True)
                self.schedchie.calls.clear()
                at = publication_send.utc(self.schedchie.now + timedelta(minutes=minutes))
                publication_send.keep(self.folder, self.entry(at=at, state=state, url=url, asked_at=None, read_at=None))
                self.read()
                self.assertEqual(self.schedchie.calls.count(ASK), 1 + asked)

    def test_views_read_just_before_publishing_do_not_make_the_link_late(self):
        """« Publish » is pressed right after the views were read: Schedchie repeats its former answer for five minutes, and its other list was used a moment ago."""
        self.schedchie.list_live_posts = lambda options, body: {"posts": []}
        self.read()
        self.schedchie.schedule_post([], {"scheduledTime": publication_send.utc(self.schedchie.now + timedelta(days=300)), "media": [{"gcsObjectName": "uploads/new"}], "accountIds": ["178"]})
        number = self.schedchie.posts[-1]["_id"]
        publication_send.keep(self.folder, self.entry(number=number, state="scheduled", at=self.schedchie.posts[-1]["scheduledTime"], url=None, held=True, asked_at=None, read_at=None, told=None, online_at=None))
        self.assertEqual(publication_steer.steer(self.folder, [{"key": "next", "when": "now"}]), [])
        online = self.schedchie.now + timedelta(minutes=3)
        self.schedchie.now = online + timedelta(seconds=30)
        self.schedchie.publish(number)
        self.schedchie.live[number] = "https://www.instagram.com/reel/new/"
        while not next(entry for entry in self.registry() if entry["key"] == "next").get("url"):
            self.schedchie.now += timedelta(seconds=max(5, publication_watch.look(self.schedchie.now)["next"] or 5))
            self.assertLess(self.schedchie.now, online + timedelta(minutes=5))

    def test_a_link_pasted_by_hand_gets_its_views_too(self):
        self.read()
        self.assertEqual(publication_views.of_post(publication_views.load(self.root), {"url": REEL, "by_hand": True}), 0)
        self.assertIsNone(publication_views.of_post(publication_views.load(self.root), {"url": "https://www.instagram.com/reel/other/"}))

    def test_the_page_receives_them_and_no_campaign_appears(self):
        name = self.campaign.name
        with patch.object(app_service, "outputs", lambda: []):
            number = app_service.answer(json.dumps({"demande": "views", "campaign": name}))["resultat"]
            app_service._reader.submit(lambda: None).result(timeout=30)
            self.assertEqual(app_service.answer(json.dumps({"demande": "steered", "number": number}))["resultat"], {"next": 600, "over": True})
            shown = app_service.answer('{"demande": "campaigns"}')["resultat"]
        found = next(campaign for campaign in shown if campaign["id"] == name)
        self.assertEqual(sorted(post["views"] for clip in found["clips"] for post in clip["posts"]), [0, 953])
        self.assertEqual(set(found["read"]), {"UC1", "178"})
        self.assertEqual(set(app_campaigns.folders(self.root)), {name})

    def test_a_post_that_schedchie_no_longer_lists_keeps_its_views(self):
        self.read()
        del self.schedchie.live[self.numbers["youtube"]]
        self.schedchie.now += timedelta(minutes=11)
        self.read()
        self.assertEqual(self.shown()["youtube"], 953)

    def test_one_reading_serves_the_older_campaigns_too(self):
        days, real = [], schedchie.account_posts
        old = [{**entry, "key": "old", "at": publication_send.utc(self.schedchie.now - timedelta(days=60))} for entry in self.registry()]
        with patch.object(schedchie, "account_posts", lambda account, number: days.append(number) or real(account, number)):
            publication_views.read(self.root, self.registry(), everywhere=old)
        self.assertEqual(days, [62, 62])

    def test_a_broken_file_is_read_again(self):
        self.read()
        (self.root / "campaigns" / ".views" / "views.json").write_text("{", encoding="utf-8")
        self.assertEqual(self.shown()["youtube"], None)
        self.read()
        self.assertEqual(self.shown()["youtube"], 953)
