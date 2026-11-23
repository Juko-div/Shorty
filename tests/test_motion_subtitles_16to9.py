import unittest
from PIL import Image
from tools.motion_subtitles import (
    MotionPlanner,
    MotionSubtitleRenderer,
    load_motion_style,
    validate_motion_plan,
    COLOR_WHITE,
    VALID_SCENE_TYPES,
)


class TestMotionSubtitles16to9(unittest.TestCase):
    """
    Validation automatisée spécifique pour le format horizontal 16:9 :
    1. Repositionnement vertical médian (centre entre 40% et 55% de la hauteur).
    2. Exclusion formelle et stricte du tiers inférieur (y <= 66.6% de la hauteur).
    3. Animation audio-synchronisée transparent-vers-opaque (alpha ~32% -> 100% en 0.10s-0.12s).
    4. Portée sélective de la phase d'opacité (rotation cinétique préservée).
    5. Absence de régression sur les formats 9:16 portrait et Card 1:1.
    """

    def setUp(self):
        self.style = load_motion_style(force_reload=True)

    def test_style_json_specifications(self):
        """Vérifie que styles/motion.json contient les spécifications 16:9 et audio_synced_opacity."""
        bounds = self.style.get("canvas_and_bounds", {})
        self.assertIn("landscape_16to9", bounds)
        l16 = bounds["landscape_16to9"]
        self.assertEqual(l16["head_center_y_ratio"], 0.43)
        self.assertEqual(l16["head_center_y_nominal_1080p"], 464)
        self.assertEqual(l16["center_y_min_ratio"], 0.36)
        self.assertEqual(l16["center_y_max_ratio"], 0.52)
        self.assertEqual(l16["lower_third_limit_ratio"], 0.666)

        mechanics = self.style.get("signature_mechanics", {})
        self.assertIn("audio_synced_opacity", mechanics)
        op_spec = mechanics["audio_synced_opacity"]
        self.assertTrue(op_spec["enabled"])
        self.assertAlmostEqual(op_spec["unspoken_alpha_ratio"], 0.32, delta=0.03)
        self.assertEqual(op_spec["spoken_alpha_ratio"], 1.0)
        self.assertLessEqual(op_spec["transition_duration_sec"], 0.12)

        self.assertIn("head_fade_sync", VALID_SCENE_TYPES)
        self.assertIn("head_ghost", VALID_SCENE_TYPES)

    def test_16to9_vertical_positioning_and_lower_third_boundary_guard(self):
        """
        Vérifie sur résolutions 16:9 (1920x1080, 1024x576, 1280x720) :
        - Le centre vertical de la boîte englobante est strictement compris entre 40% et 55% de la hauteur.
        - Le pixel le plus bas (y_max) ne franchit JAMAIS le seuil du tiers inférieur (y <= 66.6% * height).
        """
        resolutions = [
            (1920, 1080),  # 1080p standard
            (1024, 576),   # Résolution de la vidéo de référence
            (1280, 720),   # 720p HD
        ]

        test_scenes = [
            # 1. Lockup asymétrique standard (slide_up)
            {
                "type": "head_lockup",
                "align": "left",
                "start": 0.0,
                "end": 2.0,
                "words": [
                    {"text": "you need to", "start": 0.0, "end": 0.5, "tier": "small", "color": "white", "anim": "slide_side"},
                    {"text": "wake up", "start": 0.5, "end": 2.0, "tier": "giant", "color": "white", "anim": "slide_up"},
                ],
            },
            # 2. Lockup asymétrique descendant (slide_down)
            {
                "type": "head_lockup",
                "align": "right",
                "start": 0.0,
                "end": 2.0,
                "words": [
                    {"text": "start right", "start": 0.0, "end": 0.5, "tier": "small", "color": "white", "anim": "slide_side"},
                    {"text": "now.", "start": 0.5, "end": 2.0, "tier": "giant", "color": "white", "anim": "slide_down"},
                ],
            },
            # 3. Barre rythmique 4 blocs
            {
                "type": "head_bar_punch",
                "align": "left",
                "start": 0.0,
                "end": 2.0,
                "loader_bar": True,
                "words": [
                    {"text": "tell us the", "start": 0.0, "end": 0.5, "tier": "small", "role": "setup", "color": "white"},
                    {"text": "truth.", "start": 0.7, "end": 2.0, "tier": "giant", "role": "punch", "color": "white", "anim": "slide_down"},
                ],
            },
            # 4. Flicker punch sur pause
            {
                "type": "head_flicker_punch",
                "align": "right",
                "start": 0.0,
                "end": 2.0,
                "words": [
                    {"text": "what is", "start": 0.0, "end": 0.5, "tier": "small", "role": "setup", "color": "white"},
                    {"text": "that?", "start": 0.7, "end": 2.0, "tier": "giant", "role": "punch", "color": "white", "anim": "flicker"},
                ],
            },
            # 5. Phase audio-synchronisée transparent-vers-opaque
            {
                "type": "head_ghost",
                "align": "left",
                "start": 0.0,
                "end": 2.5,
                "words": [
                    {"text": "you", "start": 0.0, "end": 0.4, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
                    {"text": "can", "start": 0.4, "end": 0.8, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
                    {"text": "journal", "start": 0.8, "end": 1.4, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
                    {"text": "about", "start": 1.4, "end": 1.9, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
                    {"text": "it.", "start": 1.9, "end": 2.5, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
                ],
            },
            # 6. Noir et blanc focus
            {
                "type": "head_bw_focus",
                "align": "left",
                "start": 0.0,
                "end": 1.5,
                "words": [
                    {"text": "[exactly]", "start": 0.0, "end": 1.5, "tier": "medium", "color": "white", "anim": "slide_up"},
                ],
            },
        ]

        for width, height in resolutions:
            renderer = MotionSubtitleRenderer(width=width, height=height, fps=30.0, layout_mode="full")
            self.assertEqual(renderer.head_center_y, int(height * 0.43))

            lower_third_threshold = int(height * (2.0 / 3.0))

            for sc in test_scenes:
                plan = {"style": "motion", "scenes": [sc]}
                validate_motion_plan(plan)

                # Tester à plusieurs moments de la scène :
                # - au début (t=0.1)
                # - au moment du punch / animation dynamique (t=0.55, t=0.8, t=1.0)
                # - en position arrêtée / repos (t=1.4)
                for t_sample in (0.1, 0.55, 0.8, 1.0, 1.4, 2.0):
                    if t_sample > sc["end"]:
                        continue

                    canvas = Image.new("RGBA", (width, height), (0, 0, 0, 0))
                    sc_type = sc["type"]
                    if sc_type == "head_lockup":
                        out = renderer._composite_head_lockup(canvas, sc, t_sample)
                    elif sc_type == "head_bar_punch":
                        out = renderer._composite_head_bar_punch(canvas, sc, t_sample)
                    elif sc_type == "head_flicker_punch":
                        out = renderer._composite_head_flicker_punch(canvas, sc, t_sample)
                    elif sc_type in ("head_ghost", "head_fade_sync"):
                        out = renderer._composite_head_ghost(canvas, sc, t_sample)
                    elif sc_type == "head_bw_focus":
                        out = renderer._composite_head_bw_focus(canvas, sc, t_sample)
                    else:
                        continue

                    if sc_type == "head_bw_focus":
                        # head_bw_focus applique un filtre gris sur tout le cadre vidéo (alpha=255) ;
                        # on isole le texte blanc du fond noir
                        r_ch = out.split()[0]
                        bbox = r_ch.point(lambda p: 255 if p > 30 else 0).getbbox()
                    else:
                        bbox = out.getbbox()

                    if bbox is None:
                        continue  # Silence visuel attendu (ex: 2 frames de blanc sur flicker)

                    min_x, min_y, max_x, max_y = bbox

                    # 1. Règle absolue du tiers inférieur : max_y <= 66.6% de la hauteur à tout instant
                    self.assertLessEqual(
                        max_y,
                        lower_third_threshold,
                        f"VIOLATION TIERS INFÉRIEUR: {sc_type} ({width}x{height}) à t={t_sample}s a max_y={max_y} > {lower_third_threshold}",
                    )

                    # 2. Règle du centrage vertical médian du layout : 40% <= cy <= 55%
                    # Mesuré lorsque la mise en page (layout) est active (punch affiché ou scène en cours)
                    if t_sample in (0.8, 1.0, 1.4):
                        cy = (min_y + max_y) / 2.0
                        cy_ratio = cy / float(height)
                        self.assertGreaterEqual(
                            cy_ratio,
                            0.40,
                            f"Échec centrage min: {sc_type} ({width}x{height}) à t={t_sample}s a cy={cy_ratio:.3f} < 0.40",
                        )
                        self.assertLessEqual(
                            cy_ratio,
                            0.55,
                            f"Échec centrage max: {sc_type} ({width}x{height}) à t={t_sample}s a cy={cy_ratio:.3f} > 0.55",
                        )

    def test_audio_synced_opacity_phase_alpha_ramp(self):
        """
        Vérifie la physique de l'animation d'opacité synchronisée audio :
        - Avant w_start : alpha dans la plage atténuée (25% à 40%, nominal 32% ~82/255).
        - À w_start : début de la rampe ease-out.
        - À w_start + 0.12s : alpha atteint 100% (255).
        - Jusqu'à la fin de la clause : maintien à 100% (255).
        """
        renderer = MotionSubtitleRenderer(width=1920, height=1080)

        # 1. Test unitaire sur _calculate_animation_offset_and_alpha
        # Cas A : Non encore prononcé (is_spoken = False)
        dx, dy, col_unspoken = renderer._calculate_animation_offset_and_alpha(
            "opacity_reveal", age=0.0, base_color=COLOR_WHITE, is_spoken=False
        )
        alpha_unspoken = col_unspoken[3]
        alpha_pct = alpha_unspoken / 255.0
        self.assertGreaterEqual(alpha_pct, 0.25, f"Alpha pré-affiché trop faible: {alpha_pct:.2f} < 0.25")
        self.assertLessEqual(alpha_pct, 0.40, f"Alpha pré-affiché trop élevé: {alpha_pct:.2f} > 0.40")
        self.assertEqual(alpha_unspoken, 82)  # ~32.1%

        # Cas B : Début de prononciation (age = 0.05s)
        _, _, col_ramp = renderer._calculate_animation_offset_and_alpha(
            "opacity_reveal", age=0.05, base_color=COLOR_WHITE, is_spoken=True
        )
        self.assertGreater(col_ramp[3], alpha_unspoken, "L'alpha doit augmenter après w_start")
        self.assertLess(col_ramp[3], 255, "À t=0.05s la rampe est en cours")

        # Cas C : Fin de la transition (age = 0.12s) -> 100% opaque
        _, _, col_opaque = renderer._calculate_animation_offset_and_alpha(
            "opacity_reveal", age=0.12, base_color=COLOR_WHITE, is_spoken=True
        )
        self.assertEqual(col_opaque[3], 255, f"À t=0.12s l'alpha doit atteindre 255 (obtenu: {col_opaque[3]})")

        # Cas D : Maintien continu (age = 0.80s) -> 100% opaque
        _, _, col_held = renderer._calculate_animation_offset_and_alpha(
            "opacity_reveal", age=0.80, base_color=COLOR_WHITE, is_spoken=True
        )
        self.assertEqual(col_held[3], 255, "L'alpha doit rester à 255 jusqu'à la fin de la réplique")

    def test_audio_synced_ghost_scene_pixel_inspection(self):
        """
        Inspecte les pixels réellement dessinés sur une scène head_ghost :
        - Pré-affichage tamisé vérifié sur les pixels du mot avant sa prononciation.
        - Pleine opacité vérifiée sur les pixels du mot après sa prononciation.
        """
        renderer = MotionSubtitleRenderer(width=1920, height=1080)
        canvas = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))

        scene = {
            "type": "head_ghost",
            "align": "left",
            "start": 0.0,
            "end": 2.0,
            "words": [
                {"text": "you", "start": 0.0, "end": 0.5, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
                {"text": "can", "start": 0.5, "end": 1.0, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
                {"text": "journal", "start": 1.0, "end": 2.0, "tier": "medium", "color": "white", "anim": "opacity_reveal"},
            ],
        }

        # À t = 0.2s : "you" est prononcé (age=0.2s > 0.12s -> opaque), "can" et "journal" sont tamisés
        out_t02 = renderer._composite_head_ghost(canvas.copy(), scene, 0.2)
        bbox_all = out_t02.getbbox()
        self.assertIsNotNone(bbox_all)

        # Extraire la composante alpha de l'image
        alpha_channel = out_t02.split()[3]
        alpha_hist = alpha_channel.histogram()

        # Il doit y avoir des pixels avec alpha plein (255 pour "you")
        self.assertGreater(alpha_hist[255], 50, "Le mot prononcé 'you' doit comporter des pixels d'alpha 255")

        # Il doit également y avoir des pixels avec alpha atténué (~82 pour "can" et "journal")
        dimmed_count = sum(alpha_hist[60:100])
        self.assertGreater(dimmed_count, 100, "Les mots non prononcés doivent comporter des pixels avec alpha ~82")

        # À t = 1.3s : tous les mots sont prononcés (age >= 0.12s pour tous)
        out_t13 = renderer._composite_head_ghost(canvas.copy(), scene, 1.3)
        alpha_hist_end = out_t13.split()[3].histogram()
        self.assertGreater(alpha_hist_end[255], 300, "Tous les mots doivent comporter des pixels alpha 255")

    def test_9to16_vertical_resolution_no_regression(self):
        """Vérifie que le format 9:16 portrait reste strictement inchangé (tiers supérieur ~20%, aucune régression)."""
        renderer_916 = MotionSubtitleRenderer(width=1080, height=1920, fps=30.0, layout_mode="full")
        self.assertEqual(renderer_916.head_center_y, int(1920 * 0.20))
        self.assertEqual(renderer_916.head_center_y, 384)

        canvas = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        scene = {
            "type": "head_lockup",
            "align": "left",
            "start": 0.0,
            "end": 2.0,
            "words": [
                {"text": "who have", "start": 0.0, "end": 0.5, "tier": "small", "color": "white", "anim": "slide_side"},
                {"text": "the life", "start": 0.5, "end": 2.0, "tier": "giant", "color": "white", "anim": "slide_up"},
            ],
        }
        out = renderer_916._composite_head_lockup(canvas, scene, 1.0)
        bbox = out.getbbox()
        self.assertIsNotNone(bbox)
        cy = (bbox[1] + bbox[3]) / 2.0
        cy_ratio = cy / 1920.0

        # En 9:16 portrait, le centre reste dans le tiers supérieur (autour de 20%, strictement < 30%)
        self.assertLess(cy_ratio, 0.30, f"En 9:16 le centre doit rester dans le tiers supérieur (< 0.30), obtenu: {cy_ratio:.3f}")
        self.assertGreater(cy_ratio, 0.15)

    def test_card_1to1_format_no_regression(self):
        """Vérifie que le format Card 1:1 reste strictement inchangé dans sa géométrie (tiers supérieur de la carte)."""
        renderer_card = MotionSubtitleRenderer(width=1080, height=1920, fps=30.0, layout_mode="crop_card_1to1")
        expected_cy = 460 + int(1000 * 0.18)  # 640 px
        self.assertEqual(renderer_card.head_center_y, expected_cy)

        canvas = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))
        scene = {
            "type": "head_lockup",
            "align": "left",
            "start": 0.0,
            "end": 2.0,
            "words": [
                {"text": "who have", "start": 0.0, "end": 0.5, "tier": "small", "color": "white", "anim": "slide_side"},
                {"text": "the life", "start": 0.5, "end": 2.0, "tier": "giant", "color": "white", "anim": "slide_up"},
            ],
        }
        out = renderer_card._composite_head_lockup(canvas, scene, 1.0)
        bbox = out.getbbox()
        self.assertIsNotNone(bbox)
        cy = (bbox[1] + bbox[3]) / 2.0

        # En Card 1:1, les textes sont dans la carte (y: 460..1460), centrés autour de 640px
        self.assertGreater(cy, 550)
        self.assertLess(cy, 750)
        # Les bandes noires restent vierges
        self.assertGreaterEqual(bbox[1], 460)
        self.assertLessEqual(bbox[3], 1460)

    def test_scene_rotation_diversity_and_scoping_of_opacity_phase(self):
        """
        Vérifie la directive utilisateur :
        L'animation d'opacité NE DOIT PAS être appliquée à tous les textes.
        Elle doit être intégrée dans la rotation cinétique (avec lockups, slide, flicker, b-roll).
        """
        words = []
        cur_t = 0.0
        sentences = [
            "so michael tell us",
            "why are so many single?",
            "well lily here is why",
            "there are many answers",
            "to that big question",
            "say we start with",
            "the big picture now",
            "whittle it all down",
            "little clear details",
            "what are men looking for?",
            "i believe men want",
            "peace and pure adventure.",
            "there are many sides",
        ]
        for s in sentences:
            for w in s.split():
                words.append({"word": w, "start": round(cur_t, 2), "end": round(cur_t + 0.30, 2)})
                cur_t += 0.35
            cur_t += 0.30

        planner = MotionPlanner()
        plan = planner.plan_from_words(words)
        validate_motion_plan(plan)

        types = [sc["type"] for sc in plan["scenes"]]
        ghost_count = sum(1 for t in types if t in ("head_ghost", "head_fade_sync"))
        lockup_count = sum(1 for t in types if t == "head_lockup")
        flicker_count = sum(1 for t in types if t == "head_flicker_punch")
        bar_count = sum(1 for t in types if t == "head_bar_punch")

        # La phase d'opacité doit être présente
        self.assertGreater(ghost_count, 0, "La phase head_ghost doit apparaître dans le plan")

        # Mais elle NE DOIT PAS écraser les autres types de scènes
        self.assertGreater(lockup_count, 0, "Les scènes head_lockup doivent subsister")
        self.assertGreater(flicker_count, 0, "Les scènes head_flicker_punch doivent subsister")
        self.assertGreater(bar_count, 0, "Les scènes head_bar_punch doivent subsister")
        self.assertLess(
            ghost_count,
            len(types) * 0.5,
            "L'animation d'opacité ne doit pas représenter plus de 50% des scènes (portée sélective)",
        )


if __name__ == "__main__":
    unittest.main()
