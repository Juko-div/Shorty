import json
import math
import struct
import subprocess
import sys
import tempfile
import unittest
import wave
from pathlib import Path

import av
import numpy as np
from PIL import Image

from tools import shorty3


class MotionTests(unittest.TestCase):
    def test_window_preserves_motion_and_fades(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            Image.new("RGBA", (20, 20), "red").save(root / "image.png")
            with wave.open(str(root / "tone.wav"), "wb") as sound:
                sound.setparams((1, 2, 48000, 96000, "NONE", "not compressed"))
                sound.writeframes(
                    b"".join(
                        struct.pack(
                            "<h", int(9000 * math.sin(2 * math.pi * 440 * n / 48000))
                        )
                        for n in range(96000)
                    )
                )
            p = {
                "schema": shorty3.SCHEMA,
                "output": {"width": 160, "height": 90, "fps": 30},
                "media": [
                    {"id": "image", "path": "image.png"},
                    {"id": "tone", "path": "tone.wav"},
                ],
                "tracks": [
                    {
                        "items": [
                            {
                                "type": "image",
                                "media": "image",
                                "start": 0,
                                "duration": 2,
                                "x": 5,
                                "y": 5,
                                "width": 20,
                                "height": 20,
                                "move": {"x": 105, "y": 5, "duration": 2},
                                "fade_in": 1,
                                "fade_out": 0.5,
                            }
                        ]
                    },
                    {
                        "items": [
                            {
                                "type": "audio",
                                "media": "tone",
                                "start": 0,
                                "duration": 2,
                                "fade_in": 1,
                                "fade_out": 0.5,
                                "volume": 0.4,
                            }
                        ]
                    },
                ],
            }
            full = root / "full.mp4"
            cropped = root / "crop.mp4"
            shorty3.render(p, root / "project.json", full)
            shorty3.render(shorty3.window(p, 0.5, 1), root / "project.json", cropped)

            def frame_at(path, index):
                with av.open(str(path)) as media:
                    return next(
                        f.to_ndarray(format="rgb24")
                        for i, f in enumerate(media.decode(video=0))
                        if i == index
                    )

            a = frame_at(full, 30)
            b = frame_at(cropped, 15)
            self.assertLess(np.abs(a.astype(int) - b.astype(int)).mean(), 2.0)
            self.assertGreater(a[10, 60, 0], 150)

    def test_mcp_survives_invalid_arguments(self):
        bad = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {
                "name": "review",
                "arguments": {"project": "x", "start": "oops", "duration": 1},
            },
        }
        good = {"jsonrpc": "2.0", "id": 2, "method": "ping"}
        proc = subprocess.run(
            [sys.executable, "-B", "-m", "tools.shorty3_mcp"],
            input=("\n".join(json.dumps(x) for x in (bad, good)) + "\n").encode(),
            capture_output=True,
            check=True,
        )
        lines = [json.loads(x) for x in proc.stdout.splitlines()]
        self.assertEqual(len(lines), 2)
        self.assertTrue(lines[0]["result"]["isError"])
        self.assertEqual(lines[1]["result"], {})

    def test_bad_colour_and_structure_rejected(self):
        plan = {
            "schema": shorty3.SCHEMA,
            "output": {"width": 160, "height": 90, "fps": 30},
            "media": [],
            "tracks": [
                {
                    "items": [
                        {
                            "type": "shape",
                            "start": 0,
                            "duration": 1,
                            "color": "red:enable=1",
                        }
                    ]
                }
            ],
        }
        self.assertTrue(shorty3.validate(plan, "project.json")[0])
        self.assertTrue(shorty3.validate({"tracks": [None]}, "project.json")[0])


if __name__ == "__main__":
    unittest.main()
