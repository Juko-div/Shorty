import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from tools import shorty3 as api
from tools.shorty3_review import review


class AudioReview(unittest.TestCase):
    def test_title_is_not_an_audio_dependency(self):
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            doc = root / "p.json"
            title = dict(type="text", text="First", start=0, duration=1)
            plan = dict(schema=api.SCHEMA, output=dict(width=320, height=180, fps=24),
                        media=[], tracks=[{"items": [title]}])
            api.save(doc, plan)
            with patch("tools.ffmpeg.get_optimal_encoder", side_effect=AssertionError):
                first = review(doc, 0, 2, "audio")
            self.assertFalse(first["cached"])
            with wave.open(first["outputs"][0]) as src:
                self.assertGreaterEqual(src.getnframes(), 48000)
            title["text"] = "Second"
            api.save(doc, plan)
            self.assertTrue(review(doc, 0, 2, "audio")["cached"])
            title["duration"] = 2
            api.save(doc, plan)
            self.assertFalse(review(doc, 0, 2, "audio")["cached"])
