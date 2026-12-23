"""Moving a cut moves what follows a word, and an author gets the exact list of effects. No video is rendered."""
import contextlib
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import render_commands as commands
from tools import cutter, render, shorty3_mcp
from tools.bleeper import BLEEP_SOUND_REGISTRY
from tools.clip_files import TEMPLATES, prepare
from tools.decide.words import nearest
from tools.editorial_plan import COMPOSED_CAPTION_STYLES
from tools.engine import capabilities
from tools.engine.capabilities import known, node
from tools.engine.catalogue import EXAMPLE, catalogue
from tools.engine.errors import CODES, EngineError
from tools.engine.montage import Montage
from tests.test_montage import CASES, EFFECT

WORDS = tuple({"id": f"w{i}", "text": text, "start": start, "end": end} for i, (text, start, end) in enumerate(commands.WORDS))


def montage(*nodes, start=1.0, duration=6.0, **settings):
    return Montage("source.mp4", start, duration, (node("frame.blur"), *nodes),
                   **{"words": WORDS, "language": "en", "known": (0.0, 8.0), **settings})


def seen(cut):
    """Effects of a cut, by name, with times in seconds of the clip."""
    return {item.type: item for item in cut.placed().nodes}


class Recut(unittest.TestCase):
    def refused(self, code, action, *arguments, **settings):
        with self.assertRaises(EngineError) as caught:
            action(*arguments, **settings)
        self.assertEqual(caught.exception.code, code)
        self.assertIn(code, CODES)
        return caught.exception.details

    def test_an_effect_follows_its_word(self):
        clip = montage(node("audio.money", times=[{"word": "w6"}]), node("audio.bleep", words=["w2"]),
                       node("overlay.title", file="t.png", end=2.0),
                       node("overlay.end_card", file="c.png", start={"from": "end", "offset": -3}))
        for start, duration in ((1.0, 6.0), (0.0, 6.0), (0.5, 7.0), (1.7, 4.0)):
            with self.subTest(start=start):
                effects = seen(clip.recut(start, duration).montage)
                self.assertAlmostEqual(effects["audio.money"].times[0] + start, 3.30)
                self.assertAlmostEqual(effects["audio.bleep"].intervals[0][0] + start, 1.72)
                self.assertAlmostEqual(effects["audio.bleep"].intervals[0][1] + start, 2.23)
                self.assertEqual(effects["overlay.title"].end, 2.0)
                self.assertEqual(effects["overlay.end_card"].start, duration - 3)

    def test_what_followed_a_removed_word_is_listed_and_can_come_back(self):
        cue = dict(file="pop.wav", times=[{"word": "w6", "offset": 0.1}, 0.5], length=0.3, gain=-12)
        clip = montage(node("audio.money", times=[{"word": "w6"}]), node("audio.accents", cues=[cue]),
                       node("audio.bleep", words=["w2", "w9"]))
        cut, lost = clip.recut(4.1, 2.0)
        self.assertEqual([(item["effect"], item["word"], item["text"]) for item in lost],
                         [("audio.money", "w6", "$5000"), ("audio.accents", "w6", "$5000"), ("audio.bleep", "w2", "fucking")])
        effects = seen(cut)
        self.assertNotIn("audio.money", effects)
        self.assertEqual(effects["audio.accents"].cues[0]["times"], (0.5,))
        self.assertEqual(len(effects["audio.bleep"].intervals), 1)
        self.assertEqual(cut.recut(1.0, 6.0), (clip, ()))

    def test_refusals(self):
        clip = montage(known=(1.0, 7.0))
        self.assertEqual(self.refused("not_analysed", clip.recut, 0.5, 6.0)["allowed"], [1.0, 7.0])
        self.refused("not_analysed", clip.recut, 2.0, 5.5)
        for start, duration in ((1.0, 0.0), (-1.0, 2.0), (float("nan"), 2.0), ("1", 2.0)):
            self.refused("invalid_cut", clip.recut, start, duration)
        self.assertEqual(self.refused("unknown_word", montage, node("audio.bleep", words=["w99"]))["word"], "w99")

    def test_wrong_settings_name_what_is_permitted(self):
        self.assertIn("audio.bleep", self.refused("unknown_effect", node, "audio.blip")["allowed"])
        self.assertEqual(self.refused("unknown_setting", node, "image.exposure", stop=1)["allowed"], ["stops"])
        self.assertEqual(self.refused("missing_setting", node, "image.exposure")["setting"], "stops")
        details = self.refused("invalid_setting", node, "audio.bleep", sound="quack")
        self.assertEqual((details["effect"], details["setting"]), ("audio.bleep", "sound"))
        self.assertEqual(details["allowed"]["choices"], ["duck", "coin", "bell", "sine"])
        for name, settings in (("image.exposure", dict(stops=9)), ("image.exposure", dict(stops="1")),
                               ("overlay.title", dict(file="t.png", end={"word": "w1", "side": "end"})),
                               ("overlay.title", dict(file="t.png", end={"offset": 2})),
                               ("audio.accents", dict(cues=[dict(file="a.wav")])), ("audio.money", dict(times=[])),
                               ("captions.ass", dict(files=[])), ("overlay.logo", dict(file="l.png", margin_x="0:0[a];movie=x")), ("captions.written", dict(corrected=[1])),
                               ("captions.drawn", dict(style="kinetic", plan={"foo": 1})),
                               ("captions.drawn", dict(style="kinetic", plan={"scenes": [dict(start=0)]})),
                               ("overlay.end_card", dict(file="c.png", start=1, crop=[0.5, 0])),
                               ("frame.shots", dict(shots=[], source_size=(640, 360))), ("frame.crop", dict(width=2.5, height=4, x=0)),
                               ("frame.shots", dict(shots=[dict(start=0, end=1, frame="focus")], source_size=(640, 360)))):
            with self.subTest(name=name, settings=settings):
                self.refused("invalid_setting", node, name, **settings)
        file = Path("unused.ass")
        self.assertIn("simple", self.refused("invalid_setting", prepare, montage(node("captions.written", template="kinetic")),
                                             file.parent, "x")["allowed"])

    def test_wrong_montages(self):
        for change in ({"nodes": []}, {"nodes": [{"type": "audio.fades"}]}, {"nodes": "x"}, {"start": None}, {"words": [{"id": "a"}]},
                       {"words": EXAMPLE["words"] * 2},
                       {"speed": 2}, {"nodes": [{"type": "frame.blur"}, {"type": "captions.drawn", "style": "kinetic"}]},
                       {"captions": {"type": "captions.written"}}, {"nodes": ["frame.blur"]}):
            with self.subTest(change=change):
                self.refused("invalid_montage", Montage.from_json, json.dumps({**EXAMPLE, **change}))
        self.refused("invalid_montage", Montage.from_json, "{")

    def test_what_was_seen_in_the_source_slides(self):
        track = [[0.0, 0.3], [2.5, 0.7]]
        shots = node("frame.shots", source_size=(640, 360), fps=25, shots=[
            dict(start=0, end=3, frame="focus", x=0.3, track=track), dict(start=3, end=6, frame="wide")])
        clip = Montage("source.mp4", 1.0, 6.0, (shots,), known=(1.0, 7.0))
        placed = clip.recut(2.0, 3.0).montage.placed().nodes[0].shots
        self.assertEqual([(shot["start"], shot["end"]) for shot in placed], [(0.0, 2.0), (2.0, 3.0)])
        self.assertEqual(placed[0]["track"], ((-1.0, 0.3), (1.5, 0.7)))
        self.assertEqual(len(clip.recut(4.5, 1.0).montage.placed().nodes[0].shots), 1)
        crop = Montage("s.mp4", 1.0, 6.0, (node("frame.crop", width=200, height=360, x=[(0, 2, 40), (2, 6, 40, 240)]),))
        self.assertIn("if(lt(t,-1.0),40,(40+(200)*(t+1.000)/4.000))", crop.recut(4.0, 2.0).montage.graph().text)

    def test_captions_are_written_again_from_the_words(self):
        with tempfile.TemporaryDirectory() as folder:
            for start, first in ((1.0, "0:00:00.10"), (0.5, "0:00:00.60")):
                cut = montage(node("captions.written", template="simple")).recut(start, 5.0).montage
                _, files = prepare(cut, Path(folder), "x")
                lines = [line for line in files[0].read_text(encoding="utf-8").splitlines() if line.startswith("Dialogue")]
                self.assertEqual(lines[0].split(",")[1], first)
                self.assertIn("honestly", lines[0].lower())

    def test_scenes_written_by_an_author_follow_the_cut(self):
        def word(text, start, end):
            return dict(text=text, start=start, end=end)

        plan = {"scenes": [
            dict(type="kinetic_stack", start=0.0, end=1.0, lines=[dict(words=[word("un", 0.0, 0.5)]), dict(words=[word("deux", 0.5, 1.0)])]),
            dict(type="zigzag", start=1.0, end=2.0, hero=word("trois", 1.0, 1.5), amorce=[], resolution=dict(words=[word("quatre", 1.5, 2.0)]))]}
        clip = montage(captions=node("captions.drawn", style="kinetic", plan=plan))
        first, second = clip.recut(1.5, 5.0).montage.placed().captions.plan["scenes"]
        self.assertEqual((first["start"], first["end"], len(first["lines"])), (0.0, 0.5, 1))
        self.assertEqual((second["hero"]["start"], second["resolution"]["words"][0]["end"]), (0.5, 1.5))
        self.assertEqual(len(clip.recut(2.6, 4.0).montage.placed().captions.plan["scenes"]) if
                         clip.recut(2.6, 4.0).montage.placed().captions else 0, 0)

    def test_a_sound_is_never_anchored_outside_the_cut(self):
        words = [dict(id="w0", start=1.2), dict(id="w1", start=7.1)]
        self.assertEqual(nearest(words, 1.0, 7.0, 5.4), {"word": "w0", "offset": 5.2})
        self.assertEqual(nearest(words[1:], 1.0, 7.0, 5.4), 5.4)
        self.assertEqual(nearest(words, 1.0, 7.0, 0.0), 0.0)

    def test_a_title_that_ended_before_the_cut_is_left_out(self):
        clip = montage(node("overlay.title", file="t.png", end={"word": "w3"}))
        self.assertIn("enable='between(t,0,1.20)'", clip.graph().text)
        self.assertNotIn("overlay.title", seen(clip.recut(2.3, 3.0).montage))
        self.assertNotIn("overlay.title", seen(montage(node("overlay.title", file="t.png", end=0))))

    def test_the_limits_of_a_cut_depend_on_what_was_read(self):
        made = []
        with tempfile.TemporaryDirectory() as folder, patch.object(cutter, "render", lambda clip, *_: made.append(clip)):
            inputs = Path(folder).resolve()
            commands.make_inputs(inputs)
            for options, known_part in ((dict(mode="blur", enable_subtitles=False, source_caption_policy="complement"), (0.0, 300.0)),
                                        (dict(mode="blur"), (40.0, 66.0)), (dict(mode="full"), (50.0, 56.0)),
                                        (dict(mode="blur", source_caption_policy="complement"), (50.0, 56.0))):
                with (self.subTest(options=options), patch.dict(commands.CASES, {"limits": dict(_clip=(50.0, 56.0), **options)}),
                      patch("tools.cutter.get_video_metadata", return_value=dict(width=640, height=360, fps=25, duration=300.0))):
                    commands.trace("limits", inputs)
                    self.assertEqual(made.pop().known, known_part)

    def test_files_never_mix_and_never_stay(self):
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            twice = montage(node("captions.written"), node("captions.written", template="karaoke", corrected=[]))
            ready, _ = prepare(twice, folder, "x")
            first, second = (Path(item.files[0]).read_text(encoding="utf-8") for item in ready.nodes[1:])
            self.assertIn("Dialogue", first)
            self.assertNotIn("Dialogue", second)  # An empty correction means that nothing is written.
        with tempfile.TemporaryDirectory() as name:
            failing = montage(node("captions.written"), node("audio.bleep", words=["w2"]))
            with patch("tools.clip_files.bleep_files", side_effect=OSError("disk")), self.assertRaises(OSError):
                prepare(failing, Path(name), "x")
            self.assertEqual(list(Path(name).iterdir()), [])

    def test_the_corners_of_a_card_under_shots_are_drawn(self):
        shots = node("frame.shots", source_size=(640, 360), base=node("frame.card", crop_size=360),
                     shots=[dict(start=0, end=1, frame="wide")])
        with tempfile.TemporaryDirectory() as folder:
            self.assertIn("alphamerge", prepare(Montage("s.mp4", 0, 2, (shots,)), Path(folder), "x")[0].graph().text)

    def test_going_back_asks_ffmpeg_for_the_same_clip(self):
        real, moved = render.render, []

        def there_and_back(clip, *arguments):
            (low, high), start, duration = clip.known, clip.start, clip.duration
            away = clip.recut(start + duration / 4, duration / 2).montage
            away = away.recut(low, min(high - low, duration)).montage
            moved.append(away.start != start)
            back = away.recut(start, duration).montage
            self.assertEqual(back, clip)
            real(back, *arguments)

        reference = json.loads(commands.REFERENCE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder, patch.object(cutter, "render", there_and_back):
            commands.make_inputs(Path(folder).resolve())
            for case in CASES:
                with self.subTest(case=case):
                    self.assertEqual(commands.trace(case, Path(folder).resolve()), reference[case])
        self.assertTrue(any(moved))


class Catalogue(unittest.TestCase):
    def test_every_effect_is_described_from_its_code(self):
        found = {item["type"]: item for item in catalogue()["effects"]}
        self.assertEqual(set(found), set(known()))
        for name, item in found.items():
            with self.subTest(effect=name):
                self.assertTrue(item["description"])
                for setting in item["settings"].values():
                    self.assertIn("type", setting)
                    self.assertTrue(("default" in setting) != bool(setting.get("required")))
        self.assertNotIn("files", found["audio.bleep"]["settings"])  # Written by the renderer.
        json.dumps(catalogue())

    def test_defaults_and_example_are_accepted(self):
        for effect in catalogue()["effects"]:
            if not any(setting.get("required") for setting in effect["settings"].values()):
                settings = {key: setting["default"] for key, setting in effect["settings"].items()}
                node(effect["type"], **{**settings, **({"text": "Title"} if effect["type"] == "overlay.title" else {})})
        example = Montage.from_json(json.dumps(EXAMPLE))
        with tempfile.TemporaryDirectory() as folder:
            self.assertIn("between(t,0.520,1.080)", prepare(example, Path(folder), "x")[0].graph().text)

    def test_campaign_sizes_may_be_text(self):
        from tools.decide import dressing

        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder, "logo.png")
            file.touch()
            logo, = dressing.logo(file, dict(scale_width="150", margin_x="W/10", position="top_right"))
            card, = dressing.end_card(dict(file=file, vertical_crop=["0.1", "0.8", "1"], scale_width=-1), 6.0)
        self.assertEqual((logo.width, logo.margin_x, card.crop, card.width), ("150", "W/10", (0.1, 0.8), -1))

    def test_lists_shared_with_the_tools_are_the_same(self):
        found = {item["type"]: item["settings"] for item in catalogue()["effects"]}
        self.assertEqual(found["audio.bleep"]["sound"]["choices"], list(BLEEP_SOUND_REGISTRY))
        self.assertEqual(set(found["captions.drawn"]["style"]["choices"]), COMPOSED_CAPTION_STYLES)

    def test_a_new_file_is_enough_to_be_listed(self):
        known()  # Load the others first: the patch below puts the list back as it was.
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "image_listed.py").write_text(
                EFFECT.replace("image.trial", "image.listed").replace("class Trial:", 'class Trial:\n    """Darken the corners."""'),
                encoding="utf-8")
            with (patch.object(capabilities, "__path__", [*capabilities.__path__, folder]), patch.dict(capabilities._TYPES)):
                found = next(item for item in catalogue()["effects"] if item["type"] == "image.listed")
        self.assertEqual(found, {"type": "image.listed", "description": "Darken the corners.",
                                 "settings": {"angle": {"type": "number", "default": 0.5}}})

    def test_the_command_and_the_mcp_tool_give_the_same_list(self):
        from tools.cli import build_parser

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            args = build_parser().parse_args(["effects", "--json"])
            args.func(args)
        listed = json.loads(output.getvalue())
        self.assertEqual(json.loads(shorty3_mcp.call("effects", {})["content"][0]["text"]), listed)
        written = next(item for item in listed["effects"] if item["type"] == "captions.written")
        self.assertEqual(written["settings"]["template"]["choices"], TEMPLATES)
        self.assertIn("effects", [tool["name"] for tool in shorty3_mcp.tools_list()])
        refused = shorty3_mcp.call("effects", {"name": "audio.blip"})
        self.assertTrue(refused["isError"])
        self.assertEqual(json.loads(refused["content"][0]["text"])["error"]["code"], "unknown_effect")


if __name__ == "__main__":
    unittest.main()
