"""
Tests unitaires pour la matrice des formats et invariants techniques (formats_spec.json & layout_specs.py).
"""

import json
import unittest
from pathlib import Path

from tools.layout_specs import (
    load_formats_spec,
    get_format_spec,
    get_all_formats,
    get_elements_spec,
    resolve_format_id,
    validate_and_sanitize_layout_options,
    FORMATS_SPEC_FILE
)

class TestLayoutSpecs(unittest.TestCase):
    def test_json_file_exists_and_valid(self):
        """Vérifie que formats_spec.json existe et est un JSON syntaxiquement valide."""
        self.assertTrue(FORMATS_SPEC_FILE.exists(), "formats_spec.json doit exister à la racine.")
        spec = load_formats_spec(force_reload=True)
        self.assertIn("canvas", spec)
        self.assertIn("elements", spec)
        self.assertIn("formats", spec)
        self.assertEqual(spec["canvas"]["width"], 1080)
        self.assertEqual(spec["canvas"]["height"], 1920)

    def test_all_expected_formats_present(self):
        """Vérifie la présence de tous les formats de cadrage officiels."""
        formats = get_all_formats()
        expected = ["full", "smart", "card", "blur", "split", "native_vertical", "square"]
        for fmt in expected:
            self.assertIn(fmt, formats, f"Le format '{fmt}' doit être présent dans formats_spec.json.")

    def test_alias_resolution(self):
        """Vérifie la résolution correcte des alias vers l'identifiant standard."""
        self.assertEqual(resolve_format_id("rounded"), "card")
        self.assertEqual(resolve_format_id("rounded_corners"), "card")
        self.assertEqual(resolve_format_id("1:1"), "square")
        self.assertEqual(resolve_format_id("square"), "square")
        self.assertEqual(resolve_format_id("tri-zone"), "smart")
        self.assertEqual(resolve_format_id("fill"), "full")
        self.assertEqual(resolve_format_id("fit"), "blur")
        self.assertEqual(resolve_format_id("passthrough"), "native_vertical")

    def test_card_format_invariants(self):
        """Vérifie les invariants stricts du format card (1:1 rounded)."""
        card_spec = get_format_spec("card")
        self.assertEqual(card_spec["video_zone"]["corner_radius"], 56)
        self.assertEqual(card_spec["video_zone"]["width"], 1000)
        self.assertEqual(card_spec["video_zone"]["height"], 1000)
        # Split screen doit être interdit en mode card
        self.assertFalse(card_spec["capabilities"]["duo_mode_split"])
        self.assertNotIn("split", card_spec["capabilities"]["supported_duo_modes"])

    def test_full_format_invariants(self):
        """Vérifie les invariants du format full (9:16 vertical)."""
        full_spec = get_format_spec("full")
        self.assertEqual(full_spec["video_zone"]["width"], 1080)
        self.assertEqual(full_spec["video_zone"]["height"], 1920)
        # Split screen supporté et recommandé pour les duos
        self.assertTrue(full_spec["capabilities"]["duo_mode_split"])
        self.assertIn("split", full_spec["capabilities"]["supported_duo_modes"])
        # Bandeau permanent interdit (masquage visages)
        self.assertFalse(full_spec["rules"]["title"]["permanent_banner_allowed"])

    def test_sanitize_incompatible_card_split(self):
        """Vérifie que la combinaison interdite card + split est automatiquement corrigée."""
        f_id, clean_duo, enable_title, title_dur, warnings = validate_and_sanitize_layout_options(
            mode="card",
            duo_mode="split"
        )
        self.assertEqual(f_id, "card")
        self.assertEqual(clean_duo, "speaker")  # Doit être réassigné à speaker
        self.assertTrue(any("non supporté" in w for w in warnings))

    def test_sanitize_full_permanent_title(self):
        """Vérifie qu'un titre permanent en format full est automatiquement limité à 3.0s."""
        f_id, clean_duo, enable_title, title_dur, warnings = validate_and_sanitize_layout_options(
            mode="full",
            enable_title=True,
            title_duration=None
        )
        self.assertEqual(f_id, "full")
        self.assertEqual(title_dur, 3.0)  # Forcé à 3.0s
        self.assertTrue(any("titre permanent interdit" in w for w in warnings))

if __name__ == "__main__":
    unittest.main()
