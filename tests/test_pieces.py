"""A clip made of several pieces of its source: every decision finds its place again. No video is rendered."""
import json
import tempfile
import unittest
from argparse import Namespace
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from tools.clip_files import prepare
from tools.commands.clip import _asked, _numbered
from tools.decide import picture, widen as widening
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
        self.assertEqual([word["id"] for word in twice.placed().words][:4], ["w2~2", "w3~2", "w0", "w1"])
        effects = placed(twice)
        self.assertEqual(len(effects["audio.bleep"].intervals), 2)
        self.assertEqual(effects["captions.animated"].strong, ("w2~2", "w2"))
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
        self.assertIn("[0:v]setpts=PTS-STARTPTS,trim=end=1.998000[piece_0]", graph.text)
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

    def place(self, clip, **edit):
        return correct(clip, [{"action": "place-passage", **edit}])

    def test_a_copied_passage_plays_at_both_places(self):
        clip = montage(node("audio.bleep", words=["w2"]))
        found = self.place(clip, start={"word": "w2"}, end={"word": "w3"}, at=0).montage
        self.assertEqual([word["text"] for word in found.placed().words], ["shit", "four", "One", "two", "shit", "four", "five", "six"])
        self.assertAlmostEqual(found.duration, 10 + 1.3, delta=0.04)
        self.assertEqual(len(placed(found)["audio.bleep"].intervals), 2)
        self.assertAlmostEqual(found.joins[0], found.pieces[0][1] - found.pieces[0][0])
        middle = self.place(clip, start=8, end=9, at={"word": "w2"}).montage  # Just before a word, the one before stays whole.
        self.assertEqual([round(edge, 2) for piece in middle.pieces for edge in piece], [10.0, 13.87, 18.0, 19.0, 13.87, 20.0])

    def test_a_moved_passage_leaves_its_first_place(self):
        found = self.place(montage(), start=3, end=7, at=0, move=True).montage
        self.assertEqual(found.pieces, ((13.0, 17.0), (10.0, 13.0), (17.0, 20.0)))
        self.assertEqual([shot["x"] for shot in placed(found)["frame.shots"].shots], [0.8, 0.2, 0.4])
        back = self.place(found, start=0, end=4, at=7, move=True).montage
        self.assertEqual(back, montage())  # In one block again, as if nothing had been done.

    def test_passages_in_a_row_all_count_from_the_same_clip(self):
        edits = [{"action": "place-passage", "start": 7, "end": 9, "at": 0}, {"action": "remove-passage", "start": 1.5, "end": 3.5}]
        for asked in (edits, edits[::-1]):
            self.assertEqual(correct(montage(), asked).montage.pieces, ((17.0, 19.0), (10.0, 11.5), (13.5, 20.0)))

    def test_the_second_time_of_a_word_can_be_named(self):
        twice = self.place(montage(node("audio.bleep", words=["w0"])), start=3, end=7, at=0).montage
        ready = correct(twice, [{"action": "set-effect", "effect": "audio.bleep", "settings": {"words": ["w2~2"]}},
                                {"action": "set-word", "word": "w2~2", "text": "ship"}]).montage
        self.assertEqual(len(placed(ready)["audio.bleep"].intervals), 1)
        self.assertEqual([word["text"] for word in ready.placed().words].count("ship"), 2)
        self.assertNotIn("audio.bleep", placed(correct(ready, [{"action": "remove-passage", "start": 0, "end": 4}]).montage))

    def test_a_far_passage_is_analysed_alone(self):
        asked = []

        class Camera:
            whole = False

            def __init__(self, *_):
                pass

            def choose(self, start, end):
                asked.append((round(start, 2), round(end, 2)))
                return [{"start": 0.0, "end": end - start, "frame": "focus", "x": 0.6}]

        far = [{"id": "w900", "text": "far", "start": 300.5, "end": 301.0, "segment": 40}]
        choices = {"mode": "full", "duo_mode": "auto", "bleep": False, "bleep_sound": "duck", "money_sfx": False, "heard": [0, 30], "transcript": {"path": "t"}}
        kept = [choices]

        def longer(before, start, end):
            wider, kept[0], notes = widening.widen(before, start, end, kept[0])
            return wider, notes

        with patch.object(widening, "get_video_metadata", return_value={"duration": 400.0, "width": 1920, "height": 1080}), \
                patch.object(widening, "_transcript", return_value="t"), patch.object(widening, "heard", return_value=(far, "en")) as heard, \
                patch.object(widening.framing, "Camera", Camera):
            found = correct(montage(), [{"action": "place-passage", "source": [300, 302], "at": 0}], longer).montage
            self.assertEqual((asked, heard.call_args.args), ([(300.0, 302.0)], ("t", 300.0, 302.0)))
            self.assertEqual((found.known, found.apart), ((10.0, 20.0), ((300.0, 302.0),)))
            self.assertEqual([shot["x"] for shot in placed(found)["frame.shots"].shots], [0.6, 0.2, 0.8, 0.4])
            self.assertEqual(found.placed().words[0]["text"], "far")
            self.assertEqual(Montage.from_json(found.to_json()), found)
            again = correct(found, [{"action": "place-passage", "source": [300.5, 303], "at": "end"}], longer).montage
            self.assertEqual((asked[1:], again.apart), ([(302.0, 303.0)], ((300.0, 303.0),)))  # Only what was never seen.
            with self.assertRaises(EngineError):
                correct(montage(), [{"action": "place-passage", "source": [399, 405], "at": 0}], longer)
        with self.assertRaises(EngineError) as caught:
            self.place(montage(), source=[300, 302], at=0)
        self.assertEqual(caught.exception.code, "not_analysed")

    def test_the_end_of_the_last_piece_hides_no_word(self):
        found = self.place(montage(node("captions.animated", style="duo")), start=0, end=2, at="end", move=True).montage
        with tempfile.TemporaryDirectory() as folder:
            prepare(found, Path(folder), "x")
            text = "".join(path.read_text("utf-8") for path in Path(folder).glob("*.ass"))
        self.assertTrue(all(word in text for word in ("five", "six", "One", "two")))

    def test_half_a_swear_word_is_still_muted(self):
        for start, end in ((4.18, 6), (3.5, 4.22)):
            with self.subTest(start=start):
                cut = self.drop(montage(node("audio.bleep", words=["w2"])), start=start, end=end).montage
                self.assertEqual(len(placed(cut)["audio.bleep"].intervals), 1)

    def test_moments_given_in_seconds_stay_on_what_they_cover(self):
        clip = montage(node("audio.bleep", intervals=[[4.0, 4.4]]), node("audio.sfx", sound="cha_ching", times=[0, 8.0]))
        effects = placed(self.drop(clip, start=1.5, end=3.5).montage)
        self.assertEqual((effects["audio.bleep"].intervals, effects["audio.sfx"].times), (((2.0, 2.4),), (0, 6.0)))

    def test_a_span_between_two_words_follows_each_piece(self):
        clip = montage(node("frame.window", shape=sorted(WINDOWS)[0], during=[[{"word": "w1"}, {"word": "w3"}]]))
        during = placed(self.place(clip, start=4.5, end=5.5, at=0).montage)["frame.window"].during
        self.assertEqual(during, ((0.0, 0.1), (1.8, 5.6)))
        during = placed(self.place(clip, start=4.5, end=5.5, at=0, move=True).montage)["frame.window"].during
        self.assertEqual(during, ((0.0, 0.1), (1.8, 5.5)))

    def test_what_follows_one_word_stays_at_its_usual_place(self):
        clip = montage(node("overlay.title", text="T", end={"word": "w2"}))
        self.assertEqual(placed(self.place(clip, start=3.9, end=5.2, at=0).montage)["overlay.title"].end, 5.3)

    def test_a_copy_can_be_removed_or_framed_by_its_words(self):
        twice = self.place(montage(), start=3, end=7, at=0).montage
        self.assertEqual(self.drop(twice, start={"word": "w2~2"}, end={"word": "w3~2"}).montage.duration, 10.0)
        camera = Namespace(size=(1920, 1080))
        found = correct(twice, [{"action": "reframe", "move": 0.01}], camera=camera).montage
        self.assertEqual([round(shot["x"], 3) for shot in placed(found)["frame.shots"].shots], [0.81, 0.21, 0.81, 0.41])
        self.assertIn("also plays at 7.0 s", correct(twice, [{"action": "reframe", "start": 0, "end": 4, "x": 0.5}], camera=camera).warnings[0])

    def test_a_shot_number_is_that_of_the_clip_given(self):
        edits = _numbered(montage(), [{"action": "remove-passage", "shot": 1}, {"action": "reframe", "shot": 2, "x": 0.5}])
        self.assertEqual([(edit["action"], edit["start"]) for edit in edits], [("reframe", 3.0), ("remove-passage", 0.0)])
        with self.assertRaises(EngineError):
            _numbered(montage(), [{"action": "move-cut", "start": 11}, {"action": "remove-passage", "shot": 2}])

    def test_a_passage_put_back_is_looked_at_again(self):
        seen = [[10 + index / 2, None, [0.1], None, None] for index in range(21)]
        for times, known in ((seen, True), (seen[:4] + seen[-3:], False)):
            clip = replace(montage(node("captions.animated", style="duo")), passage=(10.5, 9.0))
            item = Namespace(framed="key", subject=times)
            with self.subTest(known=known), patch.object(picture, "_whole", return_value=False):
                self.assertEqual(picture._known(item, clip, "key"), known)

    def test_refused_places(self):
        for edit in ({"start": 1, "end": 2, "at": 11}, {"at": 0}, {"start": 1, "end": 1.02, "at": 0}, {"source": [5, 4], "at": 0},
                     {"source": [12, 14], "start": 1, "at": 0}, {"start": 1, "end": 2, "at": None}, {"start": 1, "end": 2, "at": 0, "move": "yes"}):
            with self.subTest(edit=edit), self.assertRaises(EngineError) as caught:
                self.place(montage(), **edit)
            self.assertEqual(caught.exception.code, "invalid_edit")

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
        empty = dict(edits=None, title=None, word=[], set=[], add=[], remove=[], copy=[], move=[], start=None, end=None, reframe=[])
        asked = _asked(Namespace(**empty, drop=["1-2", "6-7.5", "w2-w3", "pause:w4", "#2", "#1-#2"]))
        self.assertEqual([edit["shot"] for edit in asked if "shot" in edit], [2, [1, 2]])
        self.assertEqual(_numbered(montage(), asked[4:]), [{"action": "remove-passage", "start": 3.0, "end": 7.0}, {"action": "remove-passage", "start": 0.0, "end": 7.0}])
        self.assertEqual(correct(montage(), asked[:2]).montage.pieces, ((10.0, 11.0), (12.0, 16.0), (17.5, 20.0)))
        self.assertEqual(correct(montage(), asked[1::-1]).montage.pieces, ((10.0, 11.0), (12.0, 16.0), (17.5, 20.0)))
        asked = _asked(Namespace(**{**empty, "copy": ["#2 at=0", "source:31.5-33 at=end"], "move": ["w2-w3 at=#3"]}, drop=[]))
        self.assertEqual(asked, [{"action": "place-passage", "shot": 2, "at": 0}, {"action": "place-passage", "source": [31.5, 33], "at": "end"},
                                 {"action": "place-passage", "start": {"word": "w2"}, "end": {"word": "w3"}, "move": True, "at": {"shot": 3}}])
        self.assertEqual([edit["at"] for edit in _numbered(montage(), asked)], [0, "end", 7.0])
        for shot in (4, 0, [1, 9], []):
            with self.subTest(shot=shot), self.assertRaises(EngineError):
                _numbered(montage(), [{"action": "remove-passage", "shot": shot}])


if __name__ == "__main__":
    unittest.main()
