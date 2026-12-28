"""A publication plan is refused for the right reason, and nothing here calls Schedchie."""
import contextlib
import hashlib
import io
import json
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch

from tools import cli
from tools.publication import check_plan

NOW = datetime(2026, 12, 28, 12, tzinfo=timezone.utc)
PROFILE = {
    "name": "Essai", "hashtags": ["#Partner"],
    "mentions_platforms": {"youtube": ["@brand"], "instagram": ["@brand.fr"]},
    "rules": {"platforms": ["YouTube Shorts", "Instagram Reels"], "required_hashtags": ["#Partner"]},
}


def rule(name, *checks):
    return {"id": name, "rule": name, "scope": "common", "from": "brief", "quote": "…", "check": list(checks)}


def post(name, clip, platform, account, title, text, rules, **changes):
    return {"id": name, "clip": str(clip), "platform": platform, "account": account, "title": title, "text": text, "first_comment": None,
            "visibility": "public", "paid_partnership": "manual", "at": "2026-12-28T17:00:00Z", "before": {},
            "rules": [{"rule": item, "state": "ok", "evidence": "…"} for item in rules], **changes}


class PlanCase(unittest.TestCase):
    """A campaign with a correct plan of two posts, in a temporary folder."""

    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name).resolve()
        self.campaign = self.root / "campaigns" / "essai"
        (self.campaign / "publications").mkdir(parents=True)
        self.write(self.campaign / "profile.json", PROFILE)
        self.clip = self.root / "clips" / "01.mp4"
        self.clip.parent.mkdir()
        self.clip.write_bytes(b"first clip")
        patcher = patch("tools.campaign.CAMPAIGNS_DIR", self.root / "campaigns")
        patcher.start()
        self.addCleanup(patcher.stop)
        self.plan = {
            "schema": "shorty.publication/v1", "campaign": "essai", "questions": [],
            "platforms": {
                "youtube": {"allowed": True, "rules": [
                    rule("yt-mention", {"in": "title", "must": ["@brand"]}, {"in": "text", "must_not": ["@brand"], "max_length": 60}), rule("yt-tone")]},
                "instagram": {"allowed": True, "rules": [
                    rule("ig-mention", {"in": "first_line", "must": ["@brand.fr"]}),
                    rule("ig-hashtag", {"in": "first_hashtag", "must": ["#Partner"]}, {"in": "text", "max_hashtags": 3})]},
            },
            "posts": [post("01-youtube", self.clip, "youtube", "UC1", "He did it @brand", "Watch this\n\n#Partner #GTA6", ["yt-mention", "yt-tone"]),
                      post("01-instagram", self.clip, "instagram", "178", None, "@brand.fr He did it\n\n#Partner #GTA6", ["ig-mention", "ig-hashtag"])],
        }
        self.youtube, self.instagram = self.plan["posts"]

    @staticmethod
    def write(path, data):
        path.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return path

    def check(self):
        return check_plan(self.write(self.root / "plan.json", self.plan), NOW)

    def refused(self, code, *posts, saying="", only=True):
        """The plan is refused with this code, for these posts, and for nothing else."""
        report = self.check()
        self.assertFalse(report["ready"])
        found = [item for item in report["problems"] if item["code"] == code and saying in item["message"]]
        self.assertTrue(found, report["problems"])
        self.assertEqual({name for item in found for name in item["posts"]}, set(posts))
        if only:
            self.assertEqual({item["code"] for item in report["problems"]}, {code})


class PublicationPlan(PlanCase):
    def test_a_correct_plan_is_ready(self):
        report = self.check()
        self.assertEqual((report["ready"], report["problems"], report["reminders"], report["posts"]), (True, [], [], 2))

    def test_missing_clip(self):
        self.youtube["clip"] = str(self.clip.with_name("absent.mp4"))
        self.refused("missing_clip", "01-youtube")

    def test_missing_account(self):
        self.youtube["account"] = None
        self.refused("missing_account", "01-youtube")

    def test_platform_refused_by_the_plan(self):
        self.plan["platforms"]["instagram"]["allowed"] = False
        self.refused("platform_refused", "01-instagram")

    def test_platform_without_rules_in_the_plan(self):
        del self.plan["platforms"]["instagram"]
        self.refused("platform_refused", "01-instagram")

    def test_platform_refused_by_the_profile_even_if_the_plan_allows_it(self):
        self.write(self.campaign / "profile.json", {**PROFILE, "rules": {"platforms": ["YouTube Shorts"]}})
        self.refused("platform_refused", "01-instagram", saying="profil")

    def test_mention_at_the_wrong_place_for_its_platform(self):
        self.youtube.update(title="He did it", text="@brand\n#Partner")
        self.refused("rule_broken", "01-youtube", saying="manque dans title")
        self.refused("rule_broken", "01-youtube", saying="ne doit pas être dans text")

    def test_mention_not_on_the_first_line(self):
        self.instagram["text"] = "He did it\n@brand.fr #Partner"
        self.refused("rule_broken", "01-instagram", saying="first_line")

    def test_hashtag_not_first(self):
        self.instagram["text"] = "@brand.fr He did it\n#GTA6 #Partner"
        self.refused("rule_broken", "01-instagram", saying="first_hashtag")

    def test_a_longer_name_is_not_the_mention(self):
        for text in ("@brand.france", "@brand.fr.official", "@brand.fr-shop", "@brand.fr_"):
            with self.subTest(text):
                self.instagram["text"] = f"{text} He did it\n#Partner"
                self.refused("rule_broken", "01-instagram", only=False)
                self.refused("missing_mention", "01-instagram", only=False)
        self.instagram["text"] = "He met @BRAND.fr.\n#partner"
        self.assertTrue(self.check()["ready"])

    def test_a_sign_is_found_inside_a_word(self):
        self.plan["platforms"]["youtube"]["rules"][1]["check"] = [{"in": "text", "must_not": ["|"]}]
        self.youtube["text"] = "a|b #Partner"
        self.refused("rule_broken", "01-youtube", saying="|")

    def test_mention_or_hashtag_forgotten_by_the_plan_itself(self):
        for sheet in self.plan["platforms"].values():
            for item in sheet["rules"]:
                item["check"] = []
        self.youtube.update(title="He did it", text="Watch this")
        self.refused("missing_mention", "01-youtube", saying="@brand", only=False)
        self.refused("missing_hashtag", "01-youtube", saying="#Partner", only=False)

    def test_mention_of_another_platform(self):
        self.youtube["text"] = "Instagram: @brand.fr\n#Partner"
        self.refused("foreign_mention", "01-youtube")

    def test_text_too_long(self):
        self.youtube["text"] = "#Partner " + "a" * 52
        self.refused("too_long", "01-youtube", saying="yt-mention")
        self.plan["platforms"]["youtube"]["rules"][0]["check"].pop()
        self.youtube["text"] = "#Partner " + "é" * 2496  # 5 001 bytes, but only 2 505 characters.
        self.refused("too_long", "01-youtube", saying="octets")
        self.youtube["text"] = "#Partner"
        self.instagram["text"] = "@brand.fr #Partner " + "🍿" * 1091  # 2 201, an emoji counts twice.
        self.refused("too_long", "01-instagram")
        self.instagram["text"] = self.instagram["text"][:-1]
        self.assertTrue(self.check()["ready"])

    def test_too_many_hashtags(self):
        self.instagram["text"] = "@brand.fr #Partner #a #b #c"
        self.refused("too_many_hashtags", "01-instagram", saying="ig-hashtag")
        self.plan["platforms"]["instagram"]["rules"][1]["check"].pop()
        self.assertTrue(self.check()["ready"])
        self.instagram["text"] += " #d #e"
        self.refused("too_many_hashtags", "01-instagram", saying="Plus de 5")

    def test_title(self):
        for title in (None, "", "@brand " + "a" * 94, "@brand <3"):
            with self.subTest(title):
                self.youtube["title"] = title
                self.refused("invalid_title", "01-youtube", only=False)
        self.youtube["title"] = "@brand " + "a" * 93
        self.instagram["title"] = "Lost"
        self.refused("invalid_title", "01-instagram")

    def test_visibility_that_the_platform_does_not_have(self):
        self.youtube["visibility"] = "private"
        self.assertTrue(self.check()["ready"])
        self.instagram["visibility"] = "private"
        self.refused("invalid_visibility", "01-instagram")
        self.write(self.campaign / "profile.json", {"name": "Essai"})
        self.plan["platforms"]["tiktok"] = {"allowed": True, "rules": []}
        self.plan["posts"] = [post("01-tiktok", self.clip, "tiktok", "tt", None, "Hello", [], visibility="private")]
        self.refused("invalid_visibility", "01-tiktok")
        self.plan["posts"][0]["paid_partnership"] = "none"
        self.assertTrue(self.check()["ready"])
        self.plan["posts"][0]["visibility"] = "unlisted"
        self.refused("invalid_visibility", "01-tiktok")

    def test_date(self):
        self.youtube["at"] = "2026-12-28T12:00:00Z"
        self.refused("past_date", "01-youtube")
        self.youtube["at"] = "2026-12-28T13:30:00+02:00"
        self.refused("past_date", "01-youtube")
        for at in (None, "demain", "2026-12-28T17:00:00"):
            with self.subTest(at):
                self.youtube["at"] = at
                self.refused("invalid_date", "01-youtube")

    def test_same_clip_twice_in_the_plan(self):
        corrected = self.clip.parent / "corrections" / "01_v2.mp4"
        corrected.parent.mkdir()
        corrected.write_bytes(b"corrected clip")
        again = {**self.youtube, "id": "again", "clip": str(corrected)}
        self.plan["posts"].append(again)
        self.refused("duplicate", "again", saying="01-youtube")
        again["account"] = "UC2"
        self.assertTrue(self.check()["ready"])

    def test_clip_already_sent_to_this_account(self):
        sent = {"clip": str(self.clip), "sha256": "0" * 64, "platform": "youtube", "account": "UC1", "visibility": "public", "state": "scheduled"}
        moved = {"clip": str(self.root / "elsewhere.mp4"), "sha256": hashlib.sha256(b"first clip").hexdigest()}
        for changes, refused in (({}, True), (moved, True), ({"state": "posted"}, True), ({"account": "UC2"}, False),
                                 ({"state": "failed"}, False), ({"visibility": "private"}, False)):
            with self.subTest(changes):
                self.write(self.campaign / "publications" / "registry.json", {"schema": "shorty.publications/v1", "posts": [{**sent, **changes}]})
                if refused:
                    self.refused("duplicate", "01-youtube", saying="déjà")
                else:
                    self.assertTrue(self.check()["ready"])

    def test_unreadable_registry_never_hides_a_double(self):
        registry = self.campaign / "publications" / "registry.json"
        for content in ("{", '{"schema": "shorty.publications/v1", "posts": [{}]}'):
            with self.subTest(content):
                registry.write_text(content, encoding="utf-8")
                self.refused("unreadable_registry")

    def test_rule_not_judged(self):
        judged = self.youtube["rules"]
        for rules, saying in ((judged[:1], "non jugée"), (judged + judged[:1], "plusieurs fois"),
                              (judged + [{"rule": "ghost", "state": "ok"}], "absente")):
            with self.subTest(saying):
                self.youtube["rules"] = rules
                self.refused("unjudged_rule", "01-youtube", saying=saying)

    def test_question_blocks_until_it_is_answered(self):
        question = {"id": "q1", "blocking": True, "question": "Quel compte ?", "why": "…", "posts": ["01-youtube"], "proposal": "…"}
        self.youtube["rules"][1]["state"] = "ask"
        self.refused("unjudged_rule", "01-youtube", saying="aucune question")
        self.plan["questions"] = [question]
        self.refused("open_question", "01-youtube", saying="Quel compte")
        question["blocking"] = False
        report = self.check()
        self.assertTrue(report["ready"])
        self.assertEqual([item["code"] for item in report["reminders"]], ["open_question"])
        question.update(blocking=True, answer="UC1")
        self.refused("unjudged_rule", "01-youtube")  # The answer is there, but the rule was not settled with it.
        self.youtube["rules"][1]["state"] = "ok"
        self.assertTrue(self.check()["ready"])

    def test_unknown_campaign(self):
        self.plan["campaign"] = "absente"
        self.refused("unknown_campaign")

    def test_malformed_plan(self):
        def misspelt(plan):
            plan["platforms"]["youtube"]["rules"][0]["check"][0]["must_nott"] = ["x"]

        changes = {
            "schema": lambda plan: plan.update(schema="shorty.publication/v2"), "posts": lambda plan: plan.update(posts=[]),
            "must_nott": misspelt, "posts[0].at": lambda plan: plan["posts"][0].pop("at"),
            "posts[0] ": lambda plan: plan["posts"].__setitem__(0, "x"), "deux fois": lambda plan: plan["posts"][1].update(id="01-youtube"),
            "platforms.x": lambda plan: plan["platforms"].update(x={"allowed": True, "rules": []}),
            "visibility": lambda plan: plan["posts"][0].update(visibility=["public"]),
            "post inconnu": lambda plan: plan["questions"].append({"id": "q", "blocking": True, "question": "?", "posts": ["ghost"]}),
        }
        correct = json.dumps(self.plan)
        for saying, change in changes.items():
            with self.subTest(saying):
                self.plan = json.loads(correct)
                change(self.plan)
                self.refused("invalid_plan", saying=saying)
        self.plan = []
        self.refused("invalid_plan")
        (self.root / "broken.json").write_text("{", encoding="utf-8")
        for name in ("broken.json", "absent.json"):
            self.assertEqual(check_plan(self.root / name, NOW)["problems"][0]["code"], "invalid_plan")

    def test_every_problem_is_listed_and_the_same_one_only_once(self):
        self.youtube["at"] = self.instagram["at"] = None
        self.instagram["account"] = None
        problems = self.check()["problems"]
        self.assertEqual([(item["code"], item["posts"]) for item in problems],
                         [("invalid_date", ["01-youtube", "01-instagram"]), ("missing_account", ["01-instagram"])])

    def test_profile_hashtag_missing_is_a_reminder(self):
        self.write(self.campaign / "profile.json", {**PROFILE, "hashtags": ["#Partner", "#Extra"]})
        report = self.check()
        self.assertTrue(report["ready"])
        self.assertEqual([(item["code"], item["posts"]) for item in report["reminders"]], [("profile_hashtag", ["01-youtube", "01-instagram"])])

    def test_command_answers_in_json_without_starting_any_program(self):
        for post_ in self.plan["posts"]:
            post_["at"] = "2099-01-01T00:00:00Z"
        for account, status in (("UC1", 0), (None, 1)):
            self.youtube["account"] = account
            path, printed, code = self.write(self.root / "plan.json", self.plan), io.StringIO(), 0
            with patch.object(sys, "argv", ["shorty.py", "publish", "check", str(path)]), contextlib.redirect_stdout(printed), \
                    patch("subprocess.Popen", side_effect=AssertionError("a program was started")):
                try:
                    cli.main()
                except SystemExit as stop:
                    code = stop.code
            self.assertEqual((code, json.loads(printed.getvalue())["ready"]), (status, status == 0))


if __name__ == "__main__":
    unittest.main()
