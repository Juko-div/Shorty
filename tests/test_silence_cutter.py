import unittest
from tools.silence_cutter import compute_intervals, build_mapping, remap_time


class TestSilenceCutter(unittest.TestCase):
    def test_short_silences_kept(self):
        words = [
            {"word": "a", "start": 0.0, "end": 0.5},
            {"word": "b", "start": 0.7, "end": 1.0},  # gap 0.2
            {"word": "c", "start": 1.2, "end": 1.5},  # gap 0.2
        ]
        iv = compute_intervals(words, 0, 2)
        # Un seul segment couvrant tout
        self.assertEqual(len(iv), 1)
        self.assertAlmostEqual(iv[0][0], 0.0 - 0.05 if False else -0.05 or 0, delta=0.1)
        self.assertAlmostEqual(iv[0][1], 1.65, delta=0.1)

    def test_long_silence_reduced_to_0_8(self):
        words = [
            {"word": "a", "start": 0.0, "end": 0.5},
            {"word": "b", "start": 3.0, "end": 3.5},  # gap 2.5 -> long
        ]
        iv = compute_intervals(words, 0, 4)
        self.assertEqual(len(iv), 2)
        # premier segment se termine à 0.5 + 0.8 = 1.3
        self.assertAlmostEqual(iv[0][1], 1.3, delta=0.01)
        # second commence à 3.0
        self.assertAlmostEqual(iv[1][0], 3.0, delta=0.01)
        m, dur = build_mapping(iv)
        # silence résultant entre fin de parole a (0.5) et début de parole b (3.0)
        end_a = remap_time(0.5, m)
        start_b = remap_time(3.0, m)
        self.assertAlmostEqual(start_b - end_a, 0.8, delta=0.01)

    def test_remap_monotonic(self):
        iv = [(0.0, 1.0), (3.0, 4.0)]
        m, dur = build_mapping(iv)
        self.assertAlmostEqual(remap_time(0.5, m), 0.5, delta=1e-6)
        self.assertAlmostEqual(remap_time(3.0, m), 1.0, delta=1e-6)
        self.assertAlmostEqual(remap_time(3.5, m), 1.5, delta=1e-6)

    def test_empty_words_returns_whole(self):
        iv = compute_intervals([], 0, 5)
        self.assertEqual(iv, [(0, 5)])


if __name__ == "__main__":
    unittest.main()