"""Framing of one passage: what changes, and above all what does not."""
import unittest
from dataclasses import replace
from types import SimpleNamespace
from unittest.mock import patch

from tests.test_corrections import Refusing, edit
from tests.test_recut import montage
from tools import mcp_server
from tools.campaign_render import cutter_args
from tools.decide import framing
from tools.decide import widen as widening
from tools.engine.capabilities import node, thaw
from tools.engine.corrections import correct
from tools.engine.montage import Montage
from tools.engine.regions import shown

SIZE = (1920, 1080)
SHOTS = [dict(start=0, end=2, frame="focus", x=0.3), dict(start=2, end=4, frame="focus", x=0.6, track=[[2, 0.6], [4, 0.7]]),
         dict(start=4, end=6, frame="wide")]


class Camera:
    size = SIZE

    def __init__(self):
        self.asked = []

    def choose(self, start, end):
        self.asked.append((round(start, 3), round(end, 3)))
        middle = (end - start) / 2
        return [dict(start=0.0, end=middle, frame="focus", x=0.2, track=[[0.0, 0.2], [middle, 0.25]]),
                dict(start=middle, end=end - start, frame="wide")]


def shots(items=SHOTS, **settings):
    return replace(montage(node("overlay.title", text="Title", end=2.0)),
                   nodes=(node("frame.shots", shots=items, source_size=SIZE, **settings), *montage().nodes[1:]))


class Reframing(Refusing):
    def reframed(self, clip, camera=None, **fields):
        found = correct(clip, [edit("reframe", **fields)], camera=camera or Camera())
        self.assertEqual(found.montage.nodes[1:], clip.nodes[1:])
        self.assertEqual(Montage.from_json(found.montage.to_json()), found.montage)
        return found

    def seen(self, clip, **fields):
        return thaw(self.reframed(clip, **fields).montage.nodes[0].shots)

    def test_the_other_shots_do_not_change(self):
        result = self.seen(shots(), start=2, end=4, zoom=1.5)
        self.assertEqual([result[0], result[2]], [thaw(shots().nodes[0].shots)[index] for index in (0, 2)])
        self.assertEqual((result[1]["zoom"], result[1]["x"], len(result[1]["track"])), (1.5, 0.6, 2))

    def test_a_passage_in_the_middle_of_a_shot(self):
        result = self.seen(shots(), start=0.5, end=1.5, frame="split", x=0.2, second_x=0.8)
        self.assertEqual([(shot["start"], shot["end"], shot["frame"]) for shot in result[:3]],
                         [(0, 0.5, "focus"), (0.5, 1.5, "split"), (1.5, 2, "focus")])

    def test_a_move_keeps_the_way_the_person_is_followed(self):
        result = self.seen(shots(), start=2, end=4, move=-0.1)[1]
        self.assertEqual((result["x"], result["track"]), (0.5, [[2, 0.5], [4, 0.6]]))

    def test_the_passage_follows_the_change_of_shot_that_is_near(self):
        found = self.reframed(shots(), start=2.2, end=3.9, frame="wide")
        self.assertEqual([shot["start"] for shot in found.montage.nodes[0].shots], [0, 2, 4])
        self.assertIn("from 2.00 to 4.00", found.warnings[0])

    def test_the_passage_can_be_given_by_words(self):
        clip = shots()
        words = {word["id"]: word for word in clip.words}
        found = self.seen(clip, start={"word": "w3"}, end={"word": "w5"}, frame="wide")
        self.assertTrue(any(abs(shot["start"] - (words["w3"]["start"] - clip.start)) < 0.31 for shot in found))
        self.refused("unknown_word", correct, clip, [edit("reframe", start={"word": "w99"}, frame="wide")], camera=Camera())

    def test_shorty_chooses_again_for_a_passage(self):
        camera = Camera()
        result = thaw(self.reframed(shots(), camera, start=2, end=4, frame="auto").montage.nodes[0].shots)
        self.assertEqual(camera.asked, [(3.0, 5.0)])  # The clip starts at 1 s of the source.
        self.assertEqual([(shot["start"], shot["end"]) for shot in result], [(0, 2), (2, 3), (3, 4), (4, 6)])
        self.assertEqual(result[1]["track"], [[2, 0.2], [3, 0.25]])

    def test_a_framing_of_another_kind_stays_under_the_passage(self):
        stream = node("frame.stream", webcam=[0, 0, 480, 270], action_x=600, action_width=720)
        clip = replace(montage(), nodes=(stream, *montage().nodes[1:]))
        found = self.reframed(clip, start=1, end=3, frame="wide")
        frame = found.montage.nodes[0]
        self.assertEqual((frame.base, [(shot["start"], shot["end"]) for shot in frame.shots]), (stream, [(1, 3)]))
        back = self.reframed(found.montage, start=1, end=3, frame="auto").montage
        self.assertEqual(back, clip)
        self.refused("invalid_edit", correct, clip, [edit("reframe", start=1, end=3, zoom=2)], camera=Camera())

    def test_a_crop_is_moved_from_where_it_is(self):
        crop = node("frame.crop", width=606, height=1080, x=300)
        clip = replace(montage(), nodes=(crop, *montage().nodes[1:]))
        frame = self.reframed(clip, start=1, end=3, move=0.1).montage.nodes[0]
        self.assertEqual(frame.base, crop)
        self.assertAlmostEqual(shown(frame, 2)[0][0], 300 + 192, delta=2)
        self.assertEqual(shown(frame, 4), [(300, 0, 606, 1080)])

    def test_what_cannot_be_done_is_refused(self):
        for fields in (dict(frame="round"), dict(), dict(frame="focus"), dict(frame="wide", x=0.5), dict(move=3), dict(zoom=9),
                       dict(start=4, end=6, zoom=2), dict(start=1, end=1.1, frame="wide"), dict(frame="split", x=0.2), dict(start=-1, end=2, frame="wide")):
            with self.subTest(fields=fields):
                self.refused("invalid_edit", correct, shots(), [edit("reframe", **fields)], camera=Camera())
        outside = dict(frame="areas", top=[0, 0, 400, 400], bottom=[1800, 0, 400, 400])
        self.refused("invalid_setting", correct, shots(), [edit("reframe", **outside)], camera=Camera())
        for start, end in ((5, 2), (2, 30)):
            self.refused("invalid_cut", correct, shots(), [edit("reframe", start=start, end=end, frame="wide")], camera=Camera())

    def test_the_connected_tool_describes_it(self):
        choices = mcp_server.CLIP_TOOLS["clip-preview"][1]["properties"]["edits"]["items"]["oneOf"]
        fields = next(item for item in choices if item["properties"]["action"]["const"] == "reframe")
        self.assertEqual((fields["required"], fields["properties"]["zoom"]["type"], fields["properties"]["top"]["maxItems"]),
                         (["action"], "number", 4))


class CommandLine(Refusing):
    def test_a_passage_is_read(self):
        from tools.commands.clip import _passage

        self.assertEqual(_passage("6-9.5 move=-0.1 zoom=1.3"), dict(action="reframe", start=6, end=9.5, move=-0.1, zoom=1.3))
        self.assertEqual(_passage("w12-w20 frame=split x=0.3 second_x=0.7 shape=4:3"),
                         dict(action="reframe", start={"word": "w12"}, end={"word": "w20"}, frame="split", x=0.3, second_x=0.7, shape="4:3"))
        self.assertEqual(_passage("-3 frame=wide"), dict(action="reframe", end=3, frame="wide"))
        self.assertEqual(_passage("#7 x=0.66"), dict(action="reframe", shot=7, x=0.66))
        self.refused("invalid_edit", _passage, "6 zoom=2")

    def test_a_number_is_the_one_of_the_clip_given(self):
        from tools.commands.clip import _numbered

        asked = [edit("reframe", shot=1, frame="wide"), edit("set-word", word="w0", text="New"), edit("reframe", shot=3, x=0.4)]
        self.assertEqual(_numbered(shots(), asked), [edit("reframe", start=0.0, end=2.0, frame="wide"), asked[1], edit("reframe", start=4.0, end=6.0, x=0.4)])
        found = correct(shots(), _numbered(shots(), asked), camera=Camera()).montage.nodes[0].shots
        self.assertEqual([(shot["start"], shot["end"], shot.get("x")) for shot in found], [(0, 2, None), (2, 4, 0.6), (4, 6, 0.4)])
        for shot in (0, 4, "2", True):
            self.refused("invalid_edit", _numbered, shots(), [edit("reframe", shot=shot, x=0.5)])
        self.refused("invalid_edit", _numbered, shots(), [edit("reframe", shot=1, start=0, x=0.5)])
        self.assertIsNone(_numbered(shots(), None))


FOUND = [dict(start=0.0, end=2.0, frame="focus", x=0.4), dict(start=2.0, end=4.0, frame="wide")]


class WhoFrames(unittest.TestCase):
    def framed(self, mode, size=SIZE, **options):
        with patch("tools.decide.framer.choose", side_effect=lambda *args, **kwargs: [dict(shot) for shot in FOUND]) as asked:
            nodes, strategy = framing.automatic("x.mp4", 0, 4, *size, mode=mode, fps=25, **options)
        return nodes, strategy, asked

    def test_each_format_has_its_own_rules(self):
        for mode, ratio, shape in (("full", 9 / 16, None), ("smart", 1, "1:1"), ("card", 1, None)):
            nodes, strategy, asked = self.framed(mode, duo_mode="speaker")
            with self.subTest(mode=mode):
                self.assertEqual((strategy, asked.call_args.kwargs), ("people", dict(ratio=ratio)))
                self.assertEqual(nodes[0].shots[0].get("shape"), shape)
                self.assertEqual([node.type for node in nodes[1:]], ["frame.card"] if mode == "card" else [])
        with patch.object(framing, "_full", return_value=("former", "split_adaptive")):  # Only when it is asked for.
            self.assertEqual(self.framed("full", duo_mode="split")[:2], (["former"], "split_adaptive"))

    def test_the_last_shot_stops_with_the_clip(self):
        with patch.dict(FOUND[1], end=4.06):  # The last picture of the source goes past the cut.
            self.assertEqual(self.framed("full")[0][0].shots[-1]["end"], 4)

    def test_the_other_formats_are_left_alone(self):
        for mode in ("stream_split", "split", "blur", "square"):
            with self.subTest(mode=mode):
                nodes, _, asked = self.framed(mode)
                self.assertEqual((nodes[0], asked.called), (framing.choose("x.mp4", 0, 4, *SIZE, mode=mode)[0], False))
        self.assertEqual((self.framed("full", (1080, 1920))[0][0].type, self.framed("full", (1080, 1920))[2].called), ("frame.vertical", False))

    def test_campaigns_keep_their_framing(self):
        from tests.test_campaign_render import batch

        self.assertTrue(cutter_args(batch().resolve(dict(start=5, end=10), "Title"), "x")["former_framing"])
        with (patch("tools.reframer.detect_camera_cuts_and_crops", return_value=[]), patch("tools.reframer.analyze_hybrid_segments", return_value=[]),
              patch("tools.reframer.detect_speaker_positions", return_value=(None, None, None)) as before):
            for mode in ("full", "smart", "card", "window_4x3"):
                with self.subTest(mode=mode):
                    before.reset_mock()
                    self.assertFalse(self.framed(mode, former=True)[2].called)
                    self.assertTrue(before.called)


    def test_a_campaign_can_ask_for_the_new_framing(self):
        from tools.campaign import FRAMING_FOCUS_CHOICES
        from tools.edit_plan import validate_edit_plan
        from tools.podcast import prepare_podcast

        self.assertIn("people", FRAMING_FOCUS_CHOICES)
        meta = dict(width=1920, height=1080, duration=60)
        with (patch("tools.decide.framer.choose", side_effect=lambda *args, **kwargs: [dict(FOUND[0]), dict(start=2.0, end=4.05, frame="focus", x=0.5)]) as asked,
              patch("tools.podcast.plan_podcast") as before):
            for mode, ratio in (("full", 9 / 16), ("card", 1)):
                start, end, plan = prepare_podcast("x.mp4", 10, 14, {}, meta, align=False, framing_focus="people", mode=mode)
                self.assertEqual(asked.call_args.kwargs["ratio"], ratio)
        self.assertFalse(before.called)
        self.assertEqual([shot["x"] for shot in validate_edit_plan(plan, start, end)["intervals"]], [0.4, 0.5])

    def test_an_author_can_close_in(self):
        from tools.edit_plan import validate_edit_plan

        plan = dict(schema_version="shorty.edit/v1", timebase="clip_relative", source_start=0,
                    intervals=[dict(start=0, end=2, frame="focus", x=0.4, y=0.3, zoom=1.5, shape="1:1")])
        self.assertEqual(validate_edit_plan(plan, 0, 2)["intervals"][0], dict(start=0, end=2, frame="focus", x=0.4, y=0.3, zoom=1.5, shape="1:1"))


class Lengthened(unittest.TestCase):
    def widen(self, frame, **options):
        clip = Montage("s.mp4", 10.0, 6.0, (frame,), known=(10.0, 16.0))
        choices = dict(mode="full", is_podcast=False, duo_mode="split", square_bg="blur", framing_focus=None, preserve_illustrations=False, **options)
        size = dict(width=1920, height=1080, duration=60.0, fps=25)
        with patch("tools.decide.framer.choose", return_value=[dict(start=0.0, end=2.0, frame="focus", x=0.4, zoom=2)]) as asked:
            return widening._framed(clip, (16.0, 18.0), choices, None, size, []).nodes[0], asked

    def test_the_added_part_is_framed_the_same_way(self):
        frame, asked = self.widen(shots([dict(start=0, end=6, frame="focus", x=0.3, zoom=1.5)]).nodes[0], framer="people")
        self.assertEqual(asked.call_args.args[1:3], (16.0, 18.0))
        self.assertEqual([(shot["start"], shot["end"], shot["zoom"]) for shot in frame.shots], [(0, 6, 1.5), (6, 8, 2)])

    def test_a_passage_laid_over_a_stream_does_not_reach_the_added_part(self):
        stream = node("frame.stream", webcam=[0, 0, 480, 270], action_x=600, action_width=720)
        frame = shots([dict(start=1, end=3, frame="wide")], base=stream).nodes[0]
        result, asked = self.widen(frame, framer="people")
        self.assertEqual((result, asked.called), (frame, False))


class SourceView(unittest.TestCase):
    def test_the_board_shows_every_shot_and_parts_the_long_ones(self):
        from tools.source_view import _spans

        frame = SimpleNamespace(shots=[dict(start=0, end=1.5), dict(start=1.5, end=10)])
        self.assertEqual(_spans(frame, 10), [(0, 1.5), (1.5, 5.75), (5.75, 10)])
        self.assertEqual(_spans(SimpleNamespace(), 3), [(0, 3)])

    def test_the_frame_is_drawn_on_the_source(self):
        import subprocess
        import tempfile
        from pathlib import Path

        import cv2
        import numpy as np

        from tools import source_view
        from tools.ffmpeg import get_ffmpeg_exe

        with tempfile.TemporaryDirectory() as folder:
            source, picture = Path(folder, "s.mp4"), Path(folder, "été.jpg")
            subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=1920x1080:r=10:d=3", "-c:v", "libx264", str(source)],
                           check=True, stdin=subprocess.DEVNULL)
            cv2.imencode(".jpg", np.full((960, 540, 3), 200, np.uint8))[1].tofile(picture)
            clip = Montage(str(source), 0.5, 2.0, (shots([dict(start=0, end=2, frame="focus", x=0.75)]).nodes[0],))
            source_view.draw(clip, [picture], [1.0])
            view = cv2.imdecode(np.fromfile(picture, np.uint8), cv2.IMREAD_COLOR).astype(int)
        self.assertEqual(view.shape, (540, 960 + 304, 3))
        inside, outside = view[300, 720], view[300, 300]
        self.assertGreater(inside[2] - inside[0], 150)  # Red where the clip looks, grey elsewhere.
        self.assertLess(abs(outside[2] - outside[0]), 12)


class Regions(unittest.TestCase):
    def test_what_each_framing_shows(self):
        frame = shots().nodes[0]
        left, top, width, height = shown(frame, 1)[0]
        self.assertEqual((round(left + width / 2), top, height), (576, 0, 1080))
        self.assertGreater(shown(frame, 3.5)[0][0], shown(frame, 2.5)[0][0])
        self.assertIsNone(shown(frame, 5))
        self.assertIsNone(shown(SimpleNamespace(type="frame.blur"), 1))


if __name__ == "__main__":
    unittest.main()
