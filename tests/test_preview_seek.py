import os
import subprocess
import tempfile
import unittest
from enum import IntFlag, auto
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from tools.engine.clipping import ExportSettings
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty3_preview_seek import supports_input_seek
from tools.shorty_sdk import LocalProject


class Disposition(IntFlag):
    attached_pic = auto()


def video():
    return SimpleNamespace(
        start_time=0, duration=450450, time_base=Fraction(1, 30000),
        average_rate=Fraction(30000, 1001), codec_context=SimpleNamespace(name="h264"),
        disposition=Disposition(0),
    )


def audio():
    return SimpleNamespace(
        start_time=0, duration=720000, time_base=Fraction(1, 48000),
        sample_rate=48000, codec_context=SimpleNamespace(name="aac"),
    )


class PreviewSeekTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.source = self.root / "source.mp4"

    def test_refuses_incompatible_or_uncertain_metadata(self):
        self.source.touch()
        container = MagicMock()
        container.__enter__.return_value = container
        container.start_time = 0
        container.format.name = "mov,mp4,m4a,3gp,3g2,mj2"
        cases = (
            ("supported", [video()], [audio()], 2, 0, True),
            ("no audio", [video()], [], 1, 0, True),
            ("container starts late", [video()], [audio()], 2, 1, False),
            ("multiple audio streams", [video()], [audio(), audio()], 3, 0, False),
            ("other streams", [video()], [audio()], 3, 0, False),
            ("cover", [SimpleNamespace(**dict(vars(video()), disposition=Disposition.attached_pic))],
             [], 1, 0, False),
            ("AAC unavailable", [video()], [SimpleNamespace(**dict(
                vars(audio()), codec_context=SimpleNamespace(name="mp3"),
            ))], 2, 0, False),
            ("video delayed", [SimpleNamespace(**dict(vars(video()), start_time=1))],
             [audio()], 2, 0, False),
            ("integral seconds unavailable", [SimpleNamespace(**dict(
                vars(video()), time_base=Fraction(1001, 30000),
            ))], [audio()], 2, 0, False),
            ("clock missing", [video()], [SimpleNamespace(**dict(vars(audio()), time_base=None))],
             2, 0, False),
        )
        with patch("av.open", return_value=container) as probe:
            self.assertFalse(supports_input_seek(self.root / "missing.mov"))
            probe.assert_not_called()
            for name, videos, audios, stream_count, origin, expected in cases:
                with self.subTest(name=name):
                    container.start_time = origin
                    container.streams.video = videos
                    container.streams.audio = audios
                    container.streams.__len__.return_value = stream_count
                    self.assertIs(supports_input_seek(self.source), expected)
            probe.side_effect = ValueError("unknown metadata")
            self.assertFalse(supports_input_seek(self.source))

    def test_fractional_preview_matches_decoded_video_and_audio(self):
        try:
            ffmpeg = get_ffmpeg_exe()
        except FileNotFoundError:
            self.skipTest("FFmpeg is required for the preview comparison")

        def run_ffmpeg(*args):
            result = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *args],
                capture_output=True, timeout=40,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            return result.stdout

        run_ffmpeg(
            "-f", "lavfi", "-i", "testsrc2=size=160x96:rate=30000/1001:duration=15",
            "-f", "lavfi", "-i", "sine=frequency=997:sample_rate=48000:duration=15",
            "-c:v", "libx264", "-preset", "ultrafast", "-g", "45",
            "-c:a", "aac", "-threads", "1", str(self.source),
        )
        self.assertTrue(supports_input_seek(self.source))
        local = LocalProject(self.root / "project.json")
        local.create(local.from_source(self.source, 0, 15, output=ExportSettings(96, 160, 30)))
        popen = subprocess.Popen
        commands = []

        def record(command, **kwargs):
            commands.append(command[:])
            return popen(command, **kwargs)

        with patch("tools.shorty3.subprocess.Popen", side_effect=record), patch.dict(
            os.environ, {"SHORTY_PREVIEW_SEEK": "0"},
        ):
            linear = local.preview(12.13789, .83)
        self.assertEqual(len(commands), 1)
        self.assertNotIn("-ss", commands[0])

        commands.clear()
        with patch("tools.shorty3.subprocess.Popen", side_effect=record), patch.dict(
            os.environ, {"SHORTY_PREVIEW_SEEK": "1"},
        ):
            targeted = local.preview(12.13789, .83)
            hit = local.preview(12.13789, .83)
            local.preview(2.13789, .2)
        self.assertTrue(hit["cached"])
        self.assertFalse(targeted["cached"])
        self.assertEqual(hit["outputs"], targeted["outputs"])
        self.assertNotEqual(linear["outputs"], targeted["outputs"])
        self.assertEqual(len(commands), 2)
        cmd = commands[0]
        source_index = cmd.index(str(self.source))
        self.assertEqual(cmd[source_index - 6:source_index], ["-ss", "10", "-an", "-threads", "2", "-i"])
        audio_index = cmd.index(str(self.source), source_index + 1)
        self.assertEqual(cmd[source_index + 1:audio_index], ["-vn", "-threads", "2", "-i"])
        graph = cmd[cmd.index("-filter_complex") + 1]
        self.assertIn("trim=start=2.13789", graph)
        self.assertIn("[3:a]atrim=start=12.13789", graph)
        self.assertNotIn("-ss", commands[1])

        baseline, optimized = linear["outputs"][0], targeted["outputs"][0]
        for stream, codec, format_name in (
            ("0:v:0", "rawvideo", "framehash"),
            ("0:a:0", "pcm_f32le", "f32le"),
        ):
            with self.subTest(stream=stream):
                expected, actual = (
                    run_ffmpeg("-i", path, "-map", stream, "-c", codec, "-threads", "1",
                               "-fps_mode", "passthrough", "-f", format_name, "pipe:1")
                    for path in (baseline, optimized)
                )
                self.assertTrue(expected)
                # Compare without asking unittest to print megabytes of media bytes on failure.
                self.assertTrue(actual == expected, f"Decoded {stream} differs")
