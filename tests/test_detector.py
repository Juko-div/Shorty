"""
Tests pour la détection automatique des moments viraux.
"""

import os
import sys
import unittest

src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from tools.detector import (
    score_hook,
    score_substance,
    generate_hook_title,
    detect_viral_segments,
    find_punchy_start_point
)

class TestDetector(unittest.TestCase):

    def test_score_hook_high_curiosity(self):
        hook_words = [
            {"word": "Why", "clean": "why", "start": 0.0, "end": 0.3},
            {"word": "did", "clean": "did", "start": 0.35, "end": 0.5},
            {"word": "he", "clean": "he", "start": 0.55, "end": 0.7},
            {"word": "lose", "clean": "lose", "start": 0.75, "end": 1.0},
            {"word": "his", "clean": "his", "start": 1.05, "end": 1.2},
            {"word": "first", "clean": "first", "start": 1.25, "end": 1.6},
            {"word": "million", "clean": "million", "start": 1.65, "end": 2.1},
            {"word": "dollars?", "clean": "dollars", "start": 2.15, "end": 2.7},
        ]
        score = score_hook(hook_words)
        self.assertGreater(score, 18.0)

    def test_score_hook_penalize_filler(self):
        filler_words = [
            {"word": "I", "clean": "i", "start": 0.0, "end": 0.2},
            {"word": "mean", "clean": "mean", "start": 0.25, "end": 0.5},
            {"word": "yeah,", "clean": "yeah", "start": 0.55, "end": 0.8},
            {"word": "maybe", "clean": "maybe", "start": 0.85, "end": 1.1},
            {"word": "so.", "clean": "so", "start": 1.15, "end": 1.4},
        ]
        score = score_hook(filler_words)
        self.assertLess(score, 0.0)

    def test_score_hook_bold_statement(self):
        bold_words = [
            {"word": "There", "clean": "there", "start": 0.0, "end": 0.2},
            {"word": "are", "clean": "are", "start": 0.25, "end": 0.4},
            {"word": "three", "clean": "three", "start": 0.45, "end": 0.7},
            {"word": "types", "clean": "types", "start": 0.75, "end": 1.0},
            {"word": "of", "clean": "of", "start": 1.05, "end": 1.2},
            {"word": "failure.", "clean": "failure", "start": 1.25, "end": 1.7},
        ]
        score = score_hook(bold_words)
        self.assertGreater(score, 25.0)

    def test_score_substance_high_stakes(self):
        words = [
            {"word": "We", "clean": "we"},
            {"word": "wired", "clean": "wired"},
            {"word": "$100,000,000", "clean": "100000000"},
            {"word": "to", "clean": "to"},
            {"word": "the", "clean": "the"},
            {"word": "bank", "clean": "bank"},
            {"word": "after", "clean": "after"},
            {"word": "being", "clean": "being"},
            {"word": "sued", "clean": "sued"},
        ]
        substance = score_substance(words)
        self.assertGreater(substance, 10.0)

    def test_score_substance_small_talk_fluff(self):
        words = [
            {"word": "What", "clean": "what"},
            {"word": "flavor", "clean": "flavor"},
            {"word": "Celsius", "clean": "celsius"},
            {"word": "was", "clean": "was"},
            {"word": "that?", "clean": "that"},
            {"word": "It", "clean": "it"},
            {"word": "was", "clean": "was"},
            {"word": "peach.", "clean": "peach"},
        ]
        substance = score_substance(words)
        self.assertLess(substance, 0.0)

    def test_generate_hook_title(self):
        words = [
            {"word": "The"}, {"word": "biggest"}, {"word": "mistake"},
            {"word": "in"}, {"word": "music"}, {"word": "history."}
        ]
        title = generate_hook_title(words)
        self.assertEqual(title, "THE BIGGEST MISTAKE IN MUSIC HISTORY.")

    def test_generate_hook_title_story_signature(self):
        words = [
            {"word": "mari", "start": 0.0},
            {"word": "slammed", "start": 0.3},
            {"word": "40,000", "start": 0.6},
            {"word": "cash", "start": 0.9},
            {"word": "on", "start": 1.2},
            {"word": "the", "start": 1.4},
            {"word": "chase", "start": 1.6},
            {"word": "desk", "start": 1.8},
        ]
        title = generate_hook_title(words)
        # Preserve the amount actually spoken without assuming its currency.
        self.assertEqual(title, "MARI SLAMMED 40,000 CASH ON THE CHASE DESK")

    def test_detect_viral_segments_empty(self):
        empty_data = {"duration": 10.0, "segments": []}
        clips = detect_viral_segments(empty_data)
        self.assertEqual(len(clips), 0)

    def test_find_punchy_start_point_strips_fluff(self):
        words = [
            {"word": "Well,", "start": 0.0, "end": 0.3},
            {"word": "yeah,", "start": 0.35, "end": 0.6},
            {"word": "okay.", "start": 0.65, "end": 0.9},
            {"word": "Singing", "start": 1.5, "end": 1.9},
            {"word": "a", "start": 1.95, "end": 2.1},
            {"word": "song", "start": 2.15, "end": 2.5},
            {"word": "right", "start": 2.55, "end": 2.8},
            {"word": "now.", "start": 2.85, "end": 3.2},
        ]
        punchy_t = find_punchy_start_point(words, max_search_sec=5.0)
        self.assertEqual(punchy_t, 1.5)

    def test_generate_hook_title_viral_patterns(self):
        words_regret = [
            {"word": "He", "start": 0.0},
            {"word": "regretted", "start": 0.3},
            {"word": "eating", "start": 0.6},
            {"word": "that.", "start": 0.9},
        ]
        self.assertEqual(generate_hook_title(words_regret, genre="entertainment"), "THE EXACT SECOND HE REGRETTED THIS...")

        words_theme = [
            {"word": "Do", "start": 0.0},
            {"word": "you", "start": 0.2},
            {"word": "know", "start": 0.4},
            {"word": "my", "start": 0.6},
            {"word": "theme", "start": 0.8},
            {"word": "song?", "start": 1.0},
            {"word": "Never", "start": 1.2},
            {"word": "heard", "start": 1.4},
            {"word": "it.", "start": 1.6},
        ]
        self.assertEqual(generate_hook_title(words_theme, genre="entertainment"), "HE TESTED HER ON HIS OWN THEME... 💀")

        words_rigged = [
            {"word": "You", "start": 0.0},
            {"word": "guys", "start": 0.2},
            {"word": "totally", "start": 0.4},
            {"word": "rigged", "start": 0.6},
            {"word": "this", "start": 0.8},
            {"word": "game.", "start": 1.0},
        ]
        self.assertEqual(generate_hook_title(words_rigged, genre="entertainment"), "HE CAUGHT THEM CHEATING RED-HANDED")

if __name__ == "__main__":
    unittest.main()
