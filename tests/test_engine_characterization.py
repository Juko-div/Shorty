import unittest
from tools import shorty3 as api


class Characterization(unittest.TestCase):
    def test_window_composes_at_fractional_cut(self):
        p = {"tracks": [{"items": [
            {"type": "video", "start": 1, "source_start": 10, "duration": 4,
             "words": [{"word": "one", "start": 11, "end": 12},
                       {"word": "two", "start": 12, "end": 13}]},
            {"type": "text", "start": 3, "duration": 1}]}]}
        direct = api.window(p, 2.5, .5)
        self.assertEqual(direct, api.window(api.window(p, 1, 3), 1.5, .5))
        self.assertEqual(len(direct["tracks"][0]["items"]), 1)
        self.assertEqual(api.words(direct), [{"word": "one", "start": 0, "end": .5}])
        self.assertEqual(direct["tracks"][0]["items"][0]["_phase"], 1.5)
        direct["tracks"][0]["items"][0]["words"].clear()
        self.assertEqual(len(p["tracks"][0]["items"][0]["words"]), 2)

    def test_empty_window_and_invalid_input(self):
        p = {"tracks": [{"items": []}]}
        self.assertEqual(api.window(p, 3, 2), p)
        for start, length in ((-1, 1), (0, 0), (0, float("nan"))):
            with self.assertRaises(ValueError):
                api.window(p, start, length)
