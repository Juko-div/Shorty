import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tests.test_recut import montage
from tools import window_covers
from tools.clip_files import prepare
from tools.decide import framing, windows
from tools.engine.capabilities import node
from tools.engine.errors import EngineError
from tools.engine.windows import WINDOWS
from tools.layout_specs import resolve_format_id


class Windows(unittest.TestCase):
    def choose(self, name, width=1920, height=1080, shots=(), segments=()):
        with (patch.object(windows.reframer, "detect_camera_cuts_and_crops", return_value=list(shots)),
              patch.object(windows.reframer, "analyze_hybrid_segments", return_value=list(segments)),
              patch.object(windows.reframer, "detect_speaker_positions", return_value=(None, None, None))):
            return framing.choose("x.mp4", 0, 4, width, height, mode=name)[0]

    def test_every_window_stays_in_the_source_without_deforming_it(self):
        for name, window in WINDOWS.items():
            self.assertEqual(resolve_format_id(name), name)
            self.assertEqual(len(window.panels), len(window.looks), name)
            self.assertEqual(len({panel[2:] for panel in window.panels}), 1, name)
            for left, top, wide, tall in window.panels:
                self.assertTrue(0 <= left and 0 <= top and left + wide <= 1080 and top + tall <= 1920, name)
            for width, height in ((1920, 1080), (1080, 1920), (1280, 720)):
                with self.subTest(window=name, source=(width, height)):
                    chosen = self.choose(name, width, height, shots=[(0, 2, 0), (2, 4, width)])
                    crop_w, crop_h = chosen.size
                    self.assertAlmostEqual(crop_w / crop_h, wide / tall, delta=0.03 * wide / tall)
                    for position in chosen.positions:
                        for axis, limit in zip(position, (width - crop_w, height - crop_h)):
                            for value in [shot[2] for shot in axis] if isinstance(axis, tuple) else [axis]:
                                self.assertTrue(0 <= value <= limit)

    def test_two_people_share_the_pictures(self):
        talk = [{"st": 0, "et": 2, "type": "solo", "crop_x": 1000},
                {"st": 2, "et": 4, "type": "duo", "crop_x": 0, "left_x": 480, "right_x": 1440}]
        chosen = self.choose("window_stack2", segments=talk)
        left, right = (position[0][1][2] + chosen.size[0] / 2 for position in chosen.positions)
        self.assertAlmostEqual(left, 480, delta=2)
        self.assertAlmostEqual(right, 1440, delta=2)

    def test_cover_opens_where_the_source_is(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(window_covers, "DEFAULT_TEMP_DIR", folder):
            for name, window in WINDOWS.items():
                with self.subTest(window=name), Image.open(window_covers.cover(name)) as picture:
                    alpha = picture.getchannel("A")
                    for left, top, wide, tall in window.panels:
                        self.assertEqual(alpha.getpixel((left + wide // 2, top + tall // 2)), 0)
                    holes = alpha.point(lambda value: 255 if value < 250 else 0).getbbox()
                    outside = (min(p[0] for p in window.panels), min(p[1] for p in window.panels),
                               max(p[0] + p[2] for p in window.panels), max(p[1] + p[3] for p in window.panels))
                    self.assertTrue(all(a >= b for a, b in zip(holes[:2], outside[:2])), (holes, outside))
                    self.assertTrue(all(a <= b for a, b in zip(holes[2:], outside[2:])), (holes, outside))

    def test_the_renderer_draws_the_cover_and_a_wrong_count_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            clip = replace(montage(), nodes=(self.choose("window_4x3"),))
            with self.assertRaises(EngineError):
                clip.graph()
            ready = prepare(clip, Path(folder), "x")[0]
            self.assertTrue(Path(ready.nodes[0].cover).is_file())
            ready.graph()
            wrong = node("frame.window", shape="window_stack2", size=(100, 100), positions=[(0, 0)])
            with self.assertRaises(EngineError):
                prepare(replace(clip, nodes=(wrong,)), Path(folder), "x")[0].graph()


if __name__ == "__main__":
    unittest.main()
