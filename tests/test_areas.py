"""Areas of the source that an author measured, one above the other."""
import json
import os
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cv2

from tools.curation_guard import validate_curated_plan_strict
from tools.cutter import cut_and_reframe
from tools.decide import widen as widening
from tools.edit_plan import validate_edit_layout, validate_edit_plan
from tools.engine.capabilities import node
from tools.engine.errors import EngineError
from tools.engine.montage import Montage
from tools.ffmpeg import get_ffmpeg_exe
from tools.render import deliver
from tools.subtitles_detector import detect_caption_intervals

GAME, FACE = [320, 0, 320, 180], [0, 180, 320, 180]


def plan(*intervals):
    return {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": 0.5, "intervals": list(intervals)}


def areas(start, end, top=GAME, bottom=FACE):
    return {"start": start, "end": end, "frame": "areas", "top": top, "bottom": bottom}


class Areas(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shorty-areas-")
        cls.addClassCleanup(scratch.cleanup)
        cls.directory = Path(scratch.name)
        cls.source = cls.directory / "source.mp4"
        # Black, with a red game on the top right and a blue face on the bottom left. A white square measures the shape.
        subprocess.run([
            get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=640x360:r=10:d=3",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3", "-vf",
            "drawbox=320:0:320:180:red:fill,drawbox=0:180:320:180:blue:fill,drawbox=460:70:40:40:white:fill",
            "-c:v", "libx264", "-c:a", "aac", str(cls.source)], check=True, capture_output=True)

    def render(self, name, edit_plan):
        output = self.directory / f"{name}.mp4"
        with patch("tools.cutter.DEFAULT_TEMP_DIR", self.directory):
            cut_and_reframe(self.source, 0.5, 2.5, mode="full", output_path=output, encoder="cpu", snap_boundaries=False,
                            enable_title=False, enable_subtitles=False, loudnorm=False, edit_plan=edit_plan)
        return output

    def picture(self, clip, time):
        cap = cv2.VideoCapture(str(clip))
        try:
            cap.set(cv2.CAP_PROP_POS_MSEC, time * 1000)
            ok, frame = cap.read()
            self.assertTrue(ok)
            return frame
        finally:
            cap.release()

    def test_each_area_fills_its_half_then_the_whole_picture_comes_back(self):
        clip = self.render("split", plan(areas(0, 1), {"start": 1, "end": 2, "frame": "wide"}))
        split = self.picture(clip, 0.5)
        self.assertEqual(split.shape[:2], (1920, 1080))
        for y, x in ((20, 20), (20, 1060), (940, 20), (940, 1060)):
            self.assertGreater(split[y, x][2], 150, "the game fills the top")
        for y, x in ((980, 20), (980, 1060), (1900, 20), (1900, 1060)):
            self.assertGreater(split[y, x][0], 150, "the face fills the bottom")
        wide = self.picture(clip, 1.5)
        self.assertLess(max(wide[100, 540]), 30, "black above the horizontal picture")
        self.assertGreater(wide[760, 1000][2], 150, "the horizontal picture is whole")

    def test_an_area_keeps_its_proportions(self):
        frame = self.picture(self.render("shape", plan(areas(0, 2))), 1.0)
        white = frame[:960].min(axis=2) > 180
        height, width = white.any(axis=1).sum(), white.any(axis=0).sum()
        self.assertAlmostEqual(width / height, 1.0, delta=0.05)

    def test_odd_numbers_are_accepted(self):
        read = validate_edit_plan(plan(areas(0, 2, top=[321, 1, 301, 171])), 0.5, 2.5)["intervals"][0]
        self.assertEqual(read["top"], [320, 0, 300, 170])

    def test_a_wrong_area_is_refused(self):
        for wrong in (None, [0, 0, 100], [0, 0, 100, 0], [-2, 0, 100, 100], ["a", 0, 100, 100], [0, 0, float("nan"), 100]):
            with self.subTest(wrong), self.assertRaisesRegex(ValueError, "top"):
                validate_edit_plan(plan(areas(0, 2, top=wrong)), 0.5, 2.5)

    def test_an_area_outside_the_source_is_refused(self):
        read = validate_edit_plan(plan(areas(0, 2, bottom=[400, 0, 320, 180])), 0.5, 2.5)
        validate_edit_layout(read, "full", 1280, 720)
        with self.assertRaisesRegex(ValueError, "640x360"):
            validate_edit_layout(read, "full", 640, 360)

    def test_the_plan_check_refuses_it_before_any_render(self):
        path = self.directory / "edit.json"
        path.write_text(json.dumps(plan(areas(0, 2, bottom=[400, 0, 320, 180]))), encoding="utf-8")
        report = validate_curated_plan_strict({"source_path": str(self.source), "clips": [
            {"start": 0.5, "end": 2.5, "edit_plan": str(path)}]})
        self.assertIn("640x360", " ".join(item["message"] for item in report["diagnostics"] if item["code"] == "INVALID_EDIT_PLAN"))


    def test_a_very_thin_area_still_renders(self):
        frame = self.picture(self.render("thin", plan(areas(0, 2, top=[400, 0, 2, 180]))), 1.0)
        self.assertGreater(frame[400, 540][2], 150)

    def test_a_correction_cannot_leave_the_source(self):
        for wrong in ([400, 0, 320, 180], [0, 0, 0, 180]):
            with self.subTest(wrong), self.assertRaisesRegex(EngineError, "area"):
                node("frame.shots", source_size=(640, 360), shots=[areas(0, 2, bottom=wrong)])

    def test_a_longer_clip_keeps_its_areas(self):
        shots = node("frame.shots", source_size=(640, 360), shots=[areas(0, 5)])
        before = Montage("s.mp4", 10.0, 5.0, (shots,), known=(10.0, 15.0))
        choices = {"mode": "full", "duo_mode": "speaker"}
        with (patch.object(widening, "get_video_metadata", return_value={"duration": 60.0}),
              patch("tools.decide.framer.choose", return_value=[dict(start=0, end=2, frame="focus", x=0.6)])):
            after = widening._framed(before, (15.0, 17.0), choices, {"width": 640, "height": 360}, [])
        self.assertEqual([(shot["frame"], shot["end"], shot.get("top")) for shot in after.nodes[0].shots],
                         [("areas", 5, tuple(GAME)), ("areas", 7.0, tuple(GAME))])


class Delivery(unittest.TestCase):
    def test_a_file_that_windows_holds_for_a_moment_is_not_lost(self):
        with tempfile.TemporaryDirectory(prefix="shorty-held-") as scratch:
            part, output, refused, real = Path(scratch) / "part.mp4", Path(scratch) / "clip.mp4", [], os.replace
            part.write_bytes(b"clip")

            def held(source, target):
                if len(refused) < 3:
                    refused.append(1)
                    raise PermissionError(32, "used by another process")
                real(source, target)

            with patch("tools.render.os.replace", held), patch("tools.render.time.sleep"):
                deliver(part, output)
            self.assertEqual(output.read_bytes(), b"clip")
            part.write_bytes(b"new")
            with patch("tools.render.os.replace", side_effect=PermissionError(32, "held")), patch("tools.render.time.sleep"):
                with self.assertRaises(PermissionError):
                    deliver(part, output)


class CaptionScan(unittest.TestCase):
    def test_a_variable_rate_does_not_shift_the_pictures(self):
        with tempfile.TemporaryDirectory(prefix="shorty-variable-") as scratch:
            source = Path(scratch) / "source.mp4"
            # Two dark seconds with few pictures, then two white ones with many: counting pictures would be wrong.
            subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=black:s=160x90:r=60:d=4", "-vf",
                            "drawbox=t=fill:color=white:enable='gte(t,2)',select='gte(t,2)+not(mod(n,6))'", "-fps_mode", "vfr",
                            "-c:v", "libx264", str(source)], check=True, capture_output=True)
            seen = []
            with patch("tools.subtitles_detector.count_subtitle_characters_in_frame",
                       lambda frame: seen.append(frame.mean() > 128) or 0):
                detect_caption_intervals(source, 0.5, 3.5)
            self.assertAlmostEqual(0.5 + seen.index(True) * 0.2, 2.0, delta=0.21)

    def test_the_source_is_read_in_one_go(self):
        with tempfile.TemporaryDirectory(prefix="shorty-scan-") as scratch:
            source = Path(scratch) / "source.mp4"
            subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc=s=320x180:r=30:d=4",
                            "-c:v", "libx264", str(source)], check=True, capture_output=True)
            seen, jumps, real = [], [], cv2.VideoCapture

            class Capture:
                def __init__(self, path):
                    self.cap = real(path)

                def set(self, *arguments):
                    jumps.append(arguments)
                    return self.cap.set(*arguments)

                def __getattr__(self, name):
                    return getattr(self.cap, name)

            def characters(frame):
                seen.append(frame)
                return 3 if 5 <= len(seen) <= 8 else 0

            with patch("tools.subtitles_detector.cv2.VideoCapture", Capture), \
                    patch("tools.subtitles_detector.count_subtitle_characters_in_frame", characters):
                found = detect_caption_intervals(source, 1.0, 3.0)
            self.assertEqual(found, ((0.7, 1.6),))
            self.assertLessEqual(len(jumps), 1)
            cap = real(str(source))
            try:
                for index, frame in enumerate(seen):
                    cap.set(cv2.CAP_PROP_POS_MSEC, (1.0 + min(index * 0.2, 1.965)) * 1000)
                    self.assertTrue((cap.read()[1] == frame).all(), f"picture {index}")
            finally:
                cap.release()
