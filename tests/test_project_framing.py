import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.engine.clipping import ExportSettings, MediaAsset
from tools.engine.framing import video
from tools.engine.project import Project
from tools.engine.subtitles import subtitle_track
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty_sdk import LocalProject


def duo_plan():
    return {
        "version": 1,
        "tracks": {
            "left": [[0, .25, .40], [2, .33, .60]],
            "right": [[0, .75, .60], [2, .68, .40]],
        },
        "layouts": [[0, "duo"]],
        "overrides": {},
    }


class FramingModelTests(unittest.TestCase):
    def test_interval_edits_preserve_other_decisions(self):
        source = MediaAsset("unused.mp4", "", True)
        project = Project.from_clip(source.extract(.5, 3)).with_subtitles([
            {"id": "line", "start": .25, "end": 2, "text": "DUO"},
        ])
        plan = duo_plan()
        base = project.with_framing("cut", plan)
        locked = base.edit_framing("cut", subject="left", start=0, end=2, x=0, y=1)
        locked = locked.edit_framing("cut", subject="right", start=0, end=2, x=1, y=0)
        changed = locked.edit_framing("cut", subject="left", start=.5, end=1.5)
        changed = changed.edit_framing("cut", mode="left", start=1, end=1.5)
        document = changed.to_document()
        framing = video(document, "cut")["framing"]
        self.assertEqual(framing["overrides"], {
            "left": [[0, .5, 0, 1], [1.5, 2, 0, 1]],
            "right": [[0, 2, 1, 0]],
        })
        self.assertEqual(framing["tracks"], plan["tracks"])
        self.assertEqual(framing["layouts"], [[0, "duo"], [1, "left"], [1.5, "duo"]])
        self.assertEqual(subtitle_track(document), subtitle_track(project.to_document()))
        self.assertEqual(video(base.to_document(), "cut")["framing"], plan)
        for edit in (
            {"mode": "solo"},
            {"subject": "solo", "x": .5, "y": .5},
            {"subject": "left", "x": 1.1, "y": 0},
            {"subject": "left", "x": .5},
            {"subject": "left", "start": 2, "end": 2},
            {"mode": "right", "end": 3},
        ):
            with self.subTest(edit=edit), self.assertRaises(ValueError):
                changed.edit_framing("cut", **edit)


class FramingRenderTests(unittest.TestCase):
    width = 96
    height = 160
    fps = 12

    def setUp(self):
        import numpy as np

        self.np = np
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.ffmpeg = shutil.which(get_ffmpeg_exe())
        if not self.ffmpeg:
            self.skipTest("FFmpeg is required for the framing render")
        filters = self.run_ffmpeg("-filters").decode()
        if " ass " not in filters:
            self.skipTest("FFmpeg with libass is required for the subtitle overlay")
        self.source = self.root / "source.mkv"
        # Static landmarks make changes in the crop origin independently measurable.
        source_filter = (
            "color=red:s=384x240:r=12:d=3,"
            "drawbox=x=192:y=0:w=192:h=240:color=blue:t=fill,"
            "drawbox=x=86:y=98:w=20:h=20:color=lime:t=fill,"
            "drawbox=x=278:y=98:w=20:h=20:color=yellow:t=fill"
        )
        self.run_ffmpeg(
            "-f", "lavfi", "-i", source_filter,
            "-f", "lavfi", "-i", "sine=frequency=1000:sample_rate=48000:duration=3",
            "-c:v", "ffv1", "-c:a", "pcm_s16le", "-threads", "1", str(self.source),
        )
        self.local = LocalProject(self.root / "project.json")
        self.base = self.local.create(self.local.from_source(
            self.source, .5, 3, output=ExportSettings(self.width, self.height, self.fps),
        ))

    def run_ffmpeg(self, *args):
        result = subprocess.run(
            [self.ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *args],
            capture_output=True, timeout=30,
        )
        self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
        return result.stdout

    def read_video(self, path):
        data = self.run_ffmpeg(
            "-i", str(path), "-an", "-threads", "1", "-f", "rawvideo",
            "-pix_fmt", "rgb24", "pipe:1",
        )
        return self.np.frombuffer(data, self.np.uint8).reshape(-1, self.height, self.width, 3)

    def read_audio(self, path):
        data = self.run_ffmpeg(
            "-i", str(path), "-map", "0:a:0", "-ac", "1", "-ar", "48000",
            "-f", "f32le", "pipe:1",
        )
        return self.np.frombuffer(data, "<f4")

    def marker(self, frame, side):
        panel = frame[:80] if side == "left" else frame[80:]
        r, g, b = self.np.moveaxis(panel, -1, 0)
        pixels = (g > 140) & (b < 90)
        pixels &= (r < 90) if side == "left" else (r > 140)
        y, x = self.np.where(pixels)
        self.assertGreater(len(x), 12, f"Missing {side} marker")
        return self.np.array([x.mean(), y.mean()])

    def caption_pixels(self, frame):
        center = self.height // 2
        return (frame[center - 18:center + 18] > 205).all(axis=2)

    def caption(self, frame):
        y, x = self.np.where(self.caption_pixels(frame))
        self.assertGreater(len(x), 10, "Missing white subtitle")
        self.assertAlmostEqual(x.mean(), self.width / 2, delta=5)
        self.assertAlmostEqual(y.mean(), 18, delta=9)

    def assert_color(self, pixel, channel):
        self.assertGreater(int(pixel[channel]), 140)
        self.assertTrue(all(int(v) < 90 for n, v in enumerate(pixel) if n != channel))

    def test_duo_render_window_and_targeted_restore(self):
        # Isolate rendering from detector weights and personally identifying input.
        with patch("tools.face_tracks.observe", return_value=duo_plan()) as observe:
            tracked = self.local.track_faces(revision=self.base.revision, duo=True)
        observe.assert_called_once_with(self.source, .5, 2.5, True)
        baseline_path = self.root / "baseline.mp4"
        self.local.export(baseline_path)
        baseline = self.read_video(baseline_path)
        self.assertEqual(len(baseline), 30)

        first = baseline[0]
        later = baseline[24]
        left_delta = self.marker(later, "left") - self.marker(first, "left")
        right_delta = self.marker(later, "right") - self.marker(first, "right")
        self.assertTrue((left_delta < -8).all(), left_delta)
        self.assertTrue((right_delta > 8).all(), right_delta)

        subtitles = self.local.replace_subtitles(
            [{"id": "line", "start": .25, "end": 2, "text": "DUO"}],
            revision=tracked.revision,
        )
        styled = self.local.style_subtitles(
            revision=subtitles.revision, position="center", size=19, outline=2,
        )
        solo = self.local.edit_framing(revision=styled.revision, mode="left", start=1, end=1.5)
        locked = self.local.edit_framing(
            revision=solo.revision, subject="left", start=.5, end=1, x=0, y=0,
        )
        current_path = self.root / "framed.mp4"
        self.local.export(current_path)
        current = self.read_video(current_path)
        self.assertEqual(len(current), len(baseline))
        for index, bottom_channel in ((11, 2), (12, 0), (17, 0), (18, 2)):
            with self.subTest(frame=index):
                frame = current[index]
                self.assert_color(frame[3, 4], 0)
                self.assert_color(frame[-4, 65], bottom_channel)
                self.assert_color(frame[79, 4], 0)
                self.assert_color(frame[80, 83], bottom_channel)
                self.caption(frame)
        for index in (2, 24):
            with self.subTest(caption_absent_at_frame=index):
                self.assertLess(self.caption_pixels(current[index]).sum(), 5)

        self.np.testing.assert_allclose(self.marker(current[5], "left"),
                                        self.marker(baseline[5], "left"), atol=1)
        self.assertGreater(self.marker(current[9], "left")[1],
                           self.marker(baseline[9], "left")[1] + 15)
        self.np.testing.assert_allclose(self.marker(current[9], "right"),
                                        self.marker(baseline[9], "right"), atol=2)
        self.np.testing.assert_allclose(self.marker(current[19], "left"),
                                        self.marker(baseline[19], "left"), atol=2)

        source = self.read_audio(self.source)[24000:144000]
        audio = self.read_audio(current_path)
        self.assertAlmostEqual(len(audio) / 48000, 2.5, delta=1024 / 48000)
        reference_rms = self.np.std(source[4800:-4800])
        self.assertGreater(reference_rms, .05)
        self.assertAlmostEqual(self.np.std(audio[4800:115200]), reference_rms, delta=.012)
        self.np.testing.assert_array_equal(audio, self.read_audio(baseline_path))

        preview = self.local.preview(.75, 1)
        preview_frames = self.read_video(Path(preview["outputs"][0]))
        self.assertEqual(len(preview_frames), 12)
        for index in (0, 3, 9):
            self.caption(preview_frames[index])
            difference = preview_frames[index].astype("int16") - current[index + 9]
            self.assertLess(self.np.abs(difference).mean(), 7, f"Window frame {index}")

        unlocked = self.local.edit_framing(
            revision=locked.revision, subject="left", start=.5, end=1,
        )
        self.assertEqual(unlocked.to_document()["tracks"], solo.to_document()["tracks"])
        unlocked_preview = self.local.preview(.75, .25)
        unlocked_frame = self.read_video(Path(unlocked_preview["outputs"][0]))[0]
        self.np.testing.assert_allclose(self.marker(unlocked_frame, "left"),
                                        self.marker(baseline[9], "left"), atol=2)
        self.caption(unlocked_frame)

        edited = self.local.update_subtitle("line", revision=unlocked.revision, text="LOCAL")
        restored = self.local.restore_framing(tracked.revision, revision=edited.revision)
        reopened = self.local.open().to_document()
        self.assertEqual(reopened, restored.to_document())
        self.assertEqual(video(reopened, "cut"), video(tracked.to_document(), "cut"))
        self.assertEqual(subtitle_track(reopened), subtitle_track(edited.to_document()))
