"""
Tests unitaires pour le module d'accentuation sound design des montants d'argent (tools/money_sfx.py).
"""

import unittest
from pathlib import Path
from tools.money_sfx import (
    find_money_occurrences,
    build_money_sfx_filter,
    DEFAULT_CHA_CHING_PATH
)

class TestMoneySFX(unittest.TestCase):

    def test_find_money_occurrences_regex(self):
        words = [
            {"word": "He", "start": 0.5, "end": 0.7},
            {"word": "paid", "start": 0.8, "end": 1.1},
            {"word": "$100,000", "start": 1.2, "end": 1.8},
            {"word": "for", "start": 1.9, "end": 2.1},
            {"word": "this", "start": 2.2, "end": 2.4},
        ]
        found = find_money_occurrences(words, clip_start=0.0, clip_end=3.0)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["clean"], "$100,000")
        self.assertAlmostEqual(found[0]["rel_start"], 1.2, places=2)

    def test_find_money_occurrences_pair(self):
        words = [
            {"word": "It", "start": 1.0, "end": 1.2},
            {"word": "costs", "start": 1.3, "end": 1.6},
            {"word": "50", "start": 1.7, "end": 2.0},
            {"word": "thousand", "start": 2.05, "end": 2.4},
            {"word": "dollars", "start": 2.45, "end": 2.8},
        ]
        found = find_money_occurrences(words, clip_start=0.0, clip_end=4.0)
        self.assertEqual(len(found), 1)
        self.assertIn("50", found[0]["clean"])
        self.assertAlmostEqual(found[0]["rel_start"], 1.7, places=2)

    def test_find_money_occurrences_k_suffix(self):
        words = [
            {"word": "I", "start": 0.0, "end": 0.2},
            {"word": "made", "start": 0.3, "end": 0.5},
            {"word": "50k", "start": 0.6, "end": 0.9},
            {"word": "last", "start": 1.0, "end": 1.2},
            {"word": "month", "start": 1.3, "end": 1.6},
        ]
        found = find_money_occurrences(words, clip_start=0.0, clip_end=2.0)
        self.assertEqual(len(found), 1)
        self.assertEqual(found[0]["clean"], "50k")

    def test_cha_ching_file_exists(self):
        self.assertTrue(DEFAULT_CHA_CHING_PATH.exists(), "cha_ching.wav doit exister dans assets/audio/")

    def test_build_money_sfx_filter(self):
        occurrences = [
            {"clean": "$100,000", "rel_start": 2.5}
        ]
        res = build_money_sfx_filter(occurrences, clip_duration=10.0, volume=0.6)
        self.assertIsNotNone(res)
        filter_str, out_label = res
        self.assertEqual(out_label, "[a_enhanced]")
        self.assertIn("cha_ching.wav", filter_str)
        self.assertIn("adelay=delays=2500|2500", filter_str)
        self.assertIn("volume=0.60", filter_str)
        self.assertIn("amix=inputs=2", filter_str)

    def test_build_money_sfx_filter_empty(self):
        self.assertIsNone(build_money_sfx_filter([], clip_duration=10.0))

if __name__ == "__main__":
    unittest.main()
