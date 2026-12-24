"""Animated caption styles: one file each, inside the picture, on time, with the choices of the author."""
import json
import re
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.test_recut import WORDS, montage
from tools import caption_styles as drawing
from tools.clip_files import canvas, prepare
from tools.engine import caption_styles
from tools.engine.capabilities import node
from tools.engine.catalogue import catalogue
from tools.engine.corrections import correct
from tools.engine.errors import EngineError
from tools.ffmpeg import run_ffmpeg

STYLE = '''"""Un style d'essai."""
from . import Piece

FONT, COLOR, ACCENT, POSITION = ("InstrumentSerif-Regular.ttf",), "#FFFFFF", "#FF0000", 0.5


def draw(scene):
    yield Piece(" ".join(word.text for word in scene.words), 540, scene.top(50) + 25, 50, scene.start, scene.end, scene.color)
'''
LINE = re.compile(r"Dialogue: \d+,([\d:.]+),([\d:.]+),.*?\\pos\(([-\d.]+),([-\d.]+)\)\\fs([\d.]+)\\1c&H(\w+)&.*?\}(.*)")


def seconds(text):
    hours, minutes, rest = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def lines(clip):
    """What the subtitle file shows: start, end, x, y, size, colour and text."""
    with tempfile.TemporaryDirectory() as folder:
        files = prepare(clip, Path(folder), "x")[1]
        text = files[0].read_text(encoding="utf-8")
    return [(seconds(a), seconds(b), float(x), float(y), float(size), color, said)
            for a, b, x, y, size, color, said in LINE.findall(text)]


def captioned(style="escalier", **settings):
    return montage(node("captions.animated", style=style, **settings))


class CaptionStyles(unittest.TestCase):
    def test_a_new_file_is_enough(self):
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "essai_socle.py").write_text(STYLE, encoding="utf-8")
            with (patch.object(caption_styles, "FOLDER", Path(folder)),
                  patch.object(drawing, "__path__", [*drawing.__path__, folder])):
                shown = lines(captioned("essai_socle", position=0.3))
                effect = next(item for item in catalogue()["effects"] if item["type"] == "captions.animated")
        self.assertEqual(effect["settings"]["style"]["choices"], {"essai_socle": "Un style d'essai."})
        self.assertTrue(shown)
        self.assertEqual({line[3] for line in shown}, {576.0})

    def test_styles_stay_inside_and_on_time(self):
        for name in caption_styles.names():
            style = __import__(f"tools.caption_styles.{name}", fromlist=["FONT"])
            font = drawing.font(tuple(style.FONT))
            for layout in ("full", "square"):
                for settings in ({}, {"size": 2.0, "strong": [word["id"] for word in WORDS]}, {"position": 0.05, "strong": ["w3"]},
                                 {"position": 0.95, "strong": ["w1", "w4"]}):
                    with self.subTest(style=name, layout=layout, settings=settings):
                        shown, (width, height) = lines(captioned(name, layout=layout, **settings)), canvas(layout)
                        for start, end, x, y, size, _, text in shown:
                            letters = size / font.ratio
                            half = font.width(text, letters) / 2
                            self.assertTrue(0 <= x - half and x + half <= width, text)
                            self.assertTrue(0 <= y - letters / 2 and y + letters / 2 <= height, text)
                            self.assertTrue(0 <= start < end <= 6.0)
                        for word in WORDS:
                            if 1.0 <= word["start"] < 7.0:
                                near = [line for line in shown if abs(line[0] - (word["start"] - 1.0)) < 0.02]
                                self.assertIn(word["text"], [line[-1] for line in near])

    def test_choices_of_the_author(self):
        shown = lines(captioned(strong=["w3"], accent="#FF8000", color="#112233"))
        accents = [line for line in shown if line[5] == "0080FF"]
        self.assertEqual([line[-1] for line in accents], [WORDS[3]["text"]])
        self.assertEqual({line[5] for line in shown}, {"0080FF", "332211"})
        larger = lines(captioned(size=1.2))
        self.assertAlmostEqual(larger[0][4] / lines(captioned())[0][4], 1.2, places=2)

    def test_wrong_choices_are_refused(self):
        for settings in ({"style": "inconnu"}, {"color": "red"}, {"position": 2}, {"size": 0}):
            with self.subTest(settings=settings), self.assertRaises(EngineError) as caught:
                captioned(**settings)
            self.assertEqual(caught.exception.code, "invalid_setting")
            json.dumps(caught.exception.to_dict())

    def test_the_cut_and_the_corrections_are_followed(self):
        clip = captioned(strong=["w3"])
        later = correct(clip, [{"action": "move-cut", "start": 1.5}]).montage
        before, after = ({line[-1]: line[0] for line in lines(item)} for item in (clip, later))
        self.assertAlmostEqual(before[WORDS[3]["text"]] - after[WORDS[3]["text"]], 0.5, places=2)
        result = correct(clip, [{"action": "set-word", "word": "w3", "text": "Corrected"}])
        self.assertEqual(result.warnings, ())
        self.assertIn("Corrected", [line[-1] for line in lines(result.montage)])
        gone = captioned(strong=["w0"]).recut(4.0, 3.0).montage  # The strong word leaves, the captions stay.
        self.assertTrue(lines(gone))

    def test_the_font_is_the_one_that_was_measured(self):
        for name in caption_styles.names():
            with self.subTest(style=name), tempfile.TemporaryDirectory() as folder:
                ready, _ = prepare(captioned(name), Path(folder), "x")
                graph = ready.graph()
                filters = re.search(r"ass='.*?':fontsdir='.*?'", graph.picture_text)[0]
                _, log = run_ffmpeg(["-f", "lavfi", "-i", "color=s=270x480:d=3", "-vf", filters, "-f", "null", "-"])
                style = __import__(f"tools.caption_styles.{name}", fromlist=["FONT"])
                data = drawing.font(tuple(style.FONT)).path.stem.replace("-", "").lower()
                used = re.findall(r"fontselect: \(.*?\) -> ([^,]+)", log)
                self.assertTrue(used)
                self.assertTrue(all(data.split("regular")[0] in item.replace("-", "").lower() for item in used), used)


if __name__ == "__main__":
    unittest.main()
