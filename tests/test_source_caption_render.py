"""Check source caption exclusions on the pixels produced by FFmpeg."""

import json
from pathlib import Path
import subprocess
import tempfile
import unittest
from unittest.mock import patch

import cv2
import numpy as np

from tools.cutter import cut_and_reframe
from tools.ffmpeg import get_ffmpeg_exe


class SourceCaptionRender(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        scratch = tempfile.TemporaryDirectory(prefix="shorty-source-captions-")
        cls.addClassCleanup(scratch.cleanup)
        cls.directory = Path(scratch.name)
        cls.source = cls.directory / "source.mp4"
        subprocess.run([
            get_ffmpeg_exe(), "-v", "error", "-y",
            "-f", "lavfi", "-i", "color=black:s=180x320:r=8:d=3",
            "-f", "lavfi", "-i", "sine=frequency=440:duration=3",
            "-c:v", "libx264", "-c:a", "aac", str(cls.source),
        ], check=True, capture_output=True)

    def check_coverage(self, template, name, word_end, edit_plan=None):
        transcript = self.directory / f"{name}.json"
        transcript.write_text(json.dumps({
            "language": "en",
            "segments": [{"words": [{"word": "hello", "start": 0.625, "end": word_end}]}],
        }), encoding="utf-8")
        output = self.directory / f"{name}.mp4"
        with (
            patch("tools.cutter.DEFAULT_TEMP_DIR", self.directory),
            patch("tools.subtitles_detector.detect_caption_intervals", return_value=((0.5, 1.5),)),
        ):
            cut_and_reframe(
                self.source, 0.5, 2.5, mode="full", transcript_path=transcript, output_path=output,
                sub_template=template, encoder="cpu", snap_boundaries=False, enable_title=False,
                source_caption_policy="complement", loudnorm=False, edit_plan=edit_plan,
            )

        cap = cv2.VideoCapture(str(output))
        try:
            for time, visible in ((0.375, True), (0.5, False), (1.0, False), (1.5, True), (1.75, True)):
                with self.subTest(time=time):
                    cap.set(cv2.CAP_PROP_POS_MSEC, time * 1000)
                    ok, frame = cap.read()
                    self.assertTrue(ok, f"Could not decode frame at {time}s")
                    bright_pixels = np.count_nonzero(np.min(frame, axis=2) > 180)
                    if visible:
                        self.assertGreater(bright_pixels, 100)
                    else:
                        self.assertEqual(bright_pixels, 0)
        finally:
            cap.release()

    def test_simple_and_difference_caption_exclusion_suppresses_crossing_cue(self):
        for template in ("simple", "difference"):
            with self.subTest(template=template):
                # The word midpoint is visible, and its final ASS cue continues through the exclusion.
                self.check_coverage(template, template, 0.875)

    def test_montage_caption_also_respects_exclusion(self):
        self.check_coverage("simple", "montage", 2.375, edit_plan={
            "schema_version": "shorty.edit/v1", "timebase": "clip_relative",
            "source_start": 0.5, "montage_version": 3,
            "intervals": [{"start": 0.0, "end": 2.0, "frame": "typography"}],
        })
