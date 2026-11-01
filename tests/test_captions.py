"""
Tests pour le générateur intelligent de légendes et captions_ready_to_post.json.
"""

import os
import sys
import json
import tempfile
import unittest
from pathlib import Path

src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from tools.captions import (
    generate_social_caption,
    clean_topic_name,
    save_or_update_caption_file
)

class TestCaptions(unittest.TestCase):

    def test_clean_topic_name(self):
        self.assertEqual(clean_topic_name("LIB_1101_SCREENER"), "Love Is Blind")
        self.assertEqual(clean_topic_name("Akon.mp4"), "Akon")
        self.assertEqual(clean_topic_name("tech_interview_1080p"), "Tech Interview")

    def test_generate_social_caption_english(self):
        caption = generate_social_caption(
            title="WILL HE PROPOSE AFTER 2 DAYS?!",
            text="Will you marry me? He's so charismatic.",
            topic="Love Is Blind",
            language="en"
        )
        self.assertIn("WILL HE PROPOSE AFTER 2 DAYS?!", caption)
        self.assertIn("#loveisblind", caption)
        self.assertIn("#shorts", caption)
        self.assertIn("comment below", caption)

    def test_generate_social_caption_french(self):
        caption = generate_social_caption(
            title="COMMENT IL A PERDU 1 MILLION D'EUROS ?",
            text="J'ai tout perdu en un seul jour parce que je n'ai pas écouté.",
            topic="Business",
            language="fr"
        )
        self.assertIn("COMMENT IL A PERDU 1 MILLION D'EUROS ?", caption)
        self.assertIn("#argent", caption)
        self.assertIn("#shorts", caption)
        self.assertIn("commentaire", caption)

    def test_save_or_update_caption_file(self):
        with tempfile.TemporaryDirectory() as tmpdir:
            cap_file = Path(tmpdir) / "captions_ready_to_post.json"
            
            # 1. Ajout d'une première vidéo
            res1 = save_or_update_caption_file(
                captions_file=cap_file,
                video_path=Path(tmpdir) / "short_001.mp4",
                title="Titre 1",
                caption="Légende 1",
                index=1
            )
            self.assertEqual(len(res1), 1)
            self.assertEqual(res1[0]["slug"], "short_001")

            # 2. Ajout d'une deuxième vidéo
            res2 = save_or_update_caption_file(
                captions_file=cap_file,
                video_path=Path(tmpdir) / "short_002.mp4",
                title="Titre 2",
                caption="Légende 2",
                index=2
            )
            self.assertEqual(len(res2), 2)

            # 3. Mise à jour de la première vidéo
            res3 = save_or_update_caption_file(
                captions_file=cap_file,
                video_path=Path(tmpdir) / "short_001.mp4",
                title="Titre 1 Modifié",
                caption="Légende 1 Modifiée",
                index=1
            )
            self.assertEqual(len(res3), 2)
            self.assertEqual(res3[0]["title"], "Titre 1 Modifié")

if __name__ == "__main__":
    unittest.main()
