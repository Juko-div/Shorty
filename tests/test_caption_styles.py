"""Animated caption styles: one file each, inside the picture, on time, with the choices of the author."""
import io
import json
import re
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tests.test_recut import WORDS, montage
from tools import caption_styles as drawing
from tools import cutter
from tools.clip_files import canvas, prepare
from tools.engine import caption_styles
from tools.engine.capabilities import node
from tools.engine.catalogue import catalogue
from tools.engine.corrections import correct
from tools.engine.errors import EngineError
from tools.engine.montage import Montage
from tools.ffmpeg import run_ffmpeg

STYLE = '''"""Un style d'essai."""
from . import Piece

FONT, COLOR, ACCENT, POSITION = ("InstrumentSerif-Regular.ttf",), "#FFFFFF", "#FF0000", 0.5


def draw(scene):
    yield Piece(" ".join(word.text for word in scene.words), 540, scene.top(50) + 25, 50, scene.start, scene.end, scene.color)
'''
LINE = re.compile(r"Dialogue: \d+,([\d:.]+),([\d:.]+),.*?\\(?:pos\(|move\([-\d.]+,[-\d.]+,)([-\d.]+),([-\d.]+)(?:,0,\d+)?\)\\fn([^\\]+)\\fs([\d.]+)\\1c&H(\w+)&.*?\}(.*)")


def seconds(text):
    hours, minutes, rest = text.split(":")
    return int(hours) * 3600 + int(minutes) * 60 + float(rest)


def lines(clip):
    """What the subtitle files show: start, end, x, y, size, colour and text. Letters that invert the picture have their own file."""
    with tempfile.TemporaryDirectory() as folder:
        files = prepare(clip, Path(folder), "x")[1]
        text = "\n".join(file.read_text(encoding="utf-8") for file in files if file.is_file())
    found = [(seconds(a), seconds(b), float(x), float(y), float(size), color, said, name)
             for a, b, x, y, name, size, color, said in LINE.findall(text)]
    return [line for line in found if line[5] != "000000"]  # Without the shadows.


def captioned(style="escalier", **settings):
    return montage(node("captions.animated", style=style, **settings))


def fonts_of(style):
    """The fonts of a style: its constants that are lists of files."""
    return [drawing.font(value) for value in vars(style).values()
            if isinstance(value, tuple) and value and all(str(item).endswith((".ttf", ".otf")) for item in value)]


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
            fonts = {item.name: item for item in fonts_of(style)}
            for layout in ("full", "square"):
                for settings in ({}, {"size": 2.0, "strong": [word["id"] for word in WORDS]}, {"position": 0.05, "strong": ["w3"]},
                                 {"position": 0.95, "strong": ["w1", "w4"]}):
                    with self.subTest(style=name, layout=layout, settings=settings):
                        shown, (width, height) = lines(captioned(name, layout=layout, **settings)), canvas(layout)
                        for start, end, x, y, size, _, text, name_ in shown:
                            font = fonts[name_]
                            letters = size / font.ratio
                            half = font.width(text, letters) / 2
                            self.assertTrue(0 <= x - half and x + half <= width, text)
                            top, bottom = font.ink(text, letters)
                            self.assertTrue(0 <= y + top and y + bottom <= height, text)
                            self.assertTrue(0 <= start < end <= 6.0)
                        for word in WORDS:
                            if 1.0 <= word["start"] < 7.0:
                                said = word["start"] - 1.0
                                near = [line[6].casefold() for line in shown if line[0] <= said + 0.02 and said < line[1]]
                                self.assertIn(word["text"].casefold().strip(",;:"), [text.strip(",;:") for text in near])

    def test_the_composed_styles_keep_their_scenes(self):
        with tempfile.TemporaryDirectory() as folder:
            for name, effects in (("motion", {"captions.ass"}), ("kinetic", {"captions.ass"}), ("spatial", {"captions.ass"}),
                                  ("editorial", {"captions.ass", "captions.difference"})):
                with self.subTest(style=name):
                    ready, _ = prepare(captioned(name), Path(folder), name)
                    self.assertEqual({item.type for item in ready.nodes if item.type.startswith("captions.")}, effects)
        piled = lines(captioned("kinetic"))
        self.assertEqual({line[7] for line in piled}, {"SFProDisplay-Bold", "Yellowtail Regular"})
        self.assertGreater(max(sum(other[0] <= line[0] < other[1] for other in piled) for line in piled), 2)  # The words stay and pile up.
        sizes = [line[4] for line in lines(captioned("motion", strong=["w3"]))]
        self.assertGreater(max(sizes) / min(sizes), 2)
        self.assertEqual({line[6] for line in lines(captioned("motion"))}, {line[6].lower() for line in lines(captioned("motion"))})

    def test_kinetic_pairs_small_words(self):
        from tools.caption_styles import Word, kinetic

        def written(text, strong=()):
            words = [Word(f"w{rank}", said, rank * 0.3, rank * 0.3 + 0.25, rank in strong) for rank, said in enumerate(text.split())]
            return [[" ".join(word.text for word in line) for line in kinetic._best(scene.words, 3, kinetic._line)]
                    for scene in kinetic.plan(words)], [word.text for scene in kinetic.plan(words) for word in scene.words if word.look["brush"]]

        for text, lines_, brush in (("I got pay me double.", ["I got", "pay me", "double."], ["double."]),
                                    ("He goes listen", ["He goes", "listen"], ["listen"]),
                                    ("the guy absolutely smashed", ["the guy", "absolutely", "smashed"], ["absolutely"]),
                                    ("Dude, freaking move.", ["Dude,", "freaking move."], ["freaking"])):
            with self.subTest(text=text):
                self.assertEqual(written(text), ([lines_], brush))
        said = "so they sent me into the office and I got to see that we are on the way to play GTA 6 with all of the guys we met"
        scenes, brush = written(said)
        self.assertEqual(" ".join(line for scene in scenes for line in scene), said)
        self.assertFalse(any(line.startswith("6") for scene in scenes for line in scene))
        for scene in scenes:
            self.assertLessEqual(len(scene), 4)
            alone = [len(line) <= 4 and " " not in line and line not in brush for line in scene]
            self.assertFalse(any(one and other for one, other in zip(alone, alone[1:])), scene)  # Never small words one under the other.
        self.assertEqual(written("they love me and you", strong=(3,))[1], ["and"])  # The author decides.

    def test_duo_shows_two_words_and_a_long_one_alone(self):
        from tools.caption_styles import Word, duo

        def shown(text, pause=None):
            words = [Word(f"w{rank}", said, rank * 0.3 + (1.0 if pause and rank >= pause else 0), rank * 0.3 + 0.25 + (1.0 if pause and rank >= pause else 0))
                     for rank, said in enumerate(text.split())]
            return [" ".join(word.text for word in group.words) for group in duo.plan(words)]

        for text, expected in (("We're gonna cross the street.", ["We're gonna", "cross the", "street."]),
                               ("Is he following me?", ["Is he", "following", "me?"]),
                               ("I play GTA 6 now", ["I play", "GTA 6", "now"]),
                               ("Oh no. He won", ["Oh no.", "He won"])):
            with self.subTest(text=text):
                self.assertEqual(shown(text), expected)
        self.assertEqual(shown("go now", pause=1), ["go", "now"])
        self.assertEqual(shown(""), [])
        found = lines(captioned("duo", position=0.54))
        self.assertEqual(len({line[3] for line in found}), 1)  # Always on one line, at the same height.
        self.assertLessEqual(max(sum(other[0] <= line[0] < other[1] for other in found) for line in found), 2)

    def test_editorial_opens_without_a_key_word(self):
        words = [dict(id=f"w{i}", text=text, start=0.2 + i * 0.4, end=0.5 + i * 0.4) for i, text in enumerate("so it is what you want".split())]
        with tempfile.TemporaryDirectory() as folder:
            file = prepare(Montage("s.mp4", 0.0, 4.0, (node("frame.blur"), node("captions.animated", style="editorial")), words=words), Path(folder), "x")[1][0]
            self.assertIn("so", file.read_text(encoding="utf-8").split("[Events]")[1].lower())

    def test_a_name_that_is_not_a_style_is_refused(self):
        with tempfile.TemporaryDirectory() as folder:
            source, words = Path(folder, "source.mp4"), Path(folder, "words.json")
            source.touch()
            words.write_text(json.dumps({"segments": [{"words": [{"word": "Look", "start": 0.2, "end": 0.6}, {"word": "here.", "start": 0.7, "end": 1.0}]}]}), encoding="utf-8")

            def chosen(name, **options):
                with (patch.object(cutter, "get_video_metadata", return_value={"width": 1080, "height": 1920, "fps": 30, "duration": 9.0}),
                      patch.object(cutter, "complete", side_effect=lambda montage: montage), patch.object(cutter, "render") as render, redirect_stdout(io.StringIO())):
                    cutter.cut_and_reframe(source, 0.0, 2.0, mode="blur", sub_template=name, output_path=Path(folder, "clip.mp4"),
                                           snap_boundaries=False, transcript_path=words, **options)
                return [item.style for item in render.call_args.args[0].nodes if item.type == "captions.animated"]

            for name in caption_styles.names():
                self.assertEqual(chosen(name), [name])
            self.assertEqual((chosen("none"), chosen("kinetic", caption_choices={"size": 1.1})), ([], ["kinetic"]))
            for old in ("simple", "karaoke", "gadzhi_yellow", "editorial_cinema"):
                with self.subTest(old=old), self.assertRaisesRegex(ValueError, "cinema, duo, editorial"):
                    chosen(old)

    def test_a_campaign_with_an_old_style_is_refused_before_any_work(self):
        from tools.campaign import load_campaign_profile

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "profile.json")
            for style in ("duo", "none"):
                file.write_text(json.dumps({"name": "Essai", "sub_template": style}), encoding="utf-8")
                self.assertEqual(load_campaign_profile(str(file))["sub_template"], style)
            file.write_text(json.dumps({"name": "Essai", "sub_template": "simple"}), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "cinema, duo, editorial"):
                load_campaign_profile(str(file))

    def test_the_pictures_of_a_card_end_with_the_clip(self):
        from tools.decide.picture import _pictures

        with tempfile.TemporaryDirectory() as folder:
            source = Path(folder, "source.mp4")
            run_ffmpeg(["-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=320x180:r=10:d=1", "-c:v", "libx264", "-preset", "ultrafast", str(source)])
            pictures, _ = _pictures(Montage(str(source), 0.0, 1.0, (node("frame.card", crop_size=180), node("captions.animated", style="duo", layout="card"))))
        self.assertEqual(len(pictures), 2)

    def test_spatial_starts_again_after_a_silence(self):
        from tools.caption_styles._spatial import scenes

        words = [{"word": text, "start": start, "end": start + 0.18} for text, start in (("Une", 0), ("idée.", 0.25), ("Encore", 1.8), ("une", 2.05))]
        self.assertEqual([len(scene["words"]) for scene in scenes(words)], [2, 2])

    def test_colours_are_those_of_the_video(self):
        with tempfile.TemporaryDirectory() as folder:
            file = prepare(captioned("editorial"), Path(folder), "x")[1][0]
            self.assertIn("YCbCr Matrix: TV.709", file.read_text(encoding="utf-8"))

    def test_choices_of_the_author(self):
        shown = lines(captioned(strong=["w3"], accent="#FF8000", color="#112233"))
        accents = [line for line in shown if line[5] == "0080FF"]
        self.assertEqual([line[6] for line in accents], [WORDS[3]["text"]])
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
        before, after = ({line[6]: line[0] for line in lines(item)} for item in (clip, later))
        self.assertAlmostEqual(before[WORDS[3]["text"]] - after[WORDS[3]["text"]], 0.5, places=2)
        result = correct(clip, [{"action": "set-word", "word": "w3", "text": "Corrected"}])
        self.assertEqual(result.warnings, ())
        self.assertIn("Corrected", [line[6] for line in lines(result.montage)])
        gone = captioned(strong=["w0"]).recut(4.0, 3.0).montage  # The strong word leaves, the captions stay.
        self.assertTrue(lines(gone))

    def test_the_font_is_the_one_that_was_measured(self):
        for name in caption_styles.names():
            with self.subTest(style=name), tempfile.TemporaryDirectory() as folder:
                ready, _ = prepare(captioned(name, strong=["w3"]), Path(folder), "x")
                graph = ready.graph()
                filters = ",".join(re.findall(r"ass='.*?':fontsdir='.*?'", graph.picture_text))
                _, log = run_ffmpeg(["-f", "lavfi", "-i", "color=s=270x480:d=6:r=10", "-vf", filters, "-f", "null", "-"])
                style = __import__(f"tools.caption_styles.{name}", fromlist=["FONT"])
                used = dict(re.findall(r"fontselect: \((.*?), \d+, \d+\) -> ([^,]+)", log))
                self.assertLessEqual({item.name for item in fonts_of(style)}, set(used))
                for asked, found in used.items():
                    first = re.sub(r"\W", "", asked).lower()[:6]
                    self.assertTrue(re.sub(r"\W", "", found).lower().startswith(first), (asked, found))


if __name__ == "__main__":
    unittest.main()
