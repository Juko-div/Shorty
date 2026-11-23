"""
Tests unitaires pour le moteur de sous-titres éditoriaux haute fidélité (tools/editorial_subtitles.py).
"""

import unittest
from tools.editorial_subtitles import (
    EditorialSubtitleRenderer,
    EditorialPlanner,
    spring_pop,
    ease_out,
    FONT_TIMES,
    FONT_HELVETICA_BOLD,
    FONT_INTER_BOLD,
    SIZE_TIMES,
    SIZE_HELV_HERO
)

class TestEditorialSubtitles(unittest.TestCase):

    def setUp(self):
        self.renderer = EditorialSubtitleRenderer(width=1080, height=1920, fps=24)
        self.planner = EditorialPlanner()

    def test_spring_pop_curve(self):
        """Vérifie la dynamique du rebond élastique CapCut."""
        self.assertAlmostEqual(spring_pop(0.0), 0.85, places=2)
        # Pic au-dessus de 1.05 à ~0.60
        self.assertGreater(spring_pop(0.60), 1.05)
        # Stabilisation à 1.00 à la fin
        self.assertAlmostEqual(spring_pop(1.0), 1.00, places=2)

    def test_ease_out_curve(self):
        """Vérifie la courbe d'amortissement cubique."""
        self.assertAlmostEqual(ease_out(0.0), 0.0, places=2)
        self.assertAlmostEqual(ease_out(1.0), 1.0, places=2)
        # Progression rapide au début
        self.assertGreater(ease_out(0.5), 0.7)

    def test_font_cache_and_measure(self):
        """Vérifie le chargement vectoriel et la mesure de texte."""
        font = self.renderer.get_font(FONT_TIMES, SIZE_TIMES)
        self.assertIsNotNone(font)
        w = self.renderer.measure_text_width(font, "Hello World")
        self.assertGreater(w, 50)

    def test_deterministic_planner_hook(self):
        """Vérifie que les premiers mots déclenchent automatiquement un Zig-Zag Hook."""
        words = [
            {"word": "The", "start": 0.0, "end": 0.2},
            {"word": "entire", "start": 0.2, "end": 0.6},
            {"word": "modern", "start": 0.6, "end": 1.0},
            {"word": "world", "start": 1.0, "end": 1.5},
            {"word": "is", "start": 2.0, "end": 2.2},
            {"word": "changing.", "start": 2.2, "end": 2.8}
        ]
        plan = self.planner.plan_from_words_deterministic(words)
        self.assertIn("scenes", plan)
        self.assertGreater(len(plan["scenes"]), 0)
        first_scene = plan["scenes"][0]
        self.assertEqual(first_scene["type"], "zigzag")
        self.assertEqual(first_scene["hero"]["text"], "ENTIRE")
        self.assertEqual(first_scene["hero"]["font"], "helvetica_bold")

    def test_frame_elements_generation(self):
        """Vérifie la génération des éléments visuels à un instant t."""
        plan = {
            "scenes": [
                {
                    "type": "zigzag",
                    "start": 0.0,
                    "end": 2.0,
                    "amorce": [{"text": "The", "start": 0.0, "end": 0.3}],
                    "hero": {
                        "text": "HERO",
                        "start": 0.3,
                        "end": 2.0,
                        "font": "helvetica_bold",
                        "color": "white",
                        "animation": "spring_pop"
                    },
                    "resolution": {
                        "font": "times",
                        "color": "white",
                        "animation": "spring_pop",
                        "words": [{"text": "resolution", "start": 1.0, "end": 2.0}]
                    }
                }
            ]
        }
        # À t = 0.1s : seule l'amorce est active
        elems_early = self.renderer.get_frame_elements(plan, 0.1)
        self.assertEqual(len(elems_early), 1)
        self.assertEqual(elems_early[0][2], "The")

        # À t = 0.5s : amorce + héros
        elems_mid = self.renderer.get_frame_elements(plan, 0.5)
        self.assertEqual(len(elems_mid), 2)
        self.assertEqual(elems_mid[1][2], "HERO")

        # À t = 1.2s : amorce + héros + résolution
        elems_late = self.renderer.get_frame_elements(plan, 1.2)
        self.assertEqual(len(elems_late), 3)
        self.assertEqual(elems_late[2][2], "resolution")

    def test_ruby_accent_and_difference_mode(self):
        """Vérifie la couleur héros interne rouge rubis #D62828 et le mode de fusion Différence avec RelationshipOfMelodrame."""
        from tools.editorial_subtitles import COLOR_CRIMSON, FONT_RELATIONSHIP
        self.assertEqual(COLOR_CRIMSON, (214, 40, 40, 255))

        plan = {
            "scenes": [
                {
                    "type": "narrative_flow",
                    "start": 0.0,
                    "end": 2.0,
                    "words": [
                        {"text": "Why", "start": 0.0, "end": 0.5},
                        {"text": "this?", "start": 0.5, "end": 1.0, "font": "relationship", "blend_mode": "difference"}
                    ]
                }
            ]
        }
        elems = self.renderer.get_frame_elements(plan, 0.7)
        self.assertEqual(len(elems), 1)
        self.assertEqual(elems[0][2], "this?")
        self.assertEqual(elems[0][3], FONT_RELATIONSHIP)
        self.assertEqual(elems[0][10], "difference")

        # Vérifie le rendu séparé en calque normal + masque différence
        norm_img, diff_mask = self.renderer.render_elements(elems)
        self.assertIsNotNone(diff_mask)
        self.assertGreater(diff_mask.getbbox()[2], 0)

    def test_zigzag_spacing_no_collision(self):
        """Vérifie que l'amorce et la résolution ne rentrent jamais en collision avec le héros."""
        plan = {
            "scenes": [
                {
                    "type": "zigzag",
                    "start": 0.0,
                    "end": 2.0,
                    "amorce": [{"text": "We are a", "start": 0.0, "end": 0.5}],
                    "hero": {"text": "GENERATION", "start": 0.2, "end": 2.0, "font": "helvetica_bold", "color": "white"},
                    "resolution": {"font": "times", "words": [{"text": "of firsts.", "start": 0.5, "end": 2.0}]}
                }
            ]
        }
        elems = self.renderer.get_frame_elements(plan, 1.0)
        self.assertEqual(len(elems), 3)
        y_amorce = elems[0][1]
        y_hero = elems[1][1]
        y_res = elems[2][1]

        # Check real glyph bounds instead of a guessed font-size offset.
        self.assertLess(y_amorce, y_hero)
        top_font = self.renderer.get_font(elems[0][3], elems[0][4])
        hero_font = self.renderer.get_font(elems[1][3], elems[1][4])
        res_font = self.renderer.get_font(elems[2][3], elems[2][4])
        self.assertGreaterEqual(y_hero + hero_font.getbbox(elems[1][2])[1] - (y_amorce + top_font.getbbox(elems[0][2])[3]), 11)
        self.assertGreaterEqual(y_res + res_font.getbbox(elems[2][2])[1] - (y_hero + hero_font.getbbox(elems[1][2])[3]), 11)

    def test_render_overlay_memory_streaming_normal(self):
        """Vérifie le rendu streaming mémoire complet sans aucun PNG sur disque."""
        import subprocess
        import tempfile
        from pathlib import Path
        from tools.ffmpeg import get_ffmpeg_exe

        with tempfile.TemporaryDirectory() as td:
            temp_dir = Path(td)
            dummy_in = temp_dir / "input.mp4"
            dummy_out = temp_dir / "output.mp4"
            ffmpeg_exe = get_ffmpeg_exe()

            # Création vidéo factice 1s
            subprocess.run([
                ffmpeg_exe, "-y", "-f", "lavfi",
                "-i", "color=c=black:s=1080x1920:d=1.0:r=24",
                "-c:v", "libx264", "-preset", "ultrafast", str(dummy_in)
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

            plan = {
                "scenes": [
                    {
                        "type": "narrative_flow",
                        "start": 0.0,
                        "end": 1.0,
                        "words": [
                            {"text": "Stream", "start": 0.0, "end": 0.5},
                            {"text": "memory.", "start": 0.5, "end": 1.0}
                        ]
                    }
                ]
            }

            before_frames = len(list(Path("temp").glob("editorial_frames_*")))
            ok = self.renderer.render_overlay(str(dummy_in), str(dummy_out), plan, duration=1.0)
            self.assertTrue(ok)
            self.assertTrue(dummy_out.exists())
            self.assertGreater(dummy_out.stat().st_size, 1000)

            # Vérifier qu'aucun nouveau répertoire de frames PNG n'a été créé dans temp/
            after_frames = len(list(Path("temp").glob("editorial_frames_*")))
            self.assertEqual(after_frames, before_frames)

    def test_render_overlay_memory_streaming_difference(self):
        """Vérifie le rendu streaming mémoire en mode Différence (stacked rawvideo)."""
        import subprocess
        import tempfile
        from pathlib import Path
        from tools.ffmpeg import get_ffmpeg_exe

        with tempfile.TemporaryDirectory() as td:
            temp_dir = Path(td)
            dummy_in = temp_dir / "input_diff.mp4"
            dummy_out = temp_dir / "output_diff.mp4"
            ffmpeg_exe = get_ffmpeg_exe()

            subprocess.run([
                ffmpeg_exe, "-y", "-f", "lavfi",
                "-i", "color=c=red:s=1080x1920:d=1.0:r=24",
                "-c:v", "libx264", "-preset", "ultrafast", str(dummy_in)
            ], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, check=True)

            plan = {
                "scenes": [
                    {
                        "type": "narrative_flow",
                        "start": 0.0,
                        "end": 1.0,
                        "words": [
                            {"text": "Difference", "start": 0.0, "end": 1.0,
                             "font": "relationship", "blend_mode": "difference"}
                        ]
                    }
                ]
            }

            before_diff = len(list(Path("temp").glob("editorial_diff_*")))
            ok = self.renderer.render_overlay(str(dummy_in), str(dummy_out), plan, duration=1.0)
            self.assertTrue(ok)
            self.assertTrue(dummy_out.exists())
            self.assertGreater(dummy_out.stat().st_size, 1000)

            after_diff = len(list(Path("temp").glob("editorial_diff_*")))
            self.assertEqual(after_diff, before_diff)


if __name__ == "__main__":
    unittest.main()
