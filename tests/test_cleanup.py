"""
Tests unitaires pour la détection de changement de vidéo et le nettoyage automatique.
"""

import os
import sys
import unittest
from pathlib import Path

src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from tools.cleanup import (
    cleanup_temp_files,
    check_and_clean_on_video_switch,
    get_last_processed_video,
    set_current_video,
    MARKER_FILE
)
from config import DEFAULT_TEMP_DIR

class TestCleanup(unittest.TestCase):

    def setUp(self):
        DEFAULT_TEMP_DIR.mkdir(parents=True, exist_ok=True)

    def test_marker_tracking(self):
        set_current_video("video_alpha")
        self.assertEqual(get_last_processed_video(), "video_alpha")

    def test_video_switch_detection(self):
        set_current_video("video_alpha")
        # Créer des fichiers temporaires factices
        dummy_png = DEFAULT_TEMP_DIR / "title_video_alpha_01.png"
        dummy_png.write_text("dummy", encoding="utf-8")
        dummy_ass = DEFAULT_TEMP_DIR / "sub_video_alpha_01.ass"
        dummy_ass.write_text("dummy", encoding="utf-8")

        self.assertTrue(dummy_png.exists())
        self.assertTrue(dummy_ass.exists())

        # Détecter le basculement vers video_beta
        check_and_clean_on_video_switch("video_beta")

        # Les fichiers .png et .ass de la vidéo précédente doivent avoir été purgés
        self.assertFalse(dummy_png.exists())
        self.assertFalse(dummy_ass.exists())
        self.assertEqual(get_last_processed_video(), "video_beta")

if __name__ == "__main__":
    unittest.main()
