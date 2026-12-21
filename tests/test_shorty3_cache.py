"""Synthetic checks for conservative lossless scene caching."""

import copy
import math
import struct
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

from tools import shorty3
from tools.shorty3_cache import _boundaries, _key, _scene


def decode(path):
    with av.open(str(path)) as src:
        frames = [frame.to_ndarray(format="rgb24") for frame in src.decode(video=0)]
    with av.open(str(path)) as src:
        resampler = av.AudioResampler(format="s16", layout="mono", rate=48000)
        chunks = []
        for frame in src.decode(audio=0):
            for converted in resampler.resample(frame):
                chunks.append(converted.to_ndarray().reshape(-1))
        for converted in resampler.resample(None):
            chunks.append(converted.to_ndarray().reshape(-1))
    return frames, np.concatenate(chunks)


class CacheTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        samples = [0] * 96000
        for start in (24000, 72000):
            for j in range(2400):
                samples[start + j] = int(
                    12000 * math.sin(j * 2 * math.pi * 440 / 48000)
                )
        with wave.open(str(self.root / "tone.wav"), "wb") as audio:
            audio.setparams((1, 2, 48000, 96000, "NONE", "not compressed"))
            audio.writeframes(struct.pack("<" + "h" * len(samples), *samples))
        self.plan = {
            "schema": shorty3.SCHEMA,
            "output": {"width": 64, "height": 64, "fps": 30, "scene_cache": True},
            "media": [{"id": "tone", "path": "tone.wav"}],
            "scenes": [{"start": 0, "duration": 1}, {"start": 1, "duration": 1}],
            "tracks": [
                {
                    "items": [
                        {"type": "shape", "color": "red", "start": 0, "duration": 1},
                        {"type": "shape", "color": "blue", "start": 1, "duration": 1},
                    ]
                },
                {
                    "items": [
                        {
                            "type": "audio",
                            "media": "tone",
                            "start": 0,
                            "source_start": 0,
                            "duration": 1,
                        },
                        {
                            "type": "audio",
                            "media": "tone",
                            "start": 1,
                            "source_start": 1,
                            "duration": 1,
                        },
                    ]
                },
            ],
        }
        self.plan_path = self.root / "project.json"

    def tearDown(self):
        self.tmp.cleanup()

    def test_interrupt_resume_invalidate_and_synchronize(self):
        original = shorty3.render
        calls = []

        def interrupt_second(*args, **kwargs):
            if kwargs.get("_lossless"):
                calls.append(args[0])
                if len(calls) == 2:
                    raise RuntimeError("interruption synthétique")
            return original(*args, **kwargs)

        with (
            patch.object(shorty3, "render", side_effect=interrupt_second),
            self.assertRaisesRegex(RuntimeError, "interruption"),
        ):
            shorty3.render(self.plan, self.plan_path, self.root / "interrupted.mp4")
        cache = self.root / ".shorty3-scenes"
        first = set(cache.glob("*.nut"))
        self.assertEqual(len(first), 1)
        calls.clear()

        def record(*args, **kwargs):
            if kwargs.get("_lossless"):
                calls.append(args[0])
            return original(*args, **kwargs)

        with patch.object(shorty3, "render", side_effect=record):
            original(self.plan, self.plan_path, self.root / "cached.mp4")
        self.assertEqual(len(calls), 1)
        both = set(cache.glob("*.nut"))
        self.assertEqual(len(both), 2)
        changed = copy.deepcopy(self.plan)
        changed["tracks"][0]["items"][1]["color"] = "green"
        calls.clear()
        with patch.object(shorty3, "render", side_effect=record):
            original(changed, self.plan_path, self.root / "changed.mp4")
        self.assertEqual(len(calls), 1)
        self.assertEqual(len(set(cache.glob("*.nut")) - both), 1)
        self.assertTrue(first <= set(cache.glob("*.nut")))
        direct = copy.deepcopy(self.plan)
        direct["output"]["scene_cache"] = False
        original(direct, self.plan_path, self.root / "direct.mp4")
        frames_c, audio_c = decode(self.root / "cached.mp4")
        frames_d, audio_d = decode(self.root / "direct.mp4")
        self.assertEqual(len(frames_c), 60)
        self.assertEqual(len(frames_d), 60)
        self.assertLess(
            np.abs(frames_c[15].astype(int) - frames_d[15].astype(int)).mean(), 3
        )
        self.assertLess(
            np.abs(frames_c[45].astype(int) - frames_d[45].astype(int)).mean(), 3
        )

        def pulse(signal, point):
            section = np.abs(signal[point - 1500 : point + 1500].astype(int))
            return point - 1500 + int(np.flatnonzero(section > 1000)[0])

        for point in (24000, 72000):
            self.assertLessEqual(
                abs(pulse(audio_c, point) - pulse(audio_d, point)), 1600
            )

    def test_boundaries_and_media_hash(self):
        self.assertEqual(_boundaries(self.plan, 2), [0.0, 1.0, 2.0])
        crossing = copy.deepcopy(self.plan)
        crossing["tracks"].append(
            {"items": [{"type": "audio", "media": "tone", "start": 0.5, "duration": 1}]}
        )
        self.assertIsNone(_boundaries(crossing, 2))
        scene = _scene(self.plan, 0, 1, shorty3)
        one = _key(scene, self.root, {}, {})
        with (self.root / "tone.wav").open("ab") as media:
            media.write(b"changed")
        two = _key(scene, self.root, {}, {})
        self.assertNotEqual(one, two)


if __name__ == "__main__":
    unittest.main()
