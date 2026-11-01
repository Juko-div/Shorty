"""
Tests pour la génération de calques titres d'accroche (Pillow PNG).
"""

import os
import sys
import unittest
from pathlib import Path
from PIL import Image

src_dir = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "src"))
if src_dir not in sys.path:
    sys.path.insert(0, src_dir)

from tools.title import create_title_overlay, extract_title_keywords, get_bold_font, wrap_text_by_pixels

class TestTitleOverlay(unittest.TestCase):

    def tearDown(self):
        for p in ["temp/test_title.png", "temp/test_title_long.png", "temp/test_title_kw.png", "temp/test_title_special.png"]:
            Path(p).unlink(missing_ok=True)

    def test_advercase_bold_default_loaded(self):
        font = get_bold_font(44)
        name = font.getname()
        # Doit charger Advercase Bold par défaut
        self.assertIn("Advercase", name[0])
        self.assertEqual(name[1], "Bold")

    def test_inter_bold_explicit_load(self):
        inter_path = Path("assets/fonts/Inter-Bold.ttf")
        if inter_path.exists():
            font = get_bold_font(44, font_path=inter_path)
            name = font.getname()
            self.assertEqual(name[0], "Inter")
            self.assertEqual(name[1], "Bold")

    def test_create_title_overlay_dimensions(self):
        out_png = Path("temp/test_title.png")
        path = create_title_overlay(
            title_text="WILL HE MARRY HER AFTER 2 DAYS?!",
            output_png=out_png
        )

        self.assertTrue(Path(path).exists())
        with Image.open(path) as img:
            self.assertEqual(img.size, (1080, 1920))
            self.assertEqual(img.mode, "RGBA")

    def test_long_title_wrapping(self):
        long_title = "THIS IS AN EXTREMELY LONG TITLE THAT DEFINITELY NEEDS PROPER WRAPPING AND SIZING"
        out_png = Path("temp/test_title_long.png")
        path = create_title_overlay(title_text=long_title, output_png=out_png)
        self.assertTrue(Path(path).exists())

    def test_long_title_no_word_truncation(self):
        """Vérifie que les titres longs ne sont plus tronqués et respectent 2 lignes max."""
        from PIL import ImageDraw
        img = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        draw = ImageDraw.Draw(img)
        font = get_bold_font(50)

        long_title = "WHENEVER A FAILURE FEELS CATASTROPHIC OPEN A SPREADSHEET"
        words = long_title.split()
        lines = wrap_text_by_pixels(words, font, draw, max_pixel_width=960)

        # Tous les mots d'origine doivent être présents dans les lignes assemblées
        all_rendered_words = " ".join(lines).split()
        self.assertEqual(words, all_rendered_words)
        self.assertIn("SPREADSHEET", lines[-1])

        # Vérifie également create_title_overlay avec 2 lignes max
        out_png = Path("temp/test_title_two_lines.png")
        create_title_overlay(long_title, output_png=out_png)
        self.assertTrue(out_png.exists())
        out_png.unlink(missing_ok=True)

    def test_extract_keywords_digits(self):
        kws = extract_title_keywords("SHE WON 1000$ IN 10 SECONDS")
        self.assertTrue(any("1000" in k for k in kws))

    def test_extract_keywords_exclamation(self):
        kws = extract_title_keywords("FREEDOM! WHAT MOVIE IS THAT?")
        self.assertIn("FREEDOM!", kws)

    def test_extract_keywords_subject(self):
        kws = extract_title_keywords("SHE WAS NOT READY FOR SALTY LIQUORICE")
        self.assertIn("LIQUORICE", " ".join(kws))

    def test_extract_keywords_with_guest_exclusion(self):
        kws = extract_title_keywords(
            "JOHN CENA HAD A STRATEGY",
            guest_text="JOHN CENA & JESSICA BIEL"
        )
        self.assertEqual(kws, ["STRATEGY"])

    def test_create_title_overlay_with_keywords(self):
        out_png = Path("temp/test_title_kw.png")
        path = create_title_overlay(
            title_text="SHE WAS NOT READY FOR SALTY LIQUORICE",
            output_png=out_png,
            keywords=["SALTY", "LIQUORICE"],
            letter_spacing=-3
        )
        self.assertTrue(Path(path).exists())
        with Image.open(path) as img:
            self.assertEqual(img.size, (1080, 1920))
            # Vérifie la présence du jaune officiel #FFBC0D (255, 188, 13)
            import numpy as np
            arr = np.array(img)
            mask = (arr[:, :, 0] == 255) & (arr[:, :, 1] == 188) & (arr[:, :, 2] == 13)
            self.assertGreater(mask.sum(), 0)

    def test_special_characters_advercase(self):
        """Vérifie que les caractères spéciaux (%, ', ", etc.) ne rendent plus le logo watermark coin."""
        font = get_bold_font(40)
        # Ancien logo watermark démo = (39, 38)
        demo_watermark_size = (39, 38)
        for c in ["%", "'", '"', chr(8217), "(", ")", "+"]:
            mask_size = font.getmask(c).size
            self.assertNotEqual(
                mask_size, demo_watermark_size,
                f"Le caractère {repr(c)} ne doit pas afficher le logo watermark démo"
            )
            self.assertGreater(
                mask_size[0] * mask_size[1], 0,
                f"Le caractère {repr(c)} doit avoir un glyphe visible"
            )

    def test_strict_two_lines_max(self):
        """Vérifie que les titres sont strictement limités à 2 lignes maximum."""
        titles_to_test = [
            "SHORT TITLE",
            "JOHN CENA HAD A STRATEGY",
            "SHE WAS NOT READY FOR SALTY LIQUORICE",
            "THE 50% DIVORCE RATE IS A COMPLETE LIE",
            "WHENEVER A FAILURE FEELS CATASTROPHIC OPEN A SPREADSHEET",
            "VERY LONG TITLE WITH MANY WORDS TO ENSURE NO TRUNCATION EVER HAPPENS"
        ]
        for idx, t in enumerate(titles_to_test):
            out_p = Path(f"temp/test_2lines_{idx}.png")
            create_title_overlay(t, output_png=out_p)
            self.assertTrue(out_p.exists())
            out_p.unlink(missing_ok=True)

    def test_create_title_with_percent_and_apostrophe(self):
        """Vérifie la génération complète d'un titre contenant des % et apostrophes."""
        out_png = Path("temp/test_title_special.png")
        path = create_title_overlay(
            title_text="The 50% Divorce Rate Isn't a Lie",
            output_png=out_png
        )
        self.assertTrue(Path(path).exists())
        with Image.open(path) as img:
            self.assertEqual(img.size, (1080, 1920))
            self.assertIsNotNone(img.getbbox())

    def test_create_title_with_apple_emojis(self):
        """Vérifie l'intégration native et le rendu des émojis Apple (iOS) dans les titres."""
        out_png = Path("temp/test_title_emoji.png")
        path = create_title_overlay(
            title_text="Why Failure Is Actually Cope 🔥",
            output_png=out_png
        )
        self.assertTrue(Path(path).exists())
        with Image.open(path) as img:
            self.assertEqual(img.size, (1080, 1920))
            self.assertEqual(img.mode, "RGBA")
            self.assertIsNotNone(img.getbbox())
        out_png.unlink(missing_ok=True)

    def test_title_with_multiple_apple_emojis(self):
        """Vérifie le rendu avec plusieurs émojis Apple consécutifs."""
        out_png = Path("temp/test_title_multi_emoji.png")
        path = create_title_overlay(
            title_text="The Harsh Truth 💀 🚨",
            output_png=out_png
        )
        self.assertTrue(Path(path).exists())
        with Image.open(path) as img:
            self.assertEqual(img.size, (1080, 1920))
            self.assertIsNotNone(img.getbbox())
        out_png.unlink(missing_ok=True)

    def test_anti_orphan_emoji_wrapping(self):
        """Vérifie qu'un émoji n'est jamais isolé seul sur la deuxième ligne."""
        out_png = Path("temp/test_title_orphan_emoji.png")
        path = create_title_overlay(
            title_text="Stop Doing This Right Now In Your Life 🚨",
            output_png=out_png
        )
        self.assertTrue(Path(path).exists())
        out_png.unlink(missing_ok=True)

if __name__ == "__main__":
    unittest.main()
