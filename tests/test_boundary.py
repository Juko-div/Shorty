"""
Tests unitaires pour le module boundary snapper multilingue.
"""

import os
import sys
import unittest

src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from tools.boundary import clean_word, snap_short_boundaries, get_dangling_words

class TestBoundarySnapper(unittest.TestCase):

    def test_clean_word(self):
        self.assertEqual(clean_word("Hello!"), "hello")
        self.assertEqual(clean_word("c'est"), "c'est")
        self.assertEqual(clean_word("...quoi?"), "quoi")
        self.assertEqual(clean_word("it's"), "it's")

    def test_dangling_words_multilingual(self):
        en_words = get_dangling_words("en")
        fr_words = get_dangling_words("fr")
        all_words = get_dangling_words()

        self.assertIn("and", en_words)
        self.assertIn("because", en_words)
        self.assertIn("et", fr_words)
        self.assertIn("donc", fr_words)
        self.assertIn("and", all_words)
        self.assertIn("et", all_words)

    def test_snap_short_boundaries_clean_ending(self):
        # Mots de test : "This is a great secret." followed by 0.6s pause, then "And then we left."
        words = [
            {"word": "This", "clean": "this", "start": 10.0, "end": 10.3, "index": 0},
            {"word": "is", "clean": "is", "start": 10.35, "end": 10.5, "index": 1},
            {"word": "a", "clean": "a", "start": 10.55, "end": 10.65, "index": 2},
            {"word": "great", "clean": "great", "start": 10.7, "end": 11.1, "index": 3},
            {"word": "secret.", "clean": "secret", "start": 11.15, "end": 11.6, "index": 4},
            # Silence de 0.6s
            {"word": "And", "clean": "and", "start": 12.2, "end": 12.4, "index": 5},
            {"word": "so", "clean": "so", "start": 12.45, "end": 12.7, "index": 6},
        ]

        # On demande un clip de 10.0 à 12.5s
        st, et = snap_short_boundaries(words, target_start=10.0, target_end=12.5, min_silence_gap=0.3)

        # Doit snapper le début avant 10.0s pour ne pas couper l'attaque
        self.assertLessEqual(st, 10.0)
        # Ne doit JAMAIS s'arrêter sur "And" ou "so" (dangling words), mais sur "secret."
        self.assertLess(et, 12.2)
        # Marge acoustique naturelle (vocal decay >= 150ms)
        self.assertGreaterEqual(et, 11.75)

    def test_punct_overrides_dangling(self):
        # Un mot avec ponctuation terminale forte ne doit pas être rejeté même s'il est dans dangling
        words = [
            {"word": "Never", "clean": "never", "start": 1.0, "end": 1.4, "index": 0},
            {"word": "again.", "clean": "again", "start": 1.5, "end": 2.0, "index": 1},
            # Pause de 0.8s
            {"word": "So", "clean": "so", "start": 2.8, "end": 3.0, "index": 2},
        ]
        st, et = snap_short_boundaries(words, target_start=1.0, target_end=2.2)
        self.assertLess(et, 2.7)
        self.assertGreaterEqual(et, 2.15)

    def test_snap_french_dangling_words(self):
        # Séquence française : "C'est une opportunité en or." silence "Et..."
        words = [
            {"word": "C'est", "clean": "c'est", "start": 5.0, "end": 5.4, "index": 0},
            {"word": "une", "clean": "une", "start": 5.45, "end": 5.65, "index": 1},
            {"word": "opportunité.", "clean": "opportunité", "start": 5.7, "end": 6.5, "index": 2},
            # Silence de 0.5s
            {"word": "Et", "clean": "et", "start": 7.0, "end": 7.2, "index": 3},
            {"word": "donc", "clean": "donc", "start": 7.25, "end": 7.5, "index": 4},
        ]

        st, et = snap_short_boundaries(words, target_start=5.0, target_end=7.3, language="fr")
        self.assertLessEqual(st, 5.0)
        # La fin doit être calée après "opportunité." et avant "Et" avec marge acoustique
        self.assertLess(et, 7.0)
        self.assertGreaterEqual(et, 6.65)

if __name__ == "__main__":
    unittest.main()
