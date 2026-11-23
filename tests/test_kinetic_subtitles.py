"""
Tests unitaires pour le moteur de sous-titres Kinetic Stack (tools/kinetic_subtitles.py).
Vérifie :
- Uniquement SF Pro Display Bold + Yellowtail Regular (aucun italique)
- Zéro brillance (aucun halo / glow)
- Empilement cumulatif et stabilité géométrique
"""

import unittest
from PIL import Image
from tools.kinetic_subtitles import (
    KineticSubtitleRenderer,
    KineticPlanner,
    validate_kinetic_plan,
    load_kinetic_style,
    COLOR_NEON_RED,
    COLOR_WARM_ORANGE,
    FONT_KINETIC_SANS_BOLD,
    FONT_KINETIC_SCRIPT,
)


class TestKineticSubtitles(unittest.TestCase):

    def setUp(self):
        self.renderer = KineticSubtitleRenderer(width=1080, height=1920, fps=30, layout_mode="card")
        self.planner = KineticPlanner()

    def test_load_kinetic_style_guide(self):
        style = load_kinetic_style(force_reload=True)
        self.assertEqual(style["style_name"], "kinetic")
        self.assertFalse(style["palette"]["neon_red"]["glow"]["enabled"])
        self.assertFalse(style["palette"]["warm_orange"]["glow"]["enabled"])
        self.assertNotIn("sans_italic", style["typography"])
        self.assertIn("sans_bold", style["typography"])
        self.assertIn("yellowtail", style["typography"])

    def test_cumulative_stack_and_spatial_stability(self):
        """
        Vérifie que dans une scène kinetic_stack :
        1. Les mots s'empilent progressivement et restent visibles jusqu'à la fin de la scène.
        2. La position géométrique (X, Y) d'un mot déjà affiché reste 100% stable quand les mots suivants apparaissent.
        3. Aucune brillance (glow_spec is None) n'est appliquée.
        """
        plan = {
            "style": "kinetic_stack",
            "scenes": [
                {
                    "type": "kinetic_stack",
                    "start": 0.0,
                    "end": 2.0,
                    "y_center": 1030,
                    "lines": [
                        {
                            "align": "left",
                            "words": [
                                {"text": "You", "start": 0.0, "end": 2.0, "font": "yellowtail", "color": "white", "size": 108}
                            ],
                        },
                        {
                            "align": "left",
                            "words": [
                                {"text": "are", "start": 0.3, "end": 2.0, "font": "sans_bold", "color": "white", "size": 82},
                                {"text": "what", "start": 0.6, "end": 2.0, "font": "sans_bold", "color": "white", "size": 82},
                            ],
                        },
                        {
                            "align": "left",
                            "words": [
                                {"text": "you", "start": 0.9, "end": 2.0, "font": "sans_bold", "color": "white", "size": 82},
                                {"text": "Think", "start": 1.2, "end": 2.0, "font": "yellowtail", "color": "red", "size": 114},
                            ],
                        },
                    ],
                }
            ],
        }
        validate_kinetic_plan(plan)

        elems_t02 = self.renderer.get_frame_elements(plan, 0.20)
        self.assertEqual(len(elems_t02), 1)
        self.assertEqual(elems_t02[0][2], "You")
        you_x_initial, you_y_initial = elems_t02[0][0], elems_t02[0][1]

        elems_t05 = self.renderer.get_frame_elements(plan, 0.50)
        self.assertEqual(len(elems_t05), 2)
        self.assertEqual((elems_t05[0][0], elems_t05[0][1]), (you_x_initial, you_y_initial))
        are_x_initial, are_y_initial = elems_t05[1][0], elems_t05[1][1]

        elems_t08 = self.renderer.get_frame_elements(plan, 0.80)
        self.assertEqual(len(elems_t08), 3)
        self.assertEqual((elems_t08[1][0], elems_t08[1][1]), (are_x_initial, are_y_initial))
        self.assertGreater(elems_t08[2][0], are_x_initial)

        elems_t15 = self.renderer.get_frame_elements(plan, 1.50)
        self.assertEqual(len(elems_t15), 5)
        self.assertEqual([e[2] for e in elems_t15], ["You", "are", "what", "you", "Think"])
        self.assertEqual(elems_t15[4][3], FONT_KINETIC_SCRIPT)
        self.assertEqual(elems_t15[4][5][:3], COLOR_NEON_RED[:3])
        self.assertIsNone(elems_t15[4][9])  # Strictement aucune brillance (zéro glow)

    def test_no_italic_and_no_glow_rendering(self):
        """Vérifie que seul SF Pro Bold et Yellowtail sont utilisés, sans italique ni brillance."""
        plan = {
            "scenes": [
                {
                    "type": "kinetic_stack",
                    "start": 0.0,
                    "end": 1.5,
                    "lines": [
                        {"align": "left", "words": [{"text": "think", "start": 0.0, "end": 1.5, "font": "sans_bold", "color": "white"}]},
                        {"align": "right", "words": [{"text": "destiny.", "start": 0.2, "end": 1.5, "font": "yellowtail", "color": "orange"}]},
                    ],
                }
            ]
        }
        elems = self.renderer.get_frame_elements(plan, 0.8)
        self.assertEqual(len(elems), 2)
        self.assertEqual(elems[0][3], FONT_KINETIC_SANS_BOLD)
        self.assertEqual(elems[1][3], FONT_KINETIC_SCRIPT)
        self.assertEqual(elems[1][5][:3], COLOR_WARM_ORANGE[:3])
        self.assertFalse(elems[1][7])  # Pas d'ombre sur la couleur accent
        self.assertIsNone(elems[1][9])  # Pas de brillance

        img = self.renderer.render_elements(elems)
        self.assertIsInstance(img, Image.Image)
        bbox = img.getbbox()
        self.assertIsNotNone(bbox)
        self.assertGreaterEqual(bbox[1], 460)
        self.assertLessEqual(bbox[3], 1460)

    def test_deterministic_planner_generates_valid_kinetic_plan(self):
        """Vérifie que KineticPlanner n'émet jamais d'italique ni de brillance."""
        words = [
            {"word": "What's", "start": 0.0, "end": 0.25},
            {"word": "the", "start": 0.25, "end": 0.40},
            {"word": "best", "start": 0.40, "end": 0.75},
            {"word": "piece", "start": 0.80, "end": 1.10},
            {"word": "of", "start": 1.10, "end": 1.25},
            {"word": "advice", "start": 1.25, "end": 1.75},
            {"word": "Control", "start": 2.10, "end": 2.45},
            {"word": "your", "start": 2.45, "end": 2.70},
            {"word": "mind.", "start": 2.70, "end": 3.20},
        ]
        plan = self.planner.plan_from_words(words)
        self.assertEqual(plan.get("style"), "kinetic_stack")
        validate_kinetic_plan(plan)
        for sc in plan["scenes"]:
            for line in sc["lines"]:
                for w in line["words"]:
                    self.assertIn(w["font"], ("sans_bold", "yellowtail"))
                    self.assertFalse(w.get("glow", False))


if __name__ == "__main__":
    unittest.main()
