"""Exercise editable local projects using a short synthetic video and tone."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import av
import numpy as np

from tools import shorty3
from tools.engine.clipping import ExportSettings
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty_sdk import LocalProject


REPO = Path(__file__).resolve().parents[1]


class ProjectEditTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        self.root = Path(work.name)
        self.source = self.root / "source.mkv"
        self.local = LocalProject(self.root / "clip.json")
        subprocess.run(
            [
                get_ffmpeg_exe(), "-nostdin", "-v", "error", "-f", "lavfi", "-i",
                "color=black:s=160x240:r=24:d=3,drawbox=color=0x202020:t=fill:enable='gte(t,1)'",
                "-f", "lavfi", "-i", "sine=f=660:r=48000:d=2,adelay=1000",
                "-c:v", "ffv1", "-c:a", "pcm_s16le", str(self.source),
            ],
            check=True, capture_output=True, timeout=30,
        )

    def cli(self, *args, exit_code=0):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "shorty.py", "project", *map(str, args)],
            cwd=REPO, capture_output=True, encoding="utf-8", timeout=45,
        )
        self.assertEqual(result.returncode, exit_code, result.stderr + result.stdout)
        return json.loads(result.stdout)

    def create_cut(self):
        clip = self.local.from_source(
            self.source, 1, 3, output=ExportSettings(width=160, height=240, fps=24),
            words=[
                {"word": "before", "start": 0.2, "end": 0.4},
                {"word": "First", "start": 1.25, "end": 1.375},
                {"word": "cue", "start": 1.375, "end": 1.5},
                {"word": "Second", "start": 2.25, "end": 2.5},
            ],
        )
        return self.local.create(clip.with_title("title", "Draft", duration=0.5))

    def test_cli_creates_and_updates_title_readable_by_sdk(self):
        path = self.local.path
        args = (
            "from-clip", path, self.source, "--start", 1, "--end", 3,
            "--title", "Draft", "--title-duration", 0.5,
        )
        self.assertEqual(self.cli(*args)["revision"], 0)
        base = self.local.open().to_document()
        self.assertEqual(self.cli("open", path)["project_data"], base)
        item = base["tracks"][0]["items"][0]
        self.assertEqual((item["source_start"], item["start"], item["duration"]), (1, 0, 2))
        self.assertTrue(item["audio"])
        self.assertEqual(base["media"][0]["sha256"], shorty3.sha256(self.source))
        self.assertEqual(self.cli("validate", path)["duration"], 2)
        self.assertEqual(self.cli(*args, exit_code=2)["state"], "failed")
        self.assertEqual(self.local.open().to_document(), base)

        edit = ("update-title", path, "--target", "title", "--text", "Révisé", "--duration", 1)
        self.assertEqual(self.cli(*edit, "--revision", 0)["revision"], 1)
        reopened = LocalProject(path).open()
        self.assertEqual(reopened.to_document()["tracks"][0], base["tracks"][0])
        title = reopened.to_document()["tracks"][1]["items"][0]
        self.assertEqual((title["text"], title["duration"]), ("Révisé", 1))
        self.assertIn("title", [item["target"] for item in self.local.inspect(0.75, 0.25)["items"]])
        self.assertNotIn("title", [item["target"] for item in self.local.inspect(1, 0.25)["items"]])
        self.assertEqual(self.cli(*edit, "--revision", 1)["revision"], 1)
        self.assertIn("REVISION_CONFLICT", self.cli(*edit, "--revision", 0, exit_code=2)["error"])
        with self.assertRaisesRegex(ValueError, "TITLE_OUTSIDE_CUT"):
            self.local.update_title("title", revision=1, duration=3)
        self.assertEqual(self.local.open().to_document(), reopened.to_document())
        restored = self.local.restore(0, revision=1).to_document()
        self.assertEqual(restored, dict(base, revision=2, last_change="Restauration 0"))

    def test_subtitle_revision_preserves_independent_title(self):
        initial = self.create_cut().to_document()
        path = self.local.path
        self.assertEqual(self.cli("subtitles", "generate", path, "--revision", 0)["revision"], 1)
        original = self.local.list_subtitles()
        first, second = original["items"]
        self.assertEqual((first["text"], first["start"], first["end"]), ("First cue", 0.25, 0.5))
        page = self.cli("subtitles", "list", path, "--limit", 1, "--offset", 1)
        self.assertEqual(page["items"], [second])
        self.assertIsNone(page["next_offset"])
        self.assertEqual(self.local.list_subtitles(limit=1)["next_offset"], 1)
        edited = self.local.update_subtitle(first["id"], revision=1, text="Corrigé", end=0.75)
        self.assertEqual(edited.revision, 2)
        self.assertEqual(self.cli(
            "subtitles", "style", path, "--revision", 2, "--preset", "bold",
            "--position", "top", "--animation", "pop", "--color", "#00FF00",
        )["revision"], 3)
        self.assertEqual(self.cli("subtitles", "hide", path, "--revision", 3)["revision"], 4)

        hidden = LocalProject(path).list_subtitles()
        self.assertEqual(hidden["items"], [dict(first, text="Corrigé", end=0.75), second])
        self.assertEqual(hidden["style"], dict(original["style"], enabled=False, preset="bold",
                                              size=72, outline=5, position="top",
                                              animation="pop", color="#00FF00"))
        self.assertEqual(self.local.open().to_document()["tracks"][:2], initial["tracks"])
        self.assertEqual(self.local.update_title("title", revision=4, text="New title").revision, 5)
        self.assertEqual(self.cli("subtitles", "restore", path, 1, "--revision", 5)["revision"], 6)
        restored = self.local.list_subtitles()
        self.assertEqual((restored["items"], restored["style"]), (original["items"], original["style"]))
        self.assertEqual(self.local.restore_subtitles(0, revision=6).revision, 7)
        self.assertEqual(self.local.list_subtitles()["items"], [])
        self.assertIsNone(self.local.list_subtitles()["style"])
        self.assertEqual(self.local.inspect(0, 0.25)["items"][1]["text"], "New title")

    def test_invalid_subtitle_edits_are_atomic(self):
        self.create_cut()
        cue = {"id": "a", "start": 0.5, "end": 1.25, "text": "First"}
        self.local.replace_subtitles([cue], revision=0)
        path = self.local.path
        snapshot = path.read_bytes()
        invalid_cues = (
            [dict(cue, end=2.25)],
            [dict(cue, id="title")],
            [dict(cue, start=float("nan"))],
            [cue, dict(cue, id="b", start=1, end=1.5)],
        )
        for cues in invalid_cues:
            with self.subTest(cues=cues), self.assertRaises(ValueError):
                self.local.replace_subtitles(cues, revision=1)
        with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
            self.local.update_subtitle("a", revision=0, text="Stale")
        self.assertEqual(self.cli(
            "subtitles", "style", path, "--revision", 1, "--color", "green", exit_code=2,
        )["state"], "failed")
        self.assertEqual(path.read_bytes(), snapshot)
        self.assertEqual(self.cli("history", path)["versions"], [0])

    def test_render_and_mid_cue_preview_preserve_overlay_phase_and_audio(self):
        self.create_cut()
        self.local.replace_subtitles(
            [{"start": 0.5, "end": 1.5, "text": "CAPTION"}], revision=0,
        )
        self.local.style_subtitles(
            revision=1, animation="fade", color="#00FF00", size=26, outline=0,
        )
        path = self.local.path
        self.assertEqual(self.cli("validate", path)["state"], "valid")
        dest = self.root / "export.mp4"
        self.local.export(dest)
        frames = self.frames(dest)
        self.assertEqual(len(frames), 48)
        self.assertGreater(frames[0][:65].max(), 150)  # White title.
        self.assertLess(frames[12][:65].max(), 60)   # Title's exclusive end.
        self.assertTrue(18 < int(frames[24][100, 5].mean()) < 45)  # Source after the cut.
        green = self.green
        self.assertLess(green(frames[11]), 20)  # Before the cue.
        self.assertGreater(green(frames[18]), 100)  # Fully visible.
        self.assertLess(green(frames[13]), green(frames[18]) - 30)  # Fade-in.
        self.assertLess(green(frames[37]), 20)  # After the cue.

        preview = self.cli("review", path, "--start", 0.75, "--duration", 0.5)
        self.assertEqual(preview["revision"], 2)
        selected = self.frames(preview["outputs"][0])
        self.assertEqual(len(selected), 12)
        self.assertGreater(green(selected[0]), 100)  # Fade-in must not restart.
        self.assertLess(abs(green(selected[0]) - green(frames[18])), 35)

        self.local.set_subtitles_enabled(False, revision=2)
        hidden = self.local.preview(0.75, 0.5)
        self.assertNotEqual(hidden["outputs"], preview["outputs"])
        self.assertLess(green(self.frames(hidden["outputs"][0])[0]), 20)
        active_audio = self.samples(preview["outputs"][0])
        hidden_audio = self.samples(hidden["outputs"][0])
        np.testing.assert_array_equal(active_audio, hidden_audio)
        audio = self.samples(dest)
        self.assertGreater(len(audio), 95000)
        self.assertGreater(np.abs(audio[:2000]).max(), 0.03)
        self.assertGreater(np.abs(audio[90000:94000]).max(), 0.03)

    @staticmethod
    def frames(path):
        with av.open(str(path)) as container:
            return [frame.to_ndarray(format="rgb24") for frame in container.decode(video=0)]

    @staticmethod
    def green(frame):
        bottom = frame[150:].astype(np.int16)
        return int((bottom[..., 1] - bottom[..., 0]).max())

    @staticmethod
    def samples(path):
        with av.open(str(path)) as container:
            return np.concatenate([frame.to_ndarray()[0] for frame in container.decode(audio=0)])
