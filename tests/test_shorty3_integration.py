"""Machine-independent media and handoff tests, with no provider or user footage."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import av
import numpy as np

from tools import shorty3
from tools.ffmpeg import get_ffmpeg_exe


class Shorty3Integration(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.path = self.root / "film.json"

    def test_cut_sync_and_history(self):
        # Source is a silent black 5 s section and a white 2 s section with tone.
        source = self.root / "source.mkv"
        subprocess.run(
            [
                get_ffmpeg_exe(),
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                "color=black:s=160x90:d=7:r=24,drawbox=color=white:t=fill:enable='gte(t,5)'",
                "-f",
                "lavfi",
                "-i",
                "sine=f=660:r=48000:d=2,adelay=5000",
                "-c:v",
                "ffv1",
                "-c:a",
                "pcm_s16le",
                str(source),
            ],
            check=True,
        )
        items = [
            {
                "type": "video",
                "media": "a",
                "source_start": src,
                "start": dst,
                "duration": length,
                "audio": True,
                "words": [
                    {"text": "fin", "start": 5.25, "end": 5.75},
                    {"text": "début", "start": 0.5, "end": 0.8},
                ],
            }
            for src, dst, length in [(5, 0, 2), (0, 2, 5)]
        ]
        plan = {
            "schema": "shorty.project/v1",
            "revision": 0,
            "media": [{"id": "a", "path": source.name}],
            "output": {"width": 160, "height": 90, "fps": 24, "encoder": "cpu"},
            "tracks": [{"items": items}],
        }
        shorty3.save(self.path, plan)
        self.assertEqual([w["start"] for w in shorty3.words(plan)], [0.25, 2.5])
        dest = self.root / "result.mp4"
        shorty3.render(plan, self.path, dest)
        with av.open(str(dest)) as container:
            light = [
                float(f.to_ndarray(format="gray").mean())
                for f in container.decode(video=0)
            ]
        with av.open(str(dest)) as container:
            samples = np.concatenate(
                [f.to_ndarray()[0] for f in container.decode(audio=0)]
            )
        self.assertEqual(len(light), 168)
        change = np.flatnonzero(np.array(light) < 100)[0]
        self.assertEqual(change, 48)
        active = np.flatnonzero(np.abs(samples) > 0.02)
        self.assertLess(active[0], 2000)
        self.assertLessEqual(abs(active[-1] / 48000 - change / 24), 1 / 24)
        print(
            f"7s sync: video frame {change}, audio sample {active[-1]}, "
            f"offset {abs(active[-1] / 48 - change * 1000 / 24):.3f} ms"
        )
        candidate = shorty3.load(self.path)
        candidate["brief"] = {"title": "Test révision"}
        shorty3.apply(self.path, candidate, 0, "Modifier le titre")
        with self.assertRaises(ValueError):
            shorty3.apply(self.path, candidate, 0, "Écriture obsolète")
        subprocess.run(
            [
                sys.executable,
                "shorty.py",
                "project",
                "restore",
                str(self.path),
                "0",
                "--revision",
                "1",
            ],
            check=True,
            capture_output=True,
        )
        self.assertEqual(shorty3.load(self.path)["tracks"], plan["tracks"])
        self.assertNotIn("title", shorty3.load(self.path).get("brief", {}))

    def test_mcp_to_cli(self):
        rpc = [
            {
                "jsonrpc": "2.0",
                "id": 1,
                "method": "initialize",
                "params": {
                    "protocolVersion": "2024-11-05",
                    "capabilities": {},
                    "clientInfo": {"name": "local-test", "version": "1"},
                },
            },
            {"jsonrpc": "2.0", "method": "notifications/initialized"},
            {"jsonrpc": "2.0", "id": 2, "method": "tools/list"},
            {
                "jsonrpc": "2.0",
                "id": 3,
                "method": "tools/call",
                "params": {"name": "create", "arguments": {"project": str(self.path)}},
            },
        ]
        out = subprocess.run(
            [sys.executable, "-X", "utf8", "-m", "tools.shorty3_mcp"],
            input="".join(json.dumps(r) + "\n" for r in rpc),
            check=True,
            capture_output=True,
            encoding="utf-8",
            timeout=30,
        )
        responses = [json.loads(x)["result"] for x in out.stdout.splitlines()]
        self.assertIn("restore", [t["name"] for t in responses[1]["tools"]])
        self.assertFalse(responses[2]["isError"])
        other = subprocess.check_output(
            [
                sys.executable,
                "-X",
                "utf8",
                "shorty.py",
                "project",
                "open",
                str(self.path),
            ]
        )
        self.assertEqual(json.loads(other)["revision"], 0)


if __name__ == "__main__":
    unittest.main()
