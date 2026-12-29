"""The page « Campaigns » of the application: each post on the right clip, its stage, and the links pasted by hand."""
import json
import os
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from tools import app_campaigns, publication_send
from tools.publication import BY_HAND, REGISTRY_SCHEMA, _by_hand, read_registry
from tools.publication_pace import save_pause, save_rhythm
from tools.schedchie import video_link

REEL, SHORT = "https://www.instagram.com/reel/Dfg93uohOtx/", "https://www.youtube.com/watch?v=3hRCwod_Axw"


class CampaignsTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.home = Path(folder.name)
        self.folder = self.home / "campaigns" / "one" / "publications"
        self.folder.mkdir(parents=True)
        (self.home / "campaigns" / "one" / "profile.json").write_text('{"name": "One"}', encoding="utf-8")
        (self.home / "campaigns" / "two.json").write_text('{"name": "Two"}', encoding="utf-8")
        self.clips = [self.clip(name, campaign) for name, campaign in (("a", "One"), ("b", "One"), ("c", "Two"), ("trial", None))]

    def clip(self, name, campaign):
        file = self.home / "output" / (campaign or "trials") / f"{name}.mp4"
        file.parent.mkdir(parents=True, exist_ok=True)
        file.write_bytes(name.encode())
        return {"id": name, "campaign": campaign or "Essais", "trial": campaign is None,
                "versions": [{"file": file.relative_to(self.home).as_posix(), "title": f"Title {name}", "picture": None}]}

    def post(self, clip, state="published", **more):
        file = self.home / clip
        return {"key": f"{clip} {state} {len(more)}", "clip": clip, "sha256": publication_send.get_cached_file_digest(file) if file.is_file() else "0", "platform": "instagram",
                "account": "17", "account_name": "me", "visibility": "public", "state": state, "at": "2026-12-28T17:00:00.000Z", **more}

    def register(self, *posts):
        (self.folder / "registry.json").write_text(json.dumps({"schema": REGISTRY_SCHEMA, "posts": posts}), encoding="utf-8")

    def shown(self):
        return {campaign["name"]: campaign for campaign in app_campaigns.campaigns(self.home, self.clips)}

    def stages(self):
        return {clip["id"]: clip["stages"] for clip in self.shown()["One"]["clips"]}

    def test_every_clip_is_in_its_campaign_and_trials_stay_out(self):
        shown = self.shown()
        self.assertEqual({name: (campaign["id"], [clip["id"] for clip in campaign["clips"]]) for name, campaign in shown.items()},
                         {"One": ("one", ["a", "b"]), "Two": ("two", ["c"])})
        self.assertEqual(self.stages(), {"a": ["todo"], "b": ["todo"]})

    def test_a_post_made_from_the_delivery_folder_is_on_the_clip_of_the_gallery(self):
        (self.home / "output" / "delivery").mkdir()
        os.link(self.home / "output/One/b.mp4", self.home / "output/delivery/01_Another_name.mp4")
        self.register(self.post("output/delivery/01_Another_name.mp4", url=REEL))
        first, second = self.shown()["One"]["clips"]  # The clip that has a post comes first.
        self.assertEqual((first["id"], first["posts"][0]["url"], first["posts"][0]["account"], second["id"]), ("b", REEL, "me", "a"))

    def test_each_state_has_its_filter(self):
        for state, stages in {"sending": ["scheduled"], "scheduled": ["scheduled"], "published": ["posted"], "failed": ["failed", "todo"],
                              "missing": ["failed", "todo"], "cancelled": ["todo"]}.items():
            with self.subTest(state=state):
                self.register(self.post("output/One/a.mp4", state))
                self.assertEqual(self.stages()["a"], stages)
        self.register(self.post("output/One/a.mp4"), self.post("output/One/a.mp4", "scheduled", platform="youtube"))
        self.assertEqual(self.stages()["a"], ["posted", "scheduled"])
        self.register(self.post("output/One/a.mp4", visibility="private"))
        self.assertEqual(self.stages()["a"], ["todo"])

    def test_a_post_in_reserve_is_not_scheduled_and_not_to_post_again(self):
        self.register(self.post("output/One/a.mp4", "scheduled", held=True))
        clip = next(clip for clip in self.shown()["One"]["clips"] if clip["id"] == "a")
        self.assertEqual((clip["stages"], clip["posts"][0]["held"]), (["reserve"], True))

    def test_each_account_has_its_rhythm(self):
        self.register(self.post("output/One/a.mp4"), {**self.post("output/One/b.mp4"), "platform": "youtube", "account": "UC"})
        self.assertEqual(self.shown()["One"]["rhythms"], {"17": 60, "UC": 0})
        save_rhythm(self.folder, {"17": 180})
        self.assertEqual((self.shown()["One"]["rhythms"]["17"], self.shown()["Two"]["rhythms"]), (180, {}))
        self.assertEqual(self.shown()["One"]["clips"][0]["posts"][0]["account_id"], "17")

    def test_a_paused_campaign_says_since_when(self):
        self.register(self.post("output/One/a.mp4"))
        save_pause(self.folder, {"since": "2026-12-29T12:00:00.000Z", "moved": []})
        self.assertEqual((self.shown()["One"]["paused"], self.shown()["Two"]["paused"]), ({"since": "2026-12-29T12:00:00.000Z"}, None))

    def test_a_removed_video_keeps_its_post(self):
        self.register(self.post("output/One/gone_clip.mp4", url=REEL))
        gone = self.shown()["One"]["clips"][0]
        self.assertEqual((gone["gone"], gone["title"], gone["posts"][0]["url"]), (True, "gone clip", REEL))

    def test_a_trial_that_a_plan_wants_to_post_is_in_the_campaign(self):
        (self.folder / "today").mkdir()
        (self.folder / "today" / "plan.json").write_text(json.dumps({"posts": [{"clip": "output/trials/trial.mp4"}, {"clip": "output/none.mp4"}, 3]}), encoding="utf-8")
        self.assertEqual([clip["id"] for clip in self.shown()["One"]["clips"]], ["a", "b", "trial"])

    def test_a_broken_registry_is_told_and_hides_nothing_else(self):
        (self.folder / "registry.json").write_text("{", encoding="utf-8")
        shown = self.shown()
        self.assertEqual((shown["One"]["unreadable"], len(shown["One"]["clips"]), shown["Two"]["unreadable"]), (True, 2, False))

    def add(self, clip, url):
        return publication_send.add_link(self.folder, clip, self.home / clip, url)

    def test_a_pasted_link_makes_the_clip_posted_and_can_be_taken_back(self):
        key = self.add("output/One/a.mp4", REEL + "?igsh=who-shared-it")
        entry, = read_registry(self.folder)
        self.assertEqual((entry["url"], entry["by_hand"], entry["account"], self.stages()["a"]), (REEL, True, BY_HAND, ["posted"]))
        self.assertIsNone(self.shown()["One"]["clips"][0]["posts"][0]["account"])
        publication_send.remove_link(self.folder, key)
        self.assertEqual(read_registry(self.folder), [])

    def test_a_bad_or_known_link_changes_nothing(self):
        self.register(self.post("output/One/b.mp4", url=REEL))
        for url, why in {"https://www.instagram.com/me/": "not_a_video", "": "not_a_video", REEL: "known_link"}.items():
            with self.subTest(url=url), self.assertRaisesRegex(ValueError, why):
                self.add("output/One/a.mp4", url)
        self.assertEqual(len(read_registry(self.folder)), 1)

    def test_a_link_completes_the_post_of_shorty_that_had_none(self):
        self.register(self.post("output/One/a.mp4", number="6b", no_link=True))
        key = self.add("output/One/a.mp4", REEL)
        entry, = read_registry(self.folder)
        self.assertEqual((entry["url"], entry["number"], "by_hand" in entry), (REEL, "6b", False))
        publication_send.remove_link(self.folder, key)
        self.assertEqual(read_registry(self.folder), [self.post("output/One/a.mp4", number="6b", no_link=True)])

    def test_a_post_of_shorty_is_never_removed(self):
        self.register(self.post("output/One/a.mp4", url=REEL))
        publication_send.remove_link(self.folder, "output/One/a.mp4 published 1")
        self.assertEqual(read_registry(self.folder)[0]["url"], REEL)

    def test_a_clip_posted_by_hand_is_told_before_sending_it_again(self):
        self.add("output/One/a.mp4", REEL)
        sent = read_registry(self.folder)
        again = {"clip": str(self.home / "output/One/a.mp4"), "platform": "instagram"}
        self.assertTrue(_by_hand(again, sent))
        self.assertFalse(_by_hand({**again, "platform": "youtube"}, sent))
        self.assertFalse(_by_hand({**again, "clip": str(self.home / "output/One/b.mp4")}, sent))

    def test_only_the_address_of_a_video_is_a_link(self):
        for url, wanted in {
            "instagram.com/me/reel/Dfg93uohOtx": ("instagram", REEL, "@me"), "https://www.instagram.com/p/Dfg93uohOtx/?img_index=1": ("instagram", "https://www.instagram.com/p/Dfg93uohOtx/", None),
            "https://youtu.be/3hRCwod_Axw?si=x": ("youtube", SHORT, None), "https://www.youtube.com/shorts/3hRCwod_Axw": ("youtube", SHORT, None),
            "https://m.youtube.com/watch?v=3hRCwod_Axw&t=3": ("youtube", SHORT, None), "https://www.tiktok.com/@me/video/73?x=1": ("tiktok", "https://www.tiktok.com/@me/video/73", "@me"),
            "https://vm.tiktok.com/ZMabc/": ("tiktok", "https://vm.tiktok.com/ZMabc/", None), "https://youtube.com/@me": None, "https://www.instagram.com/me/": None, "https://www.tiktok.com/@me": None,
            "https://evil.com/reel/Dfg93uohOtx": None, "https://instagram.com.evil.com/reel/Dfg93uohOtx": None, "javascript:alert(1)": None, "file:///reel/a": None, "https://[": None, "": None}.items():
            with self.subTest(url=url):
                self.assertEqual(video_link(url), wanted)

    def test_a_pasted_link_is_dated(self):
        self.add("output/One/a.mp4", SHORT)
        at = datetime.fromisoformat(read_registry(self.folder)[0]["at"])
        self.assertLess(abs((datetime.now(timezone.utc) - at).total_seconds()), 60)


if __name__ == "__main__":
    unittest.main()
