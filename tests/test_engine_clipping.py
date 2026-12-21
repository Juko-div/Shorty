from unittest import TestCase
from tools.engine.clipping import MediaAsset, ExportSettings
from tools.engine.timeline import words


class ClippingTests(TestCase):
    def test_two_cuts_share_source_and_map_words(self):
        asset = MediaAsset("x.mp4", "digest", True)
        left = asset.extract(1, 2)
        right = asset.extract(2, 3)
        self.assertIs(left.source, right.source)
        transcript = [dict(start=1.5, end=2.5, word="a"), dict(start=3, end=4, word="b")]
        a = left.project(words=transcript)
        b = right.project(words=transcript)
        self.assertEqual(words(a), [dict(start=.5, end=1, word="a")])
        self.assertEqual(words(b), [dict(start=0, end=.5, word="a")])
        with self.assertRaises(ValueError):
            asset.extract(2, 1)
        with self.assertRaises(ValueError):
            left.project(ExportSettings(width=301))
