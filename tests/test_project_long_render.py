import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

from tools import shorty3
from tools.engine.clipping import ExportSettings
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty_sdk import LocalProject


class LongRenderGraphTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)
        self.project_path = self.root / "project.json"
        self.output = self.root / "output.mkv"
        self.partial = self.root / "output.partial.mkv"

    def graph_args(self, command):
        option = next(value for value in command if value in (
            "-/filter_complex", "-filter_complex_script",
        ))
        script = Path(command[command.index(option) + 1])
        self.assertTrue(script.is_absolute())
        self.assertGreater(len(script.read_text(encoding="utf-8")), 16000)
        self.assertLess(len(subprocess.list2cmdline(command)), 4000)
        return option, script

    def large_shape_project(self):
        return {
            "schema": shorty3.SCHEMA,
            "output": {"width": 96, "height": 160, "fps": 12},
            "media": [],
            "tracks": [{"items": [
                {"type": "shape", "start": 0, "duration": .25, "x": n % 96,
                 "y": n % 160, "width": 2, "height": 2, "color": "red"}
                for n in range(230)
            ]}],
        }

    def test_legacy_syntax_only_for_unrecognized_modern_flag(self):
        calls = []

        def run(command, **kwargs):
            option, script = self.graph_args(command)
            calls.append((option, script))
            if len(calls) == 1:
                return Mock(
                    returncode=1,
                    communicate=Mock(return_value=(
                        None, "Unrecognized option '/filter_complex'.\n"
                        "Error splitting the argument list: Option not found\n",
                    )),
                )
            self.partial.write_bytes(b"render")
            return Mock(returncode=0, communicate=Mock(return_value=(None, "")))

        with patch("tools.ffmpeg.get_ffmpeg_exe", return_value="ffmpeg"), patch(
            "tools.shorty3.subprocess.Popen", side_effect=run,
        ):
            shorty3.render(self.large_shape_project(), self.project_path,
                           self.output, _lossless=True)
        self.assertEqual([option for option, _ in calls],
                         ["-/filter_complex", "-filter_complex_script"])
        self.assertEqual(calls[0][1], calls[1][1])
        self.assertFalse(calls[0][1].exists())
        self.assertTrue(self.output.is_file())
        self.assertFalse(self.partial.exists())

    def test_other_failure_is_revealed_and_cleans_files(self):
        calls = []

        def run(command, **kwargs):
            calls.append(self.graph_args(command))
            self.partial.write_bytes(b"incomplete")
            return Mock(
                returncode=1,
                communicate=Mock(return_value=(None, "No such filter: 'invalid'\n")),
            )

        with patch("tools.ffmpeg.get_ffmpeg_exe", return_value="ffmpeg"), patch(
            "tools.shorty3.subprocess.Popen", side_effect=run,
        ):
            with self.assertRaisesRegex(RuntimeError, "No such filter"):
                shorty3.render(self.large_shape_project(), self.project_path,
                               self.output, _lossless=True)
        self.assertEqual([option for option, _ in calls], ["-/filter_complex"])
        self.assertFalse(calls[0][1].exists())
        self.assertFalse(self.partial.exists())
        self.assertFalse(self.output.exists())

    def test_real_long_duo_graph_with_subtitles(self):
        import numpy as np

        try:
            ffmpeg = get_ffmpeg_exe()
        except FileNotFoundError:
            self.skipTest("FFmpeg is required for the long graph render")

        def run_ffmpeg(*args):
            result = subprocess.run(
                [ffmpeg, "-hide_banner", "-loglevel", "error", "-nostdin", *args],
                capture_output=True, timeout=30,
            )
            self.assertEqual(result.returncode, 0, result.stderr.decode(errors="replace"))
            return result.stdout

        if b" ass " not in run_ffmpeg("-filters"):
            self.skipTest("FFmpeg with libass is required for the subtitle overlay")
        source = self.root / "source clip.mkv"
        run_ffmpeg(
            "-f", "lavfi", "-i",
            "color=red:s=384x240:r=12:d=3,"
            "drawbox=x=192:y=0:w=192:h=240:color=blue:t=fill,"
            "drawbox=x=86:y=98:w=20:h=20:color=lime:t=fill",
            "-c:v", "ffv1", "-threads", "1", str(source),
        )
        local = LocalProject(self.project_path)
        project = local.from_source(source, 0, 3, output=ExportSettings(96, 160, 12))
        left_track = [
            [index / 80, .24 + .09 * index / 239, .45 + .003 * (index % 2)]
            for index in range(240)
        ]
        plan = {
            "version": 1,
            "tracks": {"left": left_track, "right": [[0, .75, .45]]},
            "layouts": [[0, "duo"]],
            "overrides": {},
        }
        project = project.with_framing("cut", plan).with_subtitles([
            {"id": "caption", "start": .5, "end": 2.5, "text": "DUO"},
        ], style={"position": "center", "size": 19})
        local.create(project)
        calls = []
        popen = subprocess.Popen

        def record(command, **kwargs):
            option, script = self.graph_args(command)
            graph = script.read_text(encoding="utf-8")
            self.assertIn("2.9875", graph)
            self.assertIn("ass=filename=shorty3-captions.ass", graph)
            calls.append((option, script))
            return popen(command, **kwargs)

        with patch("tools.shorty3.subprocess.Popen", side_effect=record):
            path = self.root / "long graph.mp4"
            local.export(path)
        self.assertEqual(calls[0][0], "-/filter_complex")
        self.assertTrue(all(not script.exists() for _, script in calls))
        data = run_ffmpeg(
            "-i", str(path), "-an", "-threads", "1", "-pix_fmt", "rgb24",
            "-f", "rawvideo", "pipe:1",
        )
        frames = np.frombuffer(data, np.uint8).reshape(-1, 160, 96, 3)
        self.assertEqual(len(frames), 36)

        def marker_x(frame):
            red, green, blue = np.moveaxis(frame[:65], -1, 0)
            _, x = np.where((green > 140) & (red < 90) & (blue < 90))
            self.assertGreater(len(x), 12)
            return x.mean()

        self.assertGreater(marker_x(frames[0]) - marker_x(frames[-1]), 12)
        self.assertGreater((frames[18, 64:96] > 205).all(axis=2).sum(), 10)
