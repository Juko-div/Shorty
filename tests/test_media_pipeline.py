"""Exercise the public CLI with actual video input and inspect the rendered pixels."""

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest

import cv2
import numpy as np

from tools.ffmpeg import get_ffmpeg_exe


ROOT = Path(__file__).resolve().parents[1]


class MediaPipeline(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.scratch = tempfile.TemporaryDirectory(prefix="shorty-tests-")
        cls.addClassCleanup(cls.scratch.cleanup)
        cls.directory = Path(cls.scratch.name)
        cls.source = cls.directory / "conversation.mp4"
        cls.broll = cls.directory / "example.mp4"
        cls.ffmpeg(
            "-f", "lavfi", "-i",
            "color=red:s=640x360:r=12:d=5,drawbox=x=320:y=0:w=320:h=360:color=blue:t=fill",
            "-f", "lavfi", "-i", "sine=f=440:r=44100:d=5",
            "-c:v", "libx264", "-c:a", "aac", str(cls.source),
        )
        cls.write_broll("green")
        cls.transcript = cls.directory / "transcript.json"
        cls.transcript.write_text(json.dumps({
            "duration": 5.0, "language": "en",
            "segments": [{"start": 0.8, "end": 4.3, "text": "A visual editing fixture",
                          "words": [{"word": word, "start": start, "end": start + 0.25}
                                    for word, start in zip(("A", "visual", "editing", "fixture"), (0.8, 1.8, 2.8, 4.0))]}],
        }), encoding="utf-8")
        cls.approved = cls.directory / "plan.json"
        cls.edit = cls.directory / "edit.json"
        cls.output = cls.directory / "output" / "example"

    @staticmethod
    def ffmpeg(*args):
        subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", *args], check=True, capture_output=True)

    @classmethod
    def write_broll(cls, color):
        cls.ffmpeg("-f", "lavfi", "-i", f"color={color}:s=320x180:r=12:d=1",
                   "-c:v", "libx264", str(cls.broll))

    def run_cli(self, *args):
        return subprocess.run(
            [sys.executable, str(ROOT / "shorty.py"), *map(str, args)], cwd=self.directory,
            capture_output=True, text=True, encoding="utf-8", timeout=120,
            env={**os.environ, "PYTHONUTF8": "1", "HF_HUB_OFFLINE": "1"},
        )

    def write_plan(self, intervals):
        self.edit.write_text(json.dumps({
            "schema_version": "shorty.edit/v1", "timebase": "clip_relative",
            "source_start": 0.5, "intervals": intervals,
        }), encoding="utf-8")
        self.approved.write_text(json.dumps({
            "schema_version": "shorty.curation/v1", "status": "approved",
            "reviewer": {"name": "integration fixture", "role": "shortform-curator"},
            "source_path": str(self.source), "transcript_path": self.transcript.name,
            "transcript_sha256": hashlib.sha256(self.transcript.read_bytes()).hexdigest(),
            "clips": [{
                "start": 0.5, "end": 4.5, "hook_title": "Two source colors",
                "selection_method": "semantic_subagent", "title_reason": "Fixture label.",
                "local_idea": "A red and blue source.", "payoff": "The composition changes.",
                "ending_reason": "The fixture has a stable finish.", "closure_kind": "complete",
                "requires_external_context": False, "cuts_required_response": False,
                "edit_plan": self.edit.name,
            }],
        }), encoding="utf-8")

    def render(self, *extra):
        return self.run_cli(
            "batch", self.source, "--clips", self.approved, "--mode", "full",
            "--encoder", "cpu", "--no-subs", "--no-title", "--out-dir", self.output, *extra,
        )

    def pixels(self, clip, timestamp):
        cap = cv2.VideoCapture(str(clip))
        try:
            cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)
            ok, frame = cap.read()
            self.assertTrue(ok, f"Frame could not be decoded at {timestamp}s")
            self.assertEqual(frame.shape[:2], (1920, 1080))
            return frame[450, 540].tolist(), frame[1440, 540].tolist()
        finally:
            cap.release()

    def test_batch_follows_shot_split_and_broll_timeline(self):
        self.write_broll("green")
        self.write_plan([
            {"start": 0, "end": 1, "frame": "focus", "x": 0.25, "track": [[0.10, 0.25], [0.75, 0.75]]},
            {"start": 1, "end": 2, "frame": "split", "x": 0.25, "second_x": 0.75},
            {"start": 2, "end": 3, "frame": "broll", "media": self.broll.name, "motion": "pan_right"},
            {"start": 3, "end": 4, "frame": "focus", "x": 0.75},
        ])
        result = self.render()
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        clip, = self.output.glob("*.mp4")
        for timestamp, expected in ((0.2, (2, 2)), (0.85, (0, 0)), (1.5, (2, 0)), (2.5, (1, 1)), (3.5, (0, 0))):
            with self.subTest(timestamp=timestamp):
                self.assertEqual(tuple(pixel.index(max(pixel)) for pixel in self.pixels(clip, timestamp)), expected)
        result = self.run_cli("qa", self.output, "--json")
        report = json.loads(result.stdout)
        self.assertTrue(report["passed"], report)
        self.assertAlmostEqual(report["clips"][0]["metrics"]["duration"], 4.0, delta=0.1)

        reused = self.render("--skip-existing")
        self.assertEqual(reused.returncode, 0, reused.stdout + reused.stderr)
        self.assertIn("déjà conforme au manifeste", reused.stdout)

        # Changing the B-roll bytes must invalidate reuse and change rendered pixels.
        self.write_broll("yellow")
        result = self.render("--skip-existing")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        top, _ = self.pixels(clip, 2.5)
        self.assertGreater(top[2], 140)
        self.assertGreater(top[1], 140)

    def test_panels_then_typography_mask_source_and_keep_audio(self):
        self.write_plan([
            {"start": 0, "end": 2, "frame": "panels", "x": 0.75, "seam": 0.5},
            {"start": 2, "end": 4, "frame": "typography"},
        ])
        edit = json.loads(self.edit.read_text(encoding="utf-8"))
        edit["montage_version"] = 3
        self.edit.write_text(json.dumps(edit), encoding="utf-8")
        output = self.directory / "output" / "montage"
        r = self.run_cli(
            "batch", self.source, "--clips", self.approved, "--clip-index", "1", "--mode", "full",
            "--encoder", "cpu", "--sub-template", "simple", "--force-subs", "--no-title", "--out-dir", output,
        )
        self.assertEqual(r.returncode, 0, r.stdout + r.stderr)
        clip, = output.glob("*.mp4")
        top, bottom = self.pixels(clip, 1.3)
        self.assertGreater(top[0], 140)
        self.assertGreater(bottom[2], 140)
        top, bottom = self.pixels(clip, 2.4)
        self.assertLess(max(top + bottom), 55)
        cap = cv2.VideoCapture(str(clip))
        try:
            cap.set(cv2.CAP_PROP_POS_MSEC, 2400)
            ok, frame = cap.read()
            self.assertTrue(ok)
            self.assertGreater(np.count_nonzero(np.min(frame[810:1110], axis=2) > 140), 100)
        finally:
            cap.release()
        report = json.loads(self.run_cli("qa", output, "--json").stdout)
        self.assertTrue(report["passed"], report)

    def test_replaced_source_with_same_path_is_rejected(self):
        from shutil import copyfile

        self.write_plan([{"start": 0, "end": 4, "frame": "auto"}])
        replacement = self.directory / "replacement.mp4"
        copyfile(self.source, replacement)
        data = json.loads(self.approved.read_text(encoding="utf-8"))
        data["source_path"] = str(replacement)
        data["source_sha256"] = hashlib.sha256(replacement.read_bytes()).hexdigest()
        self.approved.write_text(json.dumps(data), encoding="utf-8")
        with replacement.open("ab") as stream:
            stream.write(b"changed")

        check = self.run_cli("curate-check", self.approved, "--video", replacement, "--json")
        report = json.loads(check.stdout)
        self.assertFalse(report["valid"])
        self.assertIn("SOURCE_HASH_MISMATCH", [item["code"] for item in report["diagnostics"]])
        run = self.run_cli("batch", replacement, "--clips", self.approved, "--no-subs", "--json")
        self.assertNotEqual(run.returncode, 0)
        self.assertIn("Vidéo source modifiée", run.stdout)

    def test_invalid_edit_cannot_reach_ffmpeg(self):
        self.write_plan([{"start": 0, "end": 1, "frame": "wide"},
                         {"start": 2, "end": 4, "frame": "auto"}])
        result = self.run_cli("curate-check", self.approved, "--video", self.source, "--json")
        report = json.loads(result.stdout)
        self.assertFalse(report["valid"])
        self.assertIn("INVALID_EDIT_PLAN", [item["code"] for item in report["diagnostics"]])
        result = self.render("--json")
        self.assertNotEqual(result.returncode, 0)
        self.assertIn("sans trou", result.stdout)

    def test_director_handoff_contains_clip_relative_visual_evidence(self):
        self.write_plan([{"start": 0, "end": 4, "frame": "auto"}])
        result = self.run_cli("prepare-captions", self.approved, "--video", self.source, "--style", "motion", "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout)
        entry, = report["clips"]
        self.assertEqual(entry["edit_plan_reference"], "editorial/edit_01.json")
        handoff = json.loads(Path(entry["words_file"]).read_text(encoding="utf-8"))
        self.assertEqual(handoff["source_start"], 0.5)
        evidence, = handoff["visual_evidence"]
        self.assertEqual((evidence["start"], evidence["end"]), (0.0, 4.0))
        self.assertIsNone(evidence["speaker"])
        self.assertAlmostEqual(handoff["words"][0]["start"], 0.3)

    def test_compact_shortens_silences(self):
        from tools.ffmpeg import get_video_metadata

        short = self.directory / "compact.mp4"
        result = self.run_cli("compact", self.source, "--transcript", self.transcript, "--threshold", 0.6, "--keep", 0.2, "--output", short, "--json")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        report = json.loads(result.stdout[result.stdout.index("{"):])
        self.assertLess(report["duration"], 4.5)
        self.assertAlmostEqual(get_video_metadata(short)["duration"], report["duration"], delta=0.15)
        self.assertEqual(list(self.directory.glob(".*.part.mp4")), [])

    def test_audio_extraction_preserves_source_pts_gap(self):
        import wave

        from tools.transcriber import extract_audio

        source = self.directory / "audio-gap.mkv"
        extracted = self.directory / "audio-gap.wav"
        self.ffmpeg(
            "-f", "lavfi", "-i", "color=s=160x90:r=10:d=3",
            "-f", "lavfi", "-i", "sine=frequency=400:sample_rate=16000:duration=3",
            "-af", "aselect=not(between(t\\,0.8\\,1.8))",
            "-c:v", "libx264", "-c:a", "pcm_s16le", str(source),
        )
        with wave.open(extract_audio(source, extracted), "rb") as wav:
            self.assertEqual(wav.getframerate(), 16000)
            signal = np.frombuffer(wav.readframes(wav.getnframes()), dtype="<i2")
        self.assertAlmostEqual(len(signal) / 16000, 3, delta=0.05)
        self.assertLess(np.max(np.abs(signal[16000:26000])), 10)
        self.assertGreater(np.max(np.abs(signal[32000:])), 200)

    def test_actual_offline_speech_decoding(self):
        source = ROOT / "input" / "Pizza_Kiss16x9.mp4"
        cache = Path.home() / ".cache" / "huggingface" / "hub" / "models--Systran--faster-whisper-small"
        if not source.is_file() or not (cache / "snapshots").exists():
            self.skipTest("Cet essai requiert Pizza Kiss et le modèle small déjà disponible localement.")
        transcript = self.directory / "speech.json"
        result = self.run_cli("transcribe", source, "--output", transcript, "--prompt", "Campus Drivers, pizza")
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        data = json.loads(transcript.read_text(encoding="utf-8"))
        self.assertEqual(data["language"], "fr")
        words = [w for segment in data["segments"] for w in segment["words"]]
        self.assertGreater(len(words), 20)
        self.assertTrue(any("pizza" in w["word"].casefold() for w in words))
        self.assertTrue(all(0 <= w["start"] < w["end"] <= data["duration"] for w in words))

    def correct_duo(self, clip):
        """A revision is a clip like the others: it can be shown and corrected."""
        edits = self.directory / "edits.json"
        edits.write_text(json.dumps([{"action": "set-effect", "effect": "frame.duo", "settings": {"background": "ffffff"}},
                                     {"action": "move-cut", "start": 1.5}]), encoding="utf8")
        result = self.run_cli("clip", "edit", clip, "--edits", edits)
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        new = Path(json.loads(result.stdout)["clip"])
        import av

        def band(path, second):
            with av.open(str(path)) as media:
                return next(frame for frame in media.decode(video=0) if frame.time >= second).to_ndarray(format="gray")

        self.assertGreater(band(new, 0.5)[900:1020].mean(), 230)
        # The caption of the first two seconds is now read one second earlier.
        self.assertGreater(band(new, 0.5)[1600:].max() - band(new, 1.5)[1600:].max(), 60)

        def sound(path):
            with av.open(str(path)) as media:
                return np.concatenate([frame.to_ndarray().mean(0) for frame in media.decode(audio=0)])

        old, heard = sound(clip), sound(new)
        rate = 44100
        self.assertLess(np.abs(old[rate + 4410:2 * rate] - heard[4410:rate]).mean(), 0.005)
        longer = self.run_cli("clip", "edit", clip, "--end", 4.9)
        self.assertEqual(json.loads(longer.stdout)["error"]["code"], "not_analysed")

    def test_corrected_duo_uses_parent_audio_and_tracks_revision(self):
        from tools.manifest import build_clip_identity, get_manifest_path, write_export_manifest

        self.write_plan([])
        data = json.loads(self.approved.read_text(encoding="utf8"))
        clip = data["clips"][0]
        del clip["edit_plan"]
        # A verified, full-length parent lets us test a 500 ms audio offset.
        parent = self.directory / "parent.mp4"
        parent.write_bytes(self.source.read_bytes())
        identity = build_clip_identity(self.source, 0, 5, None, {"loudnorm": True})
        write_export_manifest(parent, identity)
        subtitles = self.directory / "corrected.ass"
        subtitles.write_text(
            "[Script Info]\nScriptType: v4.00+\nPlayResX: 1080\nPlayResY: 1920\n"
            "[Events]\nFormat: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text\n"
            "Dialogue: 0,0:00:00.00,0:00:02.00,Default,,0,0,0,,TEST\n", encoding="utf8")
        clip["duo_revision"] = dict(parent=parent.name, captions=subtitles.name, gap=200,
                                    background="201721", top=[0, 0, 320, 360], bottom=[320, 0, 320, 360])
        self.approved.write_text(json.dumps(data), encoding="utf8")
        dest = self.directory / "output" / "corrected"
        command = ("batch", self.source, "--clips", self.approved, "--mode", "split", "--encoder",
                   "cpu", "--sub-template", "simple", "--no-title", "--skip-existing", "--out-dir", dest)
        first = self.run_cli(*command)
        self.assertEqual(first.returncode, 0, first.stdout + first.stderr)
        out, = dest.glob("*.mp4")
        top, bottom = self.pixels(out, 1)
        self.assertGreater(top[2], 200)
        self.assertGreater(bottom[0], 200)
        manifest = get_manifest_path(out)
        before = json.loads(manifest.read_text(encoding="utf8"))
        revision = before["render_params"]["preparation"]["duo_revision"]
        self.assertEqual(revision["audio_start"], .5)
        self.assertEqual(revision["parent_hash"], hashlib.sha256(parent.read_bytes()).hexdigest())
        self.assertEqual(self.run_cli("qa", dest, "--json").returncode, 0)
        self.correct_duo(out)
        subtitles.write_text(subtitles.read_text(encoding="utf8").replace("TEST", "NEW"), encoding="utf8")
        second = self.run_cli(*command)
        self.assertEqual(second.returncode, 0, second.stdout + second.stderr)
        after = json.loads(manifest.read_text(encoding="utf8"))
        self.assertNotEqual(before["identity_hash"], after["identity_hash"])
        self.assertNotEqual(before["export"]["sha256"], after["export"]["sha256"])
        parent.write_bytes(b"broken")
        self.assertNotEqual(self.run_cli(*command).returncode, 0)

    def test_motion_captions_survive_validation_and_render(self):
        from tools.motion_subtitles import MotionPlanner

        self.write_plan([{"start": 0, "end": 4, "frame": "focus", "x": 0.25}])
        words = [{"word": word, "start": 0.45 + i * 0.3, "end": 0.70 + i * 0.3}
                 for i, word in enumerate(("Look", "at", "this", "example."))]
        captions = MotionPlanner().plan_from_words(words)
        captions.update(style="motion", timebase="clip_relative", source_start=0.5)
        caption_file = self.directory / "captions.json"
        caption_file.write_text(json.dumps(captions), encoding="utf-8")
        plan = json.loads(self.approved.read_text(encoding="utf-8"))
        plan["clips"][0]["editorial_plan"] = caption_file.name
        self.approved.write_text(json.dumps(plan), encoding="utf-8")
        destination = self.directory / "output" / "motion"
        result = self.run_cli(
            "batch", self.source, "--clips", self.approved, "--mode", "full",
            "--encoder", "cpu", "--sub-template", "motion", "--force-subs",
            "--no-title", "--out-dir", destination,
        )
        self.assertEqual(result.returncode, 0, result.stdout + result.stderr)
        clip, = destination.glob("*.mp4")
        import av
        with av.open(str(clip)) as media:
            self.assertTrue(media.streams.audio)
            self.assertIn("libx264", media.streams.video[0].metadata.get("encoder", ""))
        cap = cv2.VideoCapture(str(clip))
        try:
            cap.set(cv2.CAP_PROP_POS_MSEC, 1000)
            ok, frame = cap.read()
            self.assertTrue(ok)
            self.assertGreater(np.count_nonzero(np.min(frame, axis=2) > 180), 100)
        finally:
            cap.release()
