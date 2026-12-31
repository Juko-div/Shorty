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
        for rule in rules:
            self.assertEqual(prompt.count(rule), 1, rule)  # Once is enough: the curator pays for every repetition.

    def test_the_curator_reads_every_word_once_with_its_times(self):
        said = [("Hey.", 1.04, 1.4, "a"), ("So", 3.0, 3.2, "b"), ("my", 3.2, 3.4, "b"), ("flag.", 3.4, 3.96, "b"), ("What?", 4.1, 4.4, "a")]
        transcript = {"segments": [{"words": [dict(word=word, start=start, end=end, speaker=voice)]} for word, start, end, voice in said],
                      "audio_events": [{"start": 4.5, "end": 5.0, "text": "[laughs]"}]}
        view = build_curation_view_markdown(transcript, "v.mp4")
        self.assertEqual(view.splitlines()[1:], ["1.0-1.4 V1: Hey.", "3.0-4.0 V2: So my flag.", "4.1-5.0 V1: What? [laughs]"])
        plain = {"segments": [{"start": 0, "end": 2, "text": "One line."}, {"start": 5, "end": 6, "text": "Two."}]}
        self.assertEqual(build_curation_view_markdown(plain, "v.mp4").splitlines()[1:], ["0.0-2.0: One line.", "5.0-6.0: Two."])

    def test_the_check_raises_no_false_alarm(self):
        from tools.curation_guard import diagnose_clip, edges

        words = [dict(word=word, start=start, end=end) for word, start, end in (("comfortable.", 0.5, 1.02), ("So", 1.05, 1.2), ("my", 1.3, 1.5), ("video", 1.6, 1.9),
                                                                              ("part", 2.0, 2.3), ("is", 2.4, 2.6), ("over.", 2.7, 3.18), ("Next", 3.19, 3.5))]
        clip = dict(start=1.0, end=3.2, hook_title="she plays her part in his short video", title_reason="a", local_idea="b", payoff="c", ending_reason="d")
        self.assertEqual(diagnose_clip(clip, 0, words, 10.0), [])  # Limits rounded to a tenth brush the words beside: they stay out.
        asked = {**clip, "end": 5.2}
        for last, codes in (("that?", []), ("that", ["SUSPICIOUS_DANGLING_ENDING"])):
            self.assertEqual([item["code"] for item in diagnose_clip(asked, 0, [*words, dict(word=last, start=4.9, end=5.18)], 10.0)], codes)
        self.assertEqual((edges(words, 1.0, 3.2, 2), edges(words, None, 3)), ({"opens": "So my", "closes": "is over."}, {}))
        self.assertEqual([item["code"] for item in diagnose_clip({**clip, "start": 1.1, "hook_title": "Part 2"}, 0, words, 10.0)], ["START_WORD_TRUNCATED", "VAGUE_TITLE_WARNING"])

    def test_a_long_transcript_is_read_in_parts_without_a_hole(self):
        from tools.curation import PART, _parts

        self.assertEqual(_parts("a\nb\n"), [(1, 2)])
        parts = _parts("\n".join(["x" * 999] * 200))
        self.assertEqual((parts[0][0], sum(size for _, size in parts)), (1, 200))
        self.assertTrue(all(first + size == after for (first, size), (after, _) in zip(parts, parts[1:])))
        self.assertTrue(all(size * 1000 <= PART for _, size in parts))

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
