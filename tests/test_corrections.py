"""Corrections of a clip that is already rendered. Nothing is rendered here, see test_clip_versions."""
import json
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tests.test_recut import WORDS, montage
from tools import manifest, mcp_server
from tools.clip_files import prepare
from tools.decide import widen as widening
from tools.engine.capabilities import node, thaw
from tools.engine.corrections import ACTIONS, correct, named, settings_of
from tools.engine.errors import CODES, EngineError
from tools.engine.montage import Montage

SOURCE = {"width": 1920, "height": 1080, "duration": 60.0, "fps": 25}
CHOICES = dict(mode="full", is_podcast=False, duo_mode="split", square_bg="blur", framing_focus=None, preserve_illustrations=False,
               source_captions=False, bleep=True, bleep_sound="duck", money_sfx=True)


def clip(**settings):
    return montage(node("overlay.title", text="Old title", layout="blur", end=2.0),
                   node("captions.written", layout="blur"), node("audio.bleep", words=["w2", "w9"]), node("audio.loudness"), **settings)


def edit(action, **fields):
    return {"action": action, **fields}


class Refusing(unittest.TestCase):
    def refused(self, code, call, *args, **options):
        with self.assertRaises(EngineError) as caught:
            call(*args, **options)
        self.assertEqual(caught.exception.code, code)
        self.assertIn(code, CODES)
        json.dumps(caught.exception.to_dict())
        return caught.exception


class Corrections(Refusing):
    def test_title(self):
        before = clip()
        after = correct(before, [edit("set-title", text="New title")])
        self.assertEqual(settings_of(named(after.montage)["overlay.title"]), {"text": "New title", "layout": "blur", "end": 2.0})
        self.assertEqual(before.nodes[1].text, "Old title")
        self.assertEqual([item for item in after.montage.nodes if item.type != "overlay.title"],
                         [item for item in before.nodes if item.type != "overlay.title"])
        self.assertEqual(after.moments, (1.0,))

    def test_word(self):
        found = correct(clip(), [edit("set-word", word="w0", text="Frankly")])
        self.assertEqual(found.montage.words[0]["text"], "Frankly")
        self.assertEqual(found.moments, (0.3,))
        with tempfile.TemporaryDirectory() as folder:
            _, files = prepare(found.montage, Path(folder), "x")
            written = next(file for file in files if file.suffix == ".ass" and file.is_file()).read_text(encoding="utf-8").lower()
        self.assertIn("frankly", written)
        two = correct(clip(), [edit("set-word", word="w0", text="a\nDialogue: b")]).montage
        self.assertEqual(two.words[0]["text"], "a Dialogue: b")
        self.assertNotIn("honestly", written)

    def test_word_that_was_written_apart_or_is_muted(self):
        apart = montage(node("captions.written", corrected=thaw(WORDS[:4])), node("audio.bleep", words=["w2"]))
        found = correct(apart, [edit("set-word", word="w2", text="ducking")])
        self.assertEqual(found.montage.nodes[1].corrected[2]["text"], "ducking")
        self.assertIn("audio.bleep", found.warnings[0])
        self.assertIn("no captions", correct(montage(), [edit("set-word", word="w0", text="x")]).warnings[0])

    def test_word_of_drawn_captions(self):
        for name in ("editorial", "kinetic", "motion"):
            plan = json.loads(Path(f"tests/references/plan_{name}.json").read_text(encoding="utf-8"))
            drawn = montage(captions=node("captions.drawn", style=name, plan=plan))
            text = json.dumps(thaw(correct(drawn, [edit("set-word", word="w0", text="Frankly")]).montage.captions.plan)).lower()
            with self.subTest(style=name):
                self.assertIn("frankly", text)
                self.assertNotIn("honestly", text)
        self.refused("invalid_edit", correct, drawn, [edit("set-word", word="w13", text="less")])

    def test_effect_set_added_and_removed(self):
        found = correct(clip(), [
            edit("set-effect", effect="audio.bleep", settings={"sound": "sine"}),
            edit("add-effect", effect={"type": "image.exposure", "stops": 0.2}),
            edit("add-effect", effect={"type": "audio.accents", "cues": []}),
            edit("remove-effect", effect="audio.loudness"),
        ]).montage
        self.assertEqual([item.type for item in found.nodes], [
            "frame.blur", "image.exposure", "overlay.title", "captions.written", "audio.bleep", "audio.accents"])
        self.assertEqual((found.nodes[4].sound, found.nodes[4].words), ("sine", ("w2", "w9")))
        back = correct(found, [edit("set-effect", effect="audio.bleep", settings={"sound": None})]).montage
        self.assertEqual(back.nodes[4].sound, "duck")

    def test_a_replaced_sound_keeps_the_effects_on_it(self):
        found = correct(clip(), [edit("add-effect", effect={"type": "audio.replace", "file": "mix.wav"})]).montage
        self.assertEqual([item.type for item in found.nodes][-3:], ["audio.replace", "audio.bleep", "audio.loudness"])

    def test_effects_of_the_same_kind_have_their_own_name(self):
        twice = montage(node("image.filter", text="hue=s=0"), node("image.filter", text="negate"))
        self.assertEqual(list(named(twice)), ["frame.blur", "image.filter", "image.filter#2"])
        left = correct(twice, [edit("remove-effect", effect="image.filter#2")]).montage
        self.assertEqual([item.text for item in left.nodes[1:]], ["hue=s=0"])

    def test_cut(self):
        found = correct(clip(), [edit("move-cut", start=2.5)])
        self.assertEqual((found.montage.start, found.montage.end), (2.5, 7.0))
        self.assertEqual([item["word"] for item in found.lost], ["w2"])
        self.assertEqual(found.moments, (0.0, 4.4))
        self.assertEqual(correct(found.montage, [edit("move-cut", start=1.0, end=7.0)]).montage.to_json(), clip().to_json())

    def test_refusals(self):
        for code, wrong in (
                ("invalid_edit", []), ("invalid_edit", {}), ("unknown_action", [edit(["x"])]), ("unknown_action", [edit({})]),
                ("unknown_setting", [edit("set-effect", effect="audio.bleep", settings={"name": "x"})]),
                ("unknown_setting", [edit("add-effect", effect={"type": "image.sharpen", "name": "x"})]),
                ("invalid_setting", [edit("add-effect", effect={"type": "image.exposure", "stops": 10 ** 400})]),
                ("invalid_cut", [edit("move-cut", end=10 ** 400)]), ("invalid_edit", [edit("set-word", word="w0", text="{\\p1}")]),
                ("invalid_setting", [edit("add-effect", effect={"type": "captions.drawn", "style": "kinetic", "plan": {"scenes": [
                    {"start": 0, "end": 1, "lines": [{"words": [{"text": "a", "start": "0", "end": 1}]}]}]}})]), ("unknown_action", ["set-title"]), ("unknown_action", [edit("zoom")]),
                ("invalid_edit", [edit("set-title")]), ("invalid_edit", [edit("set-title", text="a", size=2)]),
                ("invalid_setting", [edit("set-title", text=" ")]), ("invalid_edit", [edit("set-title", text="Old title")]),
                ("unknown_word", [edit("set-word", word="w99", text="a")]), ("invalid_edit", [edit("set-word", word="w0", text="")]),
                ("no_effect", [edit("set-effect", effect="image.sharpen", settings={"amount": 1})]),
                ("unknown_setting", [edit("set-effect", effect="audio.bleep", settings={"volume": 1})]),
                ("invalid_edit", [edit("set-effect", effect="audio.bleep", settings={})]),
                ("invalid_setting", [edit("set-effect", effect="audio.bleep", settings={"sound": "horn"})]),
                ("unknown_word", [edit("set-effect", effect="audio.bleep", settings={"words": ["w99"]})]),
                ("unknown_effect", [edit("add-effect", effect={"type": "image.glow"})]),
                ("invalid_setting", [edit("add-effect", effect={"type": "overlay.title"})]),
                ("invalid_edit", [edit("add-effect", effect={"type": "frame.blur"})]),
                ("invalid_setting", [edit("add-effect", effect={"type": "frame.duo", "top": [1200, 0, 640, 720], "bottom": [0, 0, 640, 720],
                                                                "source_size": [1280, 720]})]),
                ("invalid_edit", [edit("remove-effect", effect="frame.blur")]), ("invalid_edit", [edit("move-cut")]),
                ("invalid_cut", [edit("move-cut", start="2")]), ("invalid_cut", [edit("move-cut", end=0.5)]),
                ("not_analysed", [edit("move-cut", end=9.0)])):
            with self.subTest(wrong=wrong):
                self.refused(code, correct, clip(), wrong)
        self.assertEqual(self.refused("no_effect", correct, montage(), [edit("set-title", text="a")]).details["edit"], 1)
        late = self.refused("unknown_action", correct, clip(), [edit("set-title", text="a"), edit("zoom")])
        self.assertEqual(late.details["edit"], 2)


class Widening(Refusing):
    """A longer cut only analyses the piece that it adds."""

    def widen(self, before, start, end, choose=None, **choices):
        looked = []

        def fake(source, first, last, *_, **__):
            looked.append((first, last))
            return choose(last - first), "looked"

        with patch.object(widening, "get_video_metadata", lambda _: SOURCE), patch.object(widening.framing, "choose", fake):
            after, kept, warnings = widening.widen(before, start, end, {**CHOICES, **choices})
        return after.recut(start, end - start).montage, looked, warnings, kept

    def crop(self, x):
        return node("frame.crop", width=606, height=1080, x=x)

    def test_a_fixed_framing_becomes_two_shots(self):
        before = Montage("s.mp4", 10.0, 5.0, (self.crop(100),), known=(10.0, 15.0))
        after, looked, warnings, _ = self.widen(before, 10.0, 18.0, lambda length: self.crop([(0, 1, 300), (1, length, 300, 500)]))
        self.assertEqual((looked, warnings, after.known), ([(15.0, 18.0)], [], (10.0, 18.0)))
        self.assertEqual(after.nodes[0].x, ((0.0, 5.0, 100), (5.0, 6.0, 300), (6.0, 8.0, 300, 500)))
        after, looked, _, _ = self.widen(before, 8.0, 15.0, lambda length: self.crop(300))
        self.assertEqual((looked, after.nodes[0].x), ([(8.0, 10.0)], ((-2.0, 0.0, 300), (0.0, 5.0, 100))))
        self.assertIn("if(lt(t,2.0),300,100)", after.graph().text)

    def test_what_was_chosen_does_not_change(self):
        shots = ((0.0, 2.0, 40), (2.0, 5.0, 40, 240))
        before = Montage("s.mp4", 10.0, 5.0, (self.crop(shots),), known=(10.0, 15.0))
        after, looked, _, _ = self.widen(before, 9.0, 16.0, lambda length: self.crop(300))
        self.assertEqual((looked, after.nodes[0].x), ([(9.0, 10.0), (15.0, 16.0)], ((-1.0, 0.0, 300), *shots, (5.0, 6.0, 300))))
        again, looked, _, _ = self.widen(after, 9.0, 18.0, lambda length: self.crop(500))
        self.assertEqual((looked, again.nodes[0].x[-1]), ([(16.0, 18.0)], (6.0, 8.0, 500)))

    def test_a_tiny_piece_is_analysed_with_what_surrounds_it(self):
        before = Montage("s.mp4", 10.0, 5.0, (self.crop(100),), known=(10.0, 15.0))
        after, looked, _, _ = self.widen(before, 10.0, 15.2, lambda length: self.crop([(0, 0.45, 300), (0.45, 1.0, 500)]))
        self.assertAlmostEqual(looked[0][1] - looked[0][0], 1.0)
        self.assertEqual([shot[2] for shot in after.nodes[0].x], [100, 300, 500])
        self.assertEqual([round(value, 3) for value in after.nodes[0].x[-1][:2]], [5.05, 5.2])

    def test_one_person_then_two(self):
        duo = node("frame.split", size=(850, 756), top=(100, 10), bottom=(900, 12))
        before = Montage("s.mp4", 10.0, 5.0, (self.crop(100),), known=(10.0, 15.0))
        framed = self.widen(before, 10.0, 18.0, lambda length: duo)[0].nodes[0]
        self.assertEqual((framed.type, framed.duo, framed.solo_x), ("frame.solo_duo", ((5.0, 8.0),), ((0.0, 5.0, 100),)))
        self.assertEqual(framed.bottom, (((5.0, 8.0, 900),), ((5.0, 8.0, 12),)))
        before = Montage("s.mp4", 10.0, 5.0, (duo,), known=(10.0, 15.0))
        self.assertEqual(self.widen(before, 9.0, 15.0, lambda length: duo)[0].nodes[0].type, "frame.split")
        self.assertEqual(self.widen(before, 9.0, 15.0, lambda length: self.crop(3))[0].nodes[0].solo_x, ((-1.0, 0.0, 3),))

    def test_both_ends_at_once_keep_each_framing(self):
        duo = node("frame.split", size=(850, 756), top=(100, 10), bottom=(900, 12))
        for middle, spans in ((self.crop(100), ((-2.0, 0.0),)), (duo, ((-2.0, 0.0), (0.0, 5.0)))):
            before = Montage("s.mp4", 10.0, 5.0, (middle,), known=(10.0, 15.0))
            framed = self.widen(before, 8.0, 18.0, lambda length: duo if length == 2 else self.crop(300))[0].nodes[0]
            with self.subTest(middle=middle.type):
                self.assertEqual((framed.duo[0][0], framed.duo[-1][1], framed.solo_x[-1]), (spans[0][0], spans[-1][1], (5.0, 8.0, 300)))

    def test_an_automatic_shot_keeps_its_place(self):
        shots = node("frame.shots", source_size=(1920, 1080), base=self.crop(100), shots=[dict(start=2, end=3, frame="wide")])
        before = Montage("s.mp4", 10.0, 5.0, (shots,), known=(10.0, 15.0))
        with patch("tools.podcast.plan_podcast", return_value={"intervals": [dict(start=0, end=2, frame="wide")]}):
            framed = self.widen(before, 8.0, 17.0)[0].nodes[0]
        self.assertEqual([(shot["start"], shot["end"]) for shot in framed.shots], [(-2.0, 0.0), (2, 3), (5.0, 7.0)])

    def test_a_wide_view_goes_on_until_the_camera_changes(self):
        shots = node("frame.shots", source_size=(1920, 1080), shots=[dict(start=0, end=5, frame="wide")])
        before = Montage("s.mp4", 10.0, 5.0, (shots,), known=(10.0, 15.0))
        found = {"intervals": [dict(start=0, end=1, frame="focus", x=0.6), dict(start=1, end=2, frame="focus", x=0.2)]}
        with patch("tools.podcast.plan_podcast", return_value=found):
            framed = self.widen(before, 8.0, 17.0)[0].nodes[0]
        self.assertEqual([shot["frame"] for shot in framed.shots], ["focus", "wide", "wide", "wide", "focus"])

    def test_a_framing_that_does_not_fit_is_not_mixed(self):
        square = node("frame.crop", width=1080, height=1080, x=400, size=(1080, 1080), bars=True)
        before = Montage("s.mp4", 10.0, 5.0, (square,), known=(10.0, 15.0))
        after, _, warnings, _ = self.widen(before, 10.0, 18.0, lambda length: node("frame.split", size=(2, 2), top=(0, 0), bottom=(0, 0)))
        self.assertEqual((after.nodes, len(warnings)), ((square,), 1))

    def test_shots_of_a_podcast(self):
        base = node("frame.fit", size=(1080, 1920))
        for under in (None, base):
            shots = node("frame.shots", source_size=(1920, 1080), base=under, shots=[dict(start=0, end=5, frame="focus", x=0.3)])
            before = Montage("s.mp4", 10.0, 5.0, (shots,), known=(10.0, 15.0))
            found = {"intervals": [dict(start=0, end=1, frame="wide", reason="r"), dict(start=1, end=2, frame="focus", x=0.6, track=[[1, 0.6], [2, 0.7]])]}
            with patch("tools.podcast.plan_podcast", return_value=found) as planned:
                first = self.widen(before, 8.0, 15.0)[0].nodes[0]
                last = self.widen(before, 10.0, 17.0)[0].nodes[0]
            self.assertEqual([call.args[1:3] for call in planned.call_args_list], [(8.0, 10.0), (15.0, 17.0)])
            self.assertEqual([(s["start"], s["end"], s["frame"]) for s in first.shots],
                             [(-2.0, -1.0, "wide"), (-1.0, 0, "focus"), (0, 5, "focus")])
            self.assertEqual(first.shots[1]["track"], ((-1.0, 0.6), (0.0, 0.7)))
            self.assertEqual([(s["start"], s["end"]) for s in last.shots], [(0, 5), (5, 6.0), (6.0, 7.0)])

    def test_words_further_than_those_that_were_kept(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "words.json")
            spoken = [("one", 11.0), ("shit", 16.0), ("$5000", 30.0), ("fuck", 31.0), ("end", 32.0)]
            path.write_text(json.dumps({"language": "en", "segments": [
                {"words": [{"word": text, "start": at, "end": at + 0.4}]} for text, at in spoken]}), encoding="utf-8")
            words = [{"id": f"w{i}", "text": text, "start": at, "end": at + 0.4, "segment": i} for i, (text, at) in enumerate(spoken[:2])]
            words[0]["text"] = "corrected"
            before = Montage("s.mp4", 10.0, 7.0, (node("frame.blur"), node("captions.written", corrected=words), node("audio.bleep", words=["w1"])),
                             words=words, language="en", known=(10.0, 17.0))
            options = dict(heard=[0.0, 27.0], transcript=manifest.file_identity(path))
            after, kept = self._blur(before, options)
            self.assertEqual([word["text"] for word in after.words], ["corrected", "shit", "$5000", "fuck", "end"])
            self.assertEqual([word["id"] for word in after.nodes[1].corrected], ["w0", "w1", "w2", "w3", "w4"])
            found = named(after)
            self.assertEqual(found["audio.bleep"].words, ("w1", "w3"))
            self.assertEqual(found["audio.money"].times, ({"word": "w2"},))
            self.assertEqual(kept["heard"], [0.0, 43.0])
            # A cut far away, then between both: nothing said there is forgotten.
            with patch.object(widening, "get_video_metadata", lambda _: SOURCE):
                short = replace(before, duration=2.0, known=(10.0, 12.0))
                far, _, _ = widening.widen(short, 50.0, 55.0, {**CHOICES, "mode": "blur", **options})
            self.assertEqual(named(far)["audio.bleep"].words, ("w1", "w3"))
            path.write_text("{}", encoding="utf-8")
            with self.assertRaises(EngineError) as caught:
                self._blur(before, options)
            self.assertEqual(caught.exception.code, "not_analysed")

    def _blur(self, before, options):
        with patch.object(widening, "get_video_metadata", lambda _: SOURCE):
            after, kept, _ = widening.widen(before, 10.0, 33.0, {**CHOICES, "mode": "blur", **options})
        return after.recut(10.0, 23.0).montage, kept

    def test_source_captions_hide_ours(self):
        before = montage(node("captions.written"), known=(1.0, 7.0))
        with (patch.object(widening, "get_video_metadata", lambda _: SOURCE),
              patch("tools.subtitles_detector.detect_caption_intervals", return_value=((0.5, 1.5),)) as detect):
            after, _, _ = widening.widen(before, 1.0, 9.0, {**CHOICES, "mode": "blur", "source_captions": True})
        self.assertEqual((detect.call_args.args[1:], after.nodes[1].hidden), ((7.0, 9.0), ((6.5, 7.5),)))

    def test_past_the_end_of_the_source(self):
        near = Montage("s.mp4", 10.0, 5.0, (node("frame.blur"),), known=(10.0, 15.0))
        with patch.object(widening, "get_video_metadata", lambda _: SOURCE):
            found = correct(near, [edit("move-cut", end=60.005)], lambda *cut: widening.widen(*cut, {**CHOICES, "mode": "blur"})[::2])
        self.assertEqual(found.montage.end, 60.0)
        before = Montage("s.mp4", 10.0, 5.0, (self.crop(100),), known=(10.0, 15.0))
        self.assertEqual(self.refused("invalid_cut", self.widen, before, 10.0, 61.0).details["allowed"], [0, 60.0])


class Tools(unittest.TestCase):
    def test_every_correction_is_described_for_mcp(self):
        tools = {tool["name"]: tool["inputSchema"] for tool in mcp_server.tools_list()}
        found = {item["properties"]["action"]["const"]: item for item in tools["clip-edit"]["properties"]["edits"]["items"]["oneOf"]}
        self.assertEqual(set(found), set(ACTIONS))
        self.assertEqual(found["move-cut"]["required"], ["action"])
        self.assertEqual(tools["clip-show"]["required"], ["clip"])

    def test_wrong_calls_have_a_code(self):
        for name, args, code in (("clip-show", {}, "invalid_edit"), ("clip-show", {"clip": "absent.mp4"}, "no_clip"),
                                 ("clip-edit", {"clip": "absent.mp4"}, "invalid_edit"), ("clip-edit", {"clip": 3, "edits": []}, "invalid_edit")):
            with self.subTest(name=name, args=args):
                reply = mcp_server.call(name, args)
                self.assertTrue(reply["isError"])
                self.assertEqual(json.loads(reply["content"][0]["text"])["error"]["code"], code)


if __name__ == "__main__":
    unittest.main()
