"""A clip made of several pieces of its source: every decision finds its place again. No video is rendered."""
import json
import tempfile
import unittest
from argparse import Namespace
from dataclasses import replace
from pathlib import Path

from tools.clip_files import prepare
from tools.commands.clip import _asked, _numbered
from tools.engine.capabilities import node
from tools.engine.corrections import correct
from tools.engine.errors import EngineError
from tools.engine.montage import Montage
from tools.engine.pieces import pauses
from tools.engine.windows import WINDOWS

WORDS = tuple({"id": f"w{i}", "text": text, "start": start, "end": end} for i, (text, start, end) in enumerate((
    ("One", 10.2, 10.6), ("two", 10.8, 11.2), ("shit", 14.0, 14.4), ("four", 14.6, 15.0), ("five", 18.0, 18.4), ("six", 18.6, 19.0))))
SHOTS = [dict(start=0.0, end=3.0, frame="focus", x=0.2), dict(start=3.0, end=7.0, frame="focus", x=0.8),
         dict(start=7.0, end=10.0, frame="focus", x=0.4)]


def montage(*nodes, **settings):
    frame = node("frame.shots", shots=SHOTS, source_size=(1920, 1080), fps=30)
    return Montage("source.mp4", 10.0, 10.0, (frame, *nodes), **{"words": WORDS, "language": "en", "known": (10.0, 20.0), "fps": 30, **settings})


def placed(clip):
    return {item.type: item for item in clip.placed().nodes}


class Pieces(unittest.TestCase):
    def drop(self, clip, **edit):
        return correct(clip, [{"action": "remove-passage", **edit}])

    def times(self, clip):
        return {word["id"]: round(word["start"], 2) for word in clip.placed().words}

    def test_what_follows_a_removed_passage_moves_up_together(self):
        clip = montage(node("audio.bleep", words=["w2"]), node("audio.sfx", sound="cha_ching", times=[{"word": "w4"}]),
                       node("overlay.title", text="T", end=2.0), node("overlay.end_card", file="c.png", start={"from": "end", "offset": -1}))
        cut = self.drop(clip, start=2.0, end=3.5).montage
        self.assertEqual([tuple(round(edge, 3) for edge in piece) for piece in cut.pieces], [(10.0, 12.0), (13.5, 20.0)])
        self.assertAlmostEqual(cut.duration, 8.5)
        self.assertEqual(self.times(cut), {"w0": 0.2, "w1": 0.8, "w2": 2.5, "w3": 3.1, "w4": 6.5, "w5": 7.1})
        effects = placed(cut)
        self.assertEqual(effects["audio.bleep"].intervals, ((2.42, 2.98),))
        self.assertEqual(effects["audio.sfx"].times, (6.5,))
        self.assertEqual((effects["overlay.title"].end, effects["overlay.end_card"].start), (2.0, 7.5))
        self.assertEqual([(shot["start"], shot["end"], shot["x"]) for shot in effects["frame.shots"].shots],
                         [(0.0, 2.0, 0.2), (2.0, 5.5, 0.8), (5.5, 8.5, 0.4)])
        self.assertEqual(Montage.from_json(cut.to_json()), cut)
        self.assertEqual(cut.in_pieces([(10.0, 20.0)]).montage, clip)  # Nothing was erased.

    def test_a_passage_can_be_named_by_its_words_or_by_its_silence(self):
        for edit, gone, duration in (({"start": {"word": "w2"}, "end": {"word": "w3"}}, {"w2", "w3"}, 3.5), ({"pause": "w1"}, set(), 7.5)):
            with self.subTest(edit=edit):
                cut = self.drop(montage(), **edit).montage
                self.assertEqual(set(self.times(cut)), {word["id"] for word in WORDS} - gone)
                self.assertAlmostEqual(cut.duration, duration, delta=0.04)
                before, after = (next(word for word in cut.placed().words if word["id"] == name) for name in ("w1", "w4" if gone else "w2"))
                self.assertAlmostEqual(after["start"] - before["end"], 0.3, delta=0.04)
        self.assertEqual([item["after"] for item in pauses(montage())], ["w1", "w3"])
        self.assertEqual([item["after"] for item in pauses(self.drop(montage(), pause="w1").montage)], ["w3"])

    def test_what_followed_a_removed_word_is_told(self):
        found = self.drop(montage(node("audio.bleep", words=["w2"])), start=3.5, end=5.2)
        self.assertEqual([(item["effect"], item["word"]) for item in found.lost], [("audio.bleep", "w2")])
        self.assertNotIn("audio.bleep", placed(found.montage))
        self.assertIn("falls inside", self.drop(montage(), start=4.2, end=5.5).warnings[0])

    def test_a_passage_heard_twice_has_its_effects_twice(self):
        clip = montage(node("audio.bleep", words=["w2"]), node("captions.animated", style="duo", strong=["w2"], hidden=[[3.8, 4.2]]))
        twice = clip.in_pieces([(13.9, 15.1), (10.0, 20.0)]).montage
        self.assertEqual([word["id"] for word in twice.placed().words][:4], ["w2", "w3", "w0", "w1"])
        effects = placed(twice)
        self.assertEqual(len(effects["audio.bleep"].intervals), 2)
        self.assertEqual(effects["captions.animated"].strong, ("w2", "w2~2"))
        self.assertEqual(effects["captions.animated"].hidden, ((0.0, 0.3), (5.0, 5.4)))
        self.assertEqual([shot["x"] for shot in effects["frame.shots"].shots], [0.8, 0.2, 0.8, 0.4])

    def test_a_moving_frame_holds_its_place_in_each_piece(self):
        frame = node("frame.crop", width=600, height=1080, x=[[0, 4, 0, 400], [4, 10, 1000]])
        cut = Montage("s.mp4", 10.0, 10.0, (frame,), fps=30).in_pieces([(12.0, 13.0), (16.0, 17.0)]).montage
        self.assertEqual(placed(cut)["frame.crop"].x, ((0.0, 1.0, 200.0, 300.0), (1.0, 2.0, 1000)))

    def test_no_flash_of_another_shot_is_left_beside_a_join(self):
        cut = self.drop(montage(), start=3.2, end=3.8).montage  # The shot changed at 3.0, and nobody speaks.
        self.assertEqual([(round(shot["start"], 2), shot["x"]) for shot in placed(cut)["frame.shots"].shots], [(0.0, 0.2), (3.0, 0.8), (6.2, 0.4)])
        self.assertAlmostEqual(cut.pieces[0][1], 13.0)

    def test_the_graph_reads_each_piece_and_joins_them(self):
        cut = self.drop(montage(), start=2.0, end=3.5).montage
        graph = cut.graph()
        self.assertEqual(graph.inputs, ["-ss", "10.000", "-t", "2.000", "-i", "source.mp4", "-ss", "13.500", "-t", "6.500", "-i", "source.mp4"])
        self.assertEqual(graph.before(cut.start, cut.duration), [])
        self.assertIn("[piece_0][piece_1]concat=n=2:v=1:a=0[joined]", graph.text)
        self.assertNotIn("[0:v]trim", graph.text)
        with tempfile.TemporaryDirectory() as folder:
            window = node("frame.window", shape=sorted(WINDOWS)[0], during=[[1, 2], [3, 4]])
            panels = len(WINDOWS[window.shape].panels)
            window = replace(window, size=(600, 600), positions=((0, 0),) * panels)
            clip = montage(window, node("captions.animated", style="duo")).in_pieces([(10.0, 12.0), (13.5, 20.0)]).montage
            ready, _ = prepare(clip, Path(folder), "x")
            self.assertIn("split=3[joined][original][original_2]", ready.graph().text)  # Each window reads the joined source again.
            self.assertIn("ass=", ready.graph().text)

    def test_a_caption_stops_at_the_join_and_a_piece_starts_on_a_picture(self):
        cut = montage(node("captions.animated", style="impact"), fps=23.98).in_pieces([(10.0, 11.25), (13.913, 20.0)]).montage
        picture = cut.pieces[1][0] * 24000 / 1001  # The rate written in a montage is rounded.
        self.assertAlmostEqual(picture, round(picture), places=3)
        with tempfile.TemporaryDirectory() as folder:
            prepare(cut, Path(folder), "x")
            lines = [line.split(",")[1:3] for path in Path(folder).glob("*.ass") for line in path.read_text("utf-8").splitlines() if line.startswith("Dialogue")]
        times = [[float(value.split(":")[-1]) for value in line] for line in lines]
        self.assertTrue(any(start < cut.joins[0] for start, _ in times))
        self.assertFalse([pair for pair in times if pair[0] < cut.joins[0] - 0.01 and pair[1] > cut.joins[0] + 0.01])

    def test_other_corrections_still_work(self):
        cut = self.drop(montage(), start=2.0, end=3.5).montage
        edits = [{"action": "set-word", "word": "w4", "text": "cinq"}, {"action": "reframe", "start": 1.0, "end": 4.0, "x": 0.6}, {"action": "move-cut", "end": 19.5}]
        found = correct(cut, edits, camera=Namespace(size=(1920, 1080))).montage
        self.assertEqual((found.pieces[0], found.end), (cut.pieces[0], 19.5))
        self.assertEqual([(round(shot["start"], 2), shot["x"]) for shot in placed(found)["frame.shots"].shots],
                         [(0.0, 0.2), (1.0, 0.6), (2.0, 0.6), (4.0, 0.8), (5.5, 0.4)])
        self.assertEqual(next(word["text"] for word in found.placed().words if word["id"] == "w4"), "cinq")
        self.assertEqual(len(self.drop(cut, start=6.0, end=6.4).montage.pieces), 3)

    def test_refusals(self):
        for edit, code in (({}, "invalid_edit"), ({"start": 3, "end": 3.02}, "invalid_edit"), ({"start": 0.5}, "invalid_edit"),
                           ({"pause": "w5"}, "unknown_word"), ({"pause": "w1", "start": 2}, "invalid_edit"), ({"start": {"word": "w99"}}, "unknown_word")):
            with self.subTest(edit=edit), self.assertRaises(EngineError) as caught:
                self.drop(montage(), **edit)
            self.assertEqual(caught.exception.code, code)
        with self.assertRaises(EngineError):
            self.drop(montage(node("audio.replace", file="mix.wav")), start=2.0, end=3.5)
        data = json.loads(self.drop(montage(), start=2.0, end=3.5).montage.to_json())
        for pieces in ([[10, 9]], [[10, 12]], "no", []):
            with self.subTest(pieces=pieces), self.assertRaises(EngineError):
                Montage.from_json(json.dumps({**data, "pieces": pieces}))

    def test_the_options_keep_the_times_of_the_clip_that_was_given(self):
        empty = dict(edits=None, title=None, word=[], set=[], add=[], remove=[], start=None, end=None, reframe=[])
        asked = _asked(Namespace(**empty, drop=["1-2", "6-7.5", "w2-w3", "pause:w4", "#2", "#1-#2"]))
        self.assertEqual([edit["shot"] for edit in asked if "shot" in edit], [2, [1, 2]])
        found = _numbered(montage(), asked[3:4] + asked[:3])
        self.assertEqual([edit.get("start") for edit in found], [6, 1, None, {"word": "w2"}])  # A word is found wherever it goes.
        self.assertEqual(_numbered(montage(), asked[4:]), [{"action": "remove-passage", "start": 3.0, "end": 7.0}, {"action": "remove-passage", "start": 0.0, "end": 7.0}])
        for shot in (4, 0, [1, 9], []):
            with self.subTest(shot=shot), self.assertRaises(EngineError):
                _numbered(montage(), [{"action": "remove-passage", "shot": shot}])


if __name__ == "__main__":
    unittest.main()
