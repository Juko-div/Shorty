import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from PIL import Image

from tests.test_recut import montage
from tests.test_caption_styles import lines
from tools import window_covers
from tools.clip_files import prepare
from tools.decide import extras, framing, windows
from tools.engine.capabilities import node
from tools.engine.corrections import correct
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
                {"st": 2, "et": 4, "type": "duo", "crop_x": 0, "left_x": 480, "right_x": 1440, "left_y": 500, "right_y": 300}]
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
        with self.assertRaises(EngineError):
            node("frame.window", shape="window_stack2", size=(100, 100), positions=[(0, 0)])

    def test_a_window_can_last_a_moment_that_follows_the_words(self):
        moment = node("frame.window", shape="window_keyhole", during=[({"word": "w1"}, {"word": "w3"})])
        clip = montage()
        clip = replace(clip, nodes=(clip.nodes[0], moment, *clip.nodes[1:]))
        with (patch("tools.ffmpeg.get_video_metadata", return_value={"width": 1920, "height": 1080, "duration": 600}),
              patch.object(windows.reframer, "detect_camera_cuts_and_crops", return_value=[(0, 9, 300)])):
            done = windows.complete(clip)
        self.assertTrue(done.nodes[1].positions)
        self.assertIs(done.nodes[0], clip.nodes[0])
        self.assertIs(windows.complete(done), done)  # Nothing left to look for.
        with tempfile.TemporaryDirectory() as folder:
            text = prepare(done, Path(folder), "x")[0].graph().text
        times = {word["id"]: word["start"] - clip.start for word in clip.words}
        self.assertIn(f"enable='gte(t,{times['w1']:.6f})*lt(t,{times['w3']:.6f})'", text)
        square = replace(clip, nodes=(node("frame.square"), moment))
        with self.assertRaises(EngineError):
            windows.complete(square)

    def test_a_rendered_clip_takes_and_loses_a_moment(self):
        clip = montage()
        moment = {"type": "frame.window", "shape": "window_film", "during": [[{"word": "w1"}, {"word": "w3"}]]}
        more = correct(clip, [{"action": "add-effect", "effect": moment}])
        self.assertEqual(more.montage.nodes[1].type, "frame.window")
        self.assertEqual(len(more.moments), 1)
        less = correct(more.montage, [{"action": "remove-effect", "effect": "frame.window"}]).montage
        self.assertEqual(less.nodes, clip.nodes)
        for wrong in ({"action": "add-effect", "effect": {"type": "frame.window", "shape": "window_film"}},
                      {"action": "remove-effect", "effect": clip.nodes[0].type}):
            with self.assertRaises(EngineError):
                correct(clip, [wrong])

    def test_captions_follow_the_window_and_the_author_decides_first(self):
        moment = self.choose("window_keyhole")
        moment = replace(moment, during=(({"word": "w1"}, {"word": "w3"}),))

        def heights(**settings):
            clip = montage(node("captions.animated", style="rebond", **settings))
            clip = replace(clip, nodes=(clip.nodes[0], moment, *clip.nodes[1:]))
            times = {word["id"]: word["start"] - clip.start for word in clip.words}
            found = {True: set(), False: set()}
            for line in lines(clip):
                found[times["w1"] - 0.02 <= line[0] < times["w3"] - 0.02].add(round(line[3] / 1920, 2))
            return found

        followed, imposed = heights(), heights(position=0.3)
        self.assertGreater(min(followed[True]), 0.8)
        self.assertLess(max(followed[False]), 0.75)
        self.assertLess(max(imposed[True]), 0.4)

    def test_the_author_chooses_the_words_of_a_line(self):
        clip = montage(node("captions.animated", style="rebond", line=1, words=2))
        rows = {}
        for line in lines(clip):
            rows.setdefault((line[0], round(line[3])), []).append(line[6])
        self.assertTrue(all(len(row) == 1 for row in rows.values()), rows)

    def test_the_plan_of_a_clip_can_ask_for_windows(self):
        good = [{"shape": "window_stack3", "from": 2.0, "until": 3.0}]
        self.assertEqual(extras.problems({"windows": good}, 1.0, 7.0, [], "."), [])
        for wrong in ([{"shape": "nope", "from": 2, "until": 3}], [{"shape": "window_film", "from": 3, "until": 2}],
                      [{"shape": "window_film", "from": 2, "until": 9}], [{"shape": "window_film"}], {}):
            self.assertEqual([field for field, _ in extras.problems({"windows": wrong}, 1.0, 7.0, [], ".")], ["windows"])
        found = extras.windows(good, [{"id": "w4", "start": 2.1, "end": 2.3}, {"id": "w7", "start": 3.0, "end": 3.2}], 1.0, 6.0)
        self.assertEqual([time["word"] for time in found[0].during[0]], ["w4", "w7"])

    def test_slices_are_parts_of_one_picture(self):
        chosen, panels = self.choose("window_slices"), WINDOWS["window_slices"].panels
        steps = [b[1] - a[1] for a, b in zip(chosen.positions, chosen.positions[1:])]
        for step, above, below in zip(steps, panels, panels[1:]):
            self.assertAlmostEqual(step / chosen.size[1], (below[1] - above[1]) / above[3], delta=0.02)
        self.assertEqual(len({position[0] for position in chosen.positions}), 1)


if __name__ == "__main__":
    unittest.main()
