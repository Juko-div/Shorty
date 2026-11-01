"""
Tests unitaires pour le module de détection de sous-titres incrustés (tools/subtitles_detector.py).
Chantier 02 de la Roadmap.
"""

import unittest
from pathlib import Path
import numpy as np
import cv2

from tools.subtitles_detector import (
    count_subtitle_characters_in_frame,
    detect_burned_in_subtitles
)

class TestSubtitlesDetector(unittest.TestCase):
    def test_blank_frames_have_zero_chars(self):
        # Image noire
        black_frame = np.zeros((1920, 1080, 3), dtype=np.uint8)
        self.assertEqual(count_subtitle_characters_in_frame(black_frame, is_vertical=True), 0)

        # Image blanche unie
        white_frame = np.ones((1920, 1080, 3), dtype=np.uint8) * 255
        self.assertEqual(count_subtitle_characters_in_frame(white_frame, is_vertical=True), 0)

        # Image bruitée aléatoire
        noise_frame = np.random.randint(0, 256, (1920, 1080, 3), dtype=np.uint8)
        self.assertEqual(count_subtitle_characters_in_frame(noise_frame, is_vertical=True), 0)

    def test_synthetic_subtitle_frame(self):
        # Création d'une frame avec texte blanc et contour noir (stroke) via PIL
        from PIL import Image, ImageDraw, ImageFont
        img = Image.new("RGB", (1080, 1920), (128, 128, 128))
        draw = ImageDraw.Draw(img)
        try:
            font = ImageFont.truetype("arial.ttf", 48)
        except Exception:
            font = None
        draw.text((300, 1300), "SUBTITLES TEST", font=font, fill="white", stroke_width=6, stroke_fill="black")
        frame = cv2.cvtColor(np.array(img), cv2.COLOR_RGB2BGR)

        chars = count_subtitle_characters_in_frame(frame, is_vertical=True)
        self.assertGreaterEqual(chars, 2)

    def test_nonexistent_file(self):
        res = detect_burned_in_subtitles("non_existent_video_shorty.mp4")
        self.assertFalse(res["has_subtitles"])
        self.assertIn("error", res)

    def test_real_videos_detection(self):
        clippers_vid = Path("input/for clippers.mp4")
        if clippers_vid.exists():
            res = detect_burned_in_subtitles(clippers_vid, num_samples=8)
            self.assertTrue(res["has_subtitles"])
            self.assertTrue(res["is_vertical"])
            self.assertGreater(res["positive_frames"], 0)

        raw_vid = Path("input/John Cena & Jessica Biel Go Head to Head in the Ultimate Snack Wars_ Showdown_1080p.mp4")
        if raw_vid.exists():
            res = detect_burned_in_subtitles(raw_vid, num_samples=8)
            self.assertFalse(res["has_subtitles"])
            self.assertFalse(res["is_vertical"])

if __name__ == "__main__":
    unittest.main()
