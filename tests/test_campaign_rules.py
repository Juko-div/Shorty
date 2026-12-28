import tempfile
import unittest
from pathlib import Path

from tools.campaign_rules import campaign_rules, write_checklist
from tools.curation import build_curation_view_markdown, build_curator_delegation_prompt

CAMPAIGN = {"name": "Test", "min_duration": 15, "max_duration": 60, "mentions": ["@studio"], "hashtags": ["#game"],
            "rules": {"watermark_required": True, "content": "No other brand", "youtube": "@studio in the title", "platforms": ["tiktok", "youtube"]}}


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
