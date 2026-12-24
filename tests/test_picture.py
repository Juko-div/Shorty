"""Text kept off the person, light text made readable, and sounds placed by rule."""
import io
import json
import unittest
from contextlib import redirect_stdout
from dataclasses import replace
from unittest.mock import patch

import numpy as np

from tests.test_caption_styles import captioned, lines
from tests.test_recut import WORDS, montage
from tools import caption_placement, caption_styles as drawing
from tools.decide import extras, picture, sound_design
from tools.engine import caption_styles
from tools.engine.capabilities import node
from tools.engine.capabilities.image_tone import Tone
from tools.engine.corrections import correct
from tools.engine.errors import EngineError

FACE = (0.35, 0.3, 0.65, 0.5)
# A person in the middle: nothing above the head, the head, then the shoulders.
BANDS = tuple(() if index < 6 else (0.33, 0.67) if index < 12 else (0.05, 0.95) for index in range(picture.ROWS))


def seen(face=FACE, bands=BANDS):
    return tuple((1.0 + index / 2, face, bands) for index in range(14))


def with_person(style, **settings):
    clip = captioned(style, **settings)
    return replace(clip, nodes=tuple(replace(item, subject=seen()) if item.type == "captions.animated" else item for item in clip.nodes))


def hidden(clip, bands):
    """Part of the texts that lies on the person, line by line."""
    fonts = {}
    for name in caption_styles.names():
        style = __import__(f"tools.caption_styles.{name}", fromlist=["FONT"])
        for value in vars(style).values():
            if isinstance(value, tuple) and value and all(str(item).endswith((".ttf", ".otf")) for item in value):
                fonts[drawing.font(value).name] = drawing.font(value)
    for _, _, x, y, size, _, text, name in lines(clip):
        letters = size / fonts[name].ratio
        half, tall = fonts[name].width(text, letters) / 2, letters * 0.45
        area = 0.0
        for left, top, right, bottom in bands:
            area = max(area, max(0, min(x + half, right) - max(x - half, left)) * max(0, min(y + tall, bottom) - max(y - tall, top)))
        yield text, area / (4 * half * tall)


class Placement(unittest.TestCase):
    def test_no_style_covers_the_face(self):
        face = [(FACE[0] * 1080, FACE[1] * 1920, FACE[2] * 1080, FACE[3] * 1920)]
        for name in caption_styles.names():
            for strong in ([], ["w3"], [word["id"] for word in WORDS]):
                with self.subTest(style=name, strong=strong):
                    if name == "motion" and len(strong) > 1:
                        continue  # A full card hides the picture.
                    self.assertLessEqual(max(part for _, part in hidden(with_person(name, strong=strong), face)), 0.08)

    def test_some_styles_stay_off_the_whole_person(self):
        tall = 1920 / picture.ROWS
        person = [(band[0] * 1080, index * tall, band[1] * 1080, (index + 1) * tall) for index, band in enumerate(BANDS) if band]
        for name in ("motion", "spatial", "cinema", "escalier"):
            with self.subTest(style=name):
                self.assertLessEqual(max(part for _, part in hidden(with_person(name, strong=["w3"]), person)), 0.1)

    def test_words_go_on_both_sides_of_the_head(self):
        shown = lines(with_person("spatial"))
        self.assertTrue(any(line[2] < 0.33 * 1080 for line in shown) and any(line[2] > 0.67 * 1080 for line in shown))

    def placed(self, near, **settings):
        """The height taken by a line of a style, for what stands in the picture."""
        style = __import__("tools.caption_styles.net", fromlist=["FONT"])
        word = drawing.Word("w", "hello", 0.0, 1.0)
        scene = drawing.Scene((word,), 0.0, 1.0, 1080, 1920, 0.6, 1.0, "#FFFFFF", "#FFFFFF", drawing.font(style.FONT), room=900,
                              centre=540, frame=(0, 0, 1080, 1920), **settings)
        pieces, _ = caption_placement.clear(style, scene, near)
        return min(piece.y - piece.size / 2 for piece in pieces), max(piece.y + piece.size / 2 for piece in pieces)

    def test_the_title_and_the_edge_of_the_picture_are_avoided(self):
        free = caption_placement.Seen([], 0, 1, 1080, 1920)
        top, bottom = self.placed(free)
        self.assertTrue(top < 0.6 * 1920 < bottom)
        for moment, moved in (((0, 1), True), ((5, 6), False)):
            title = caption_placement.Seen([], 0, 1, 1080, 1920, [(*moment, (0, 1000, 1080, 1300))])
            above, under = self.placed(title)
            self.assertEqual(above >= 1290 or under <= 1010, moved)
        edge = caption_placement.Seen([(0.0, (), (), (), (0.3, 0.6))], 0, 1, 1080, 1920)
        above, under = self.placed(edge)
        self.assertFalse(above + 20 < 0.6 * 1920 < under - 20)

    def test_light_letters_leave_a_white_background(self):
        light = tuple("999999999" if 7 <= row <= 11 else "222222222" for row in range(16))
        top, bottom = self.placed(caption_placement.Seen([(0.0, (), (), light)], 0, 1, 1080, 1920))
        self.assertTrue(bottom <= 7 * 120 + 40 or top >= 12 * 120 - 40)

    def test_text_stays_in_a_card(self):
        card = node("frame.card", crop_size=1000)
        for name in caption_styles.names():
            with self.subTest(style=name):
                clip = captioned(name, layout="card")
                clip = replace(clip, nodes=(card, *clip.nodes[1:]))
                self.assertTrue(all(460 <= line[3] <= 1460 and 40 <= line[2] <= 1040 for line in lines(clip)))

    def test_the_light_and_the_bars_are_measured(self):
        wide = np.zeros((480, 270, 3), np.uint8)
        wide[160:320, :135] = 255
        light = picture.brightness(wide)
        self.assertEqual((light[0], light[8]), ("000000000", "999940000"))
        self.assertEqual(picture.edges(wide), (0.333, 0.667))

    def test_the_author_has_the_last_word(self):
        self.assertEqual(lines(with_person("net", position=0.4)), lines(captioned("net", position=0.4)))

    def test_a_close_shot_keeps_the_face_free(self):
        near = caption_placement.Seen([(0.0, FACE, ((0.0, 1.0),) * picture.ROWS)], 0, 1, 1080, 1920)
        self.assertEqual(len(near.avoided("face")), 1)
        self.assertEqual(near.beside[:2], (0.0, 0.0))


class Light(unittest.TestCase):
    def test_a_bright_picture_is_calmed_and_a_dark_one_is_left_alone(self):
        bright = np.zeros((2, 100, 100, 3), np.uint8)
        bright[:, :50], bright[:, 50:] = 250, 130
        darken, lights = picture.tone(bright)
        self.assertGreater(darken, 0)
        self.assertLess(Tone.at(0.98, darken, lights), 0.85)
        self.assertEqual(picture.tone(np.full((2, 50, 50, 3), 60, np.uint8)), (0.0, 1.0))
        self.assertEqual(picture.tone(np.zeros((2, 50, 50, 3), np.uint8)), (0.0, 1.0))

    def test_black_stays_black_and_levels_keep_their_order(self):
        levels = [Tone.at(step / 20, 0.35, 0.6) for step in range(21)]
        self.assertEqual(levels[0], 0)
        self.assertEqual(levels, sorted(levels))

    def test_what_is_left_out_is_measured_once(self):
        clip = montage(node("image.tone"), node("captions.animated", style="net"))
        with self.assertRaises(EngineError):
            clip.graph()
        frames = np.full((14, 480, 270, 3), 220, np.uint8)
        with patch.object(picture, "_pictures", return_value=(frames, 0.5)) as look, \
                patch.object(picture, "people", return_value=[(FACE, BANDS)] * 14):
            ready = picture.complete(clip)
            self.assertEqual(picture.complete(ready), ready)
            self.assertEqual(look.call_count, 1)
            moved = correct(ready, [{"action": "set-effect", "effect": "captions.animated", "settings": {"size": 1.2}}]).montage
            picture.complete(moved)
            self.assertEqual(look.call_count, 1)
            picture.complete(correct(ready, [{"action": "set-effect", "effect": "image.tone", "settings": {"darken": None}}]).montage)
            self.assertEqual(look.call_count, 2)
        tone = next(item for item in ready.nodes if item.type == "image.tone")
        self.assertIsNotNone(tone.darken)
        type(ready).from_json(ready.to_json())


class Sounds(unittest.TestCase):
    def setUp(self):
        self.words = [{"id": f"w{index}", "text": f"mot{index}", "start": 10 + index * 0.4, "end": 10.3 + index * 0.4, "segment": index // 8}
                      for index in range(70)]
        self.strong = {"w12", "w50"}
        with redirect_stdout(io.StringIO()):
            self.nodes = sound_design.design(self.words, self.strong, [6.0, 9.0, 13.0], 10.0, 28.0)
        self.times = {item.sound: [self._time(time) for time in item.times] for item in self.nodes}

    def _time(self, value):
        if not hasattr(value, "keys"):
            return value
        return next(word["start"] for word in self.words if word["id"] == value["word"]) - 10 + value.get("offset", 0)

    def _of(self, *names):
        return sorted(time for name in names for time in self.times.get(name, ()))

    def test_the_opening_the_shots_and_the_return_of_the_clicks(self):
        self.assertEqual(self._of(*sound_design.GLITCH), [0.0])
        clicks = self._of(*sound_design.CLICK)
        early = [time for time in clicks if time <= sound_design.OPENING]
        self.assertGreaterEqual(len(early), 5)
        self.assertLessEqual(len(early), sound_design.CLICKS)
        starts = [word["start"] - 10 for word in self.words]
        self.assertTrue(all(min(abs(time - start) for start in starts) < 0.001 for time in clicks))
        later = [time for time in clicks if time > sound_design.OPENING]
        self.assertTrue(later)
        self.assertLess(max(later) - min(later), 5)  # One sentence only.
        self.assertGreaterEqual(min(later) - max(early), sound_design.AGAIN)
        shots = [name for pair in sound_design.SHOTS for name in pair]
        for time in (6.0, 9.0, 13.0):
            self.assertTrue(any(abs(time - heard) < 0.001 for heard in self._of(*dict.fromkeys(shots))))

    def test_a_new_person_is_a_change_of_shot(self):
        clip = montage()
        moving = node("frame.crop", width=606, height=1080, x=[[0.0, 1.0, 100], [1.0, 2.0, 900], [2.0, 6.0, 940]])
        clip = replace(clip, nodes=(moving, node("frame.window", shape="window_1x1", during=[(3.0, 4.0)])))
        self.assertEqual(sound_design.shots(clip, [2.98, 5.0]), [1.0, 2.98, 4.0, 5.0])

    def test_a_missing_library_and_a_silent_clip(self):
        with patch.object(sound_design, "sounds", return_value={}), redirect_stdout(io.StringIO()):
            self.assertEqual(sound_design.design(self.words, self.strong, [6.0], 10.0, 28.0), [])
        with redirect_stdout(io.StringIO()):
            sound_design.design([], set(), [], 10.0, 28.0)

    def test_the_plan(self):
        self.assertEqual(extras.read_sfx("auto", 10, 38), "auto")
        choices = {"size": 1.2, "strong": [{"at": 14.8, "word": "mot12"}]}
        self.assertEqual(extras.read_captions(choices, 10, 38, self.words), choices)
        self.assertEqual(extras.captions(choices, self.words, 10, 28), {"size": 1.2, "strong": ["w12"]})
        for wrong in ({}, {"style": "net"}, {"size": 9}, {"strong": ["mot12"]}, {"strong": [{"at": 14.8, "word": "absent"}]}):
            with self.subTest(wrong=json.dumps(wrong)), self.assertRaises(ValueError):
                extras.read_captions(wrong, 10, 38, self.words)
        self.assertEqual([item.type for item in extras.colors({"tone": "auto", "contrast": 1.1})], ["image.tone", "image.color"])


if __name__ == "__main__":
    unittest.main()
