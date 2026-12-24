import json
import tempfile
import unittest
from pathlib import Path

from tools import reader
from tools.campaign_rules import campaign_rules, write_checklist
from tools.curation import build_curation_view_markdown, build_curator_delegation_prompt

CAMPAIGN = {"name": "Test", "min_duration": 15, "max_duration": 60, "mentions": ["@studio"], "hashtags": ["#game"],
            "rules": {"watermark_required": True, "content": "No other brand", "youtube": "@studio in the title", "platforms": ["tiktok", "youtube"]}}
WORDS = [{"word": word, "start": 10 + number * 0.4, "end": 10.3 + number * 0.4} for number, word in enumerate("Stop. Get out of the car right now".split())]
CLIP = {"start": 10.0, "end": 13.0, "hook_title": "Get Out Now 👀"}


class Reader(unittest.TestCase):
    def answer(self, folder, **changes):
        item = {**CLIP, "understood": "A driver is stopped.", "leaves_at": None, "why": "It moves.", "broken_rules": [], "verdict": "keep", **changes}
        Path(folder, "review.json").write_text(json.dumps({"schema_version": reader.SCHEMA, "clips": [item]}), encoding="utf-8")

    def test_the_reader_sees_the_words_and_the_rules_but_not_the_reasons(self):
        with tempfile.TemporaryDirectory() as folder:
            text = Path(reader.write_prompt(folder, [{**CLIP, "local_idea": "secret reason"}], WORDS, CAMPAIGN)).read_text(encoding="utf-8")
        self.assertIn("`  0.0 s` Stop.", text)
        self.assertIn("`  0.4 s` Get out of the car right now", text)
        for rule in campaign_rules(CAMPAIGN):
            self.assertIn(rule, text)
        self.assertNotIn("secret reason", text)

    def test_a_clip_is_kept_only_once_read(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(reader.problems(folder, [CLIP]), ([1], []))
            self.answer(folder)
            self.assertEqual(reader.problems(folder, [CLIP]), ([], []))
            self.assertEqual(reader.problems(folder, [{**CLIP, "start": 10.5}]), ([1], []))  # Another cut is read again.
            self.answer(folder, why="")
            self.assertEqual(reader.problems(folder, [CLIP]), ([1], []))
            Path(folder, "review.json").write_text("not json", encoding="utf-8")
            self.assertEqual(reader.problems(folder, [CLIP]), ([1], []))

    def test_a_refusal_goes_back_to_the_curator(self):
        with tempfile.TemporaryDirectory() as folder:
            self.answer(folder, verdict="recut", leaves_at=11.5, why="Same sentence three times.")
            missing, refused = reader.problems(folder, [CLIP])
            self.assertEqual((missing, refused[0]["code"]), ([], "READER_RECUT"))
            self.assertIn("11.5 s", refused[0]["message"])
            self.assertEqual(reader.problems(folder, [{**CLIP, "reader_answer": "At 4 s the car explodes."}]), ([], []))
            self.answer(folder, broken_rules=["No other brand"])
            self.assertEqual(reader.problems(folder, [CLIP])[1][0]["code"], "READER_RULE")


class Rules(unittest.TestCase):
    def test_every_rule_reaches_the_curator(self):
        rules = campaign_rules(CAMPAIGN)
        self.assertEqual(len(rules), 7)
        self.assertEqual(campaign_rules({"rules": ["One", "Two"]}), ["One", "Two"])
        self.assertEqual(campaign_rules(None), [])
        with tempfile.TemporaryDirectory() as folder:
            prompt = build_curator_delegation_prompt(video="v.mp4", folder=Path(folder), count=2, minimum=15, maximum=60, genre="auto", campaign=CAMPAIGN)
            view = build_curation_view_markdown({"segments": []}, "v.mp4", 2, 15, 60, "auto", CAMPAIGN)
        for rule in rules:
            self.assertIn(rule, prompt)
            self.assertIn(rule, view)

    def test_what_was_ticked_stays_until_the_clip_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "checklist.md")
            write_checklist(file, CAMPAIGN, [("a.mp4", 1.0, 20.0, "One"), ("b.mp4", 30.0, 50.0, "Two")])
            text = file.read_text(encoding="utf-8")
            self.assertEqual(text.count("- [ ] "), 2 * (len(campaign_rules(CAMPAIGN)) + 3))
            file.write_text(text.replace("- [ ] ", "- [x] "), encoding="utf-8")
            write_checklist(file, CAMPAIGN, [("a.mp4", 1.0, 20.0, "One"), ("b.mp4", 31.0, 50.0, "Two")])
            first, second = file.read_text(encoding="utf-8").split("\n## ")[1:]
            self.assertNotIn("- [ ] ", first)
            self.assertNotIn("- [x] ", second)
