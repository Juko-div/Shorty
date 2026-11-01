"""
Tests pour les utilitaires FFmpeg et l'accélération matérielle.
"""

import os
import sys
import unittest
from pathlib import Path

src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from tools.ffmpeg import get_ffmpeg_exe, get_optimal_encoder, get_video_metadata

class TestFFmpegUtils(unittest.TestCase):

    def test_ffmpeg_exe_exists(self):
        exe = get_ffmpeg_exe()
        self.assertTrue(Path(exe).exists())

    def test_optimal_encoder_detection(self):
        name, flags = get_optimal_encoder("auto")
        self.assertIn(name, ["h264_qsv", "h264_nvenc", "h264_videotoolbox", "libx264"])
        self.assertIsInstance(flags, list)
        self.assertTrue(len(flags) > 0)

    def test_force_cpu_encoder(self):
        name, flags = get_optimal_encoder("cpu")
        self.assertEqual(name, "libx264")
        self.assertIn("-preset", flags)

    def test_video_metadata(self):
        # On teste sur une des vidéos présentes dans input/ si disponible
        input_video = Path("input/Akon.mp4")
        if input_video.exists():
            meta = get_video_metadata(input_video)
            self.assertGreater(meta["duration"], 0)
            self.assertGreater(meta["width"], 0)
            self.assertGreater(meta["height"], 0)
            self.assertGreater(meta["fps"], 0)

if __name__ == "__main__":
    unittest.main()
