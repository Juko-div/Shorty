import unittest

import numpy as np

from tools.editorial_plan import validate_editorial_plan
from tools.spatial_subtitles import SpatialRenderer, place, spatial_plan


class TestSpatial(unittest.TestCase):
    def test_headroom(self):
        maps = np.zeros((384, 216, 4), np.float32)
        maps[117:, :, 0] = 1
        maps[120:245, 65:153, 1] = 1
        self.assertEqual(place(maps, 2.5, None)[0], "top")

    def test_sides_and_face_priority(self):
        maps = np.zeros((300, 400, 4), np.float32)
        maps[:, 116:284, 0:2] = 1
        self.assertEqual(place(maps, 1.8, "right")[0], "left")
        self.assertEqual(place(maps, 1.8, "left")[0], "right")
        maps[:, :120, 1] = 1
        self.assertEqual(place(maps, 1.8, "right")[0], "right")

    def test_words_and_pause(self):
        words = [
            {"word": t, "start": i, "end": i + 0.18}
            for t, i in [("Une", 0), ("idée.", 0.25), ("Encore", 1.8), ("une", 2.05)]
        ]
        plan = spatial_plan(words)
        validate_editorial_plan(plan)
        self.assertEqual([len(s["words"]) for s in plan["scenes"]], [2, 2])
        r = SpatialRenderer()
        r.cues = [(s, None, None) for s in plan["scenes"]]
        self.assertEqual(r.get_frame_elements(plan, 0.02), [(0, 1)])
        self.assertEqual(r.get_frame_elements(plan, 0.34), [(0, 2)])
        self.assertFalse(r.get_frame_elements(plan, 1.5))
