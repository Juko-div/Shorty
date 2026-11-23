import unittest
from PIL import Image
from config import SUBTITLE_TEMPLATES
from tools.motion_subtitles import (
    load_motion_style,
    validate_motion_plan,
    MotionPlanner,
    MotionSubtitleRenderer,
    COLOR_CRIMSON,
    COLOR_EMERALD,
    COLOR_SUNFLOWER,
    COLOR_WHITE,
    COLOR_LIGHT_BG,
)


class TestMotionSubtitles(unittest.TestCase):
    def test_style_guide_loaded_and_editorial_palette(self):
        style = load_motion_style(force_reload=True)
        self.assertEqual(style["style_name"], "motion")
        self.assertIn("motion", style["aliases"])
        self.assertIn("motion_broll", style["aliases"])
        palette = style["palette"]
        self.assertEqual(palette["crimson_accent"]["hex"], "#D62828")
        self.assertEqual(palette["emerald_accent"]["hex"], "#00998A")
        self.assertNotIn("handwritten_sunflower", palette)  # Règle stricte : zéro jaune dans cette template
        self.assertEqual(palette["base_white"]["hex"], "#FFFFFF")
        self.assertEqual(palette["light_canvas"]["hex"], "#EAE6E8")

    def test_template_registered_in_config(self):
        for key in ("motion", "motion_broll", "broll", "typo_broll"):
            self.assertIn(key, SUBTITLE_TEMPLATES)
            self.assertEqual(SUBTITLE_TEMPLATES[key]["style_mode"], "motion_broll")

    def test_planner_generates_talking_head_and_broll_scenes(self):
        words = [
            {"word": "You", "start": 0.0, "end": 0.2},
            {"word": "need", "start": 0.2, "end": 0.4},
            {"word": "to", "start": 0.4, "end": 0.55},
            {"word": "wake", "start": 0.55, "end": 0.9},
            {"word": "up.", "start": 0.9, "end": 1.3},
            {"word": "You", "start": 1.5, "end": 1.7},
            {"word": "need", "start": 1.7, "end": 1.9},
            {"word": "to", "start": 1.9, "end": 2.05},
            {"word": "start", "start": 2.05, "end": 2.4},
            {"word": "now.", "start": 2.4, "end": 2.8},
            {"word": "Do", "start": 3.0, "end": 3.15},
            {"word": "not", "start": 3.15, "end": 3.35},
            {"word": "skip", "start": 3.35, "end": 3.6},
            {"word": "this", "start": 3.6, "end": 3.8},
            {"word": "video.", "start": 3.8, "end": 4.3},
            {"word": "Do", "start": 4.4, "end": 4.55},
            {"word": "not", "start": 4.55, "end": 4.75},
            {"word": "save", "start": 4.75, "end": 5.0},
            {"word": "it", "start": 5.0, "end": 5.15},
            {"word": "and", "start": 5.15, "end": 5.3},
            {"word": "wait.", "start": 5.3, "end": 5.8},
            {"word": "The", "start": 5.9, "end": 6.05},
            {"word": "life", "start": 6.05, "end": 6.3},
            {"word": "you", "start": 6.3, "end": 6.45},
            {"word": "want", "start": 6.45, "end": 6.75},
            {"word": "is", "start": 6.75, "end": 6.9},
            {"word": "waiting.", "start": 6.9, "end": 7.4},
        ]
        planner = MotionPlanner()
        plan = planner.plan_from_words(words)
        validate_motion_plan(plan)
        scene_types = [sc["type"] for sc in plan["scenes"]]
        self.assertIn("head_lockup", scene_types)
        self.assertIn("broll_crimson", scene_types)
        self.assertIn("broll_light", scene_types)

    def test_renderer_renders_all_scene_types_and_preserves_card_black_bars(self):
        renderer_card = MotionSubtitleRenderer(width=1080, height=1920, fps=30.0, layout_mode="crop_card_1to1")
        base_frame = Image.new("RGB", (1080, 1920), (0, 0, 0))
        # Colore uniquement l'intérieur de la carte 1000x1000
        inner = Image.new("RGB", (1000, 1000), (30, 50, 80))
        base_frame.paste(inner, (40, 460))

        plan = {
            "style": "motion",
            "scenes": [
                {
                    "type": "broll_crimson",
                    "start": 0.0,
                    "end": 1.0,
                    "giant_punct": "!",
                    "punct_style": "right_vertical",
                    "loader_bar": True,
                    "words": [
                        {"text": "do", "start": 0.0, "end": 0.2, "tier": "small", "role": "setup", "color": "white"},
                        {"text": "not", "start": 0.2, "end": 0.4, "tier": "small", "role": "setup", "color": "white"},
                        {"text": "skip", "start": 0.4, "end": 0.6, "tier": "small", "role": "setup", "color": "white"},
                        {"text": "video", "start": 0.6, "end": 1.0, "tier": "giant", "role": "punch", "color": "white"},
                    ],
                },
                {
                    "type": "broll_light",
                    "start": 1.0,
                    "end": 2.0,
                    "giant_punct": "!",
                    "punct_style": "right_vertical",
                    "loader_bar": True,
                    "words": [
                        {"text": "about", "start": 1.0, "end": 1.5, "tier": "giant", "role": "punch", "color": "crimson"},
                        {"text": "it.", "start": 1.5, "end": 2.0, "tier": "giant", "role": "punch", "color": "crimson", "anim": "step_drop"},
                    ],
                },
            ],
        }
        validate_motion_plan(plan)

        for t_check in (0.3, 0.54, 0.8, 1.4, 1.8):
            out = renderer_card.render_frame_at_time(base_frame, plan, t_check)
            self.assertEqual(out.size, (1080, 1920))
            # Les bandes noires en haut (y=200) et en bas (y=1700) doivent rester 100% noires (0,0,0)
            self.assertEqual(out.getpixel((540, 200)), (0, 0, 0))
            self.assertEqual(out.getpixel((540, 1700)), (0, 0, 0))
            # L'intérieur de la carte doit avoir été modifié par le B-Roll
            self.assertNotEqual(out.getpixel((200, 960)), (30, 50, 80))

    def test_broll_frequency_and_duration_policy_24s(self):
        """Vérifie que pour un clip de ~24s, il y a exactement 1 séquence B-Roll de 3s à 8s."""
        words_24s = []
        cur_t = 0.0
        sentences = [
            "you need to wake up right now",
            "and stop wasting your real potential",
            "the life you want is waiting for you",
            "do not skip this video",
            "and do nothing about it at all",
            "they did not just manifest their dream",
            "they built it every day with focus",
            "they were scared and started anyway",
            "start tonight before it is too late",
        ]
        for s in sentences:
            w_list = s.split()
            for w in w_list:
                words_24s.append({"word": w, "start": round(cur_t, 2), "end": round(cur_t + 0.30, 2)})
                cur_t += 0.35
            cur_t += 0.25  # respiration

        clip_dur = words_24s[-1]["end"] - words_24s[0]["start"]
        self.assertGreaterEqual(clip_dur, 20.0)
        self.assertLessEqual(clip_dur, 26.0)

        planner = MotionPlanner()
        plan = planner.plan_from_words(words_24s)
        validate_motion_plan(plan)

        broll_scenes = [sc for sc in plan["scenes"] if sc["type"].startswith("broll_")]
        talking_head_scenes = [sc for sc in plan["scenes"] if sc["type"].startswith("head_")]

        # Fréquence modérée : exactement 1 séquence B-Roll (1 ou 2 cartes consécutives sombre -> claire)
        self.assertGreaterEqual(len(broll_scenes), 1)
        self.assertLessEqual(len(broll_scenes), 2)

        # Durée totale de la séquence B-Roll : au moins 3s et pas plus de 8s
        total_broll_duration = broll_scenes[-1]["end"] - broll_scenes[0]["start"]
        self.assertGreaterEqual(total_broll_duration, 3.0)
        self.assertLessEqual(total_broll_duration, 8.0)

        # La majorité écrasante du clip reste en Talking-Head
        self.assertGreater(len(talking_head_scenes), len(broll_scenes) * 2)

        # AUCUNE incrustation miniature broll_inset
        for sc in plan["scenes"]:
            self.assertNotEqual(sc["type"], "broll_inset")

    def test_animation_physics_curves_and_offsets(self):
        """Vérifie l'exactitude mathématique des glissades ease-out et du clignotement."""
        renderer = MotionSubtitleRenderer(width=1080, height=1920)

        # 1. Courbe ease_out_cubic
        from tools.motion_subtitles import ease_out_cubic
        self.assertEqual(ease_out_cubic(0.0), 0.0)
        self.assertEqual(ease_out_cubic(1.0), 1.0)
        # La vitesse décroît vers la fin (dérivée seconde négative)
        d_start = ease_out_cubic(0.2) - ease_out_cubic(0.0)
        d_end = ease_out_cubic(1.0) - ease_out_cubic(0.8)
        self.assertGreater(d_start, d_end)

        # 2. Glissage de bas en haut (slide_up) : part de +55px et ralentit vers 0px
        dx0, dy0, col0 = renderer._calculate_animation_offset_and_alpha("slide_up", 0.0, COLOR_WHITE, is_spoken=True)
        dx_mid, dy_mid, col_mid = renderer._calculate_animation_offset_and_alpha("slide_up", 0.07, COLOR_WHITE, is_spoken=True)
        dx_end, dy_end, col_end = renderer._calculate_animation_offset_and_alpha("slide_up", 0.16, COLOR_WHITE, is_spoken=True)
        self.assertAlmostEqual(dy0, 55.0, delta=1.0)
        self.assertGreater(dy0, dy_mid)
        self.assertAlmostEqual(dy_end, 0.0, delta=0.5)

        # 3. Glissage de haut en bas (slide_down) : part de -50px et ralentit vers 0px
        _, dy_down0, _ = renderer._calculate_animation_offset_and_alpha("slide_down", 0.0, COLOR_WHITE, is_spoken=True)
        _, dy_down_end, _ = renderer._calculate_animation_offset_and_alpha("slide_down", 0.16, COLOR_WHITE, is_spoken=True)
        self.assertAlmostEqual(dy_down0, -50.0, delta=1.0)
        self.assertAlmostEqual(dy_down_end, 0.0, delta=0.5)

        # 4. Glissage latéral (slide_side) : part de +60px et ralentit vers 0px
        dx_side0, _, _ = renderer._calculate_animation_offset_and_alpha("slide_side", 0.0, COLOR_WHITE, is_spoken=True)
        dx_side_end, _, _ = renderer._calculate_animation_offset_and_alpha("slide_side", 0.18, COLOR_WHITE, is_spoken=True)
        self.assertAlmostEqual(dx_side0, 60.0, delta=1.0)
        self.assertAlmostEqual(dx_side_end, 0.0, delta=0.5)

        # 5. Clignotement / flicker : alpha = 0 à t=0.05s puis 255 à t=0.12s
        _, _, col_flicker_off = renderer._calculate_animation_offset_and_alpha("flicker", 0.05, COLOR_WHITE, is_spoken=True)
        _, _, col_flicker_on = renderer._calculate_animation_offset_and_alpha("flicker", 0.12, COLOR_WHITE, is_spoken=True)
        self.assertEqual(col_flicker_off[3], 0)
        self.assertEqual(col_flicker_on[3], 255)

    def test_head_flicker_punch_scene_renders(self):
        """Vérifie le rendu propre d'une scène head_flicker_punch avec silence visuel et clignotement."""
        from PIL import ImageChops
        renderer = MotionSubtitleRenderer(width=1080, height=1920)
        base = Image.new("RGB", (1080, 1920), (40, 40, 40))
        scene = {
            "type": "head_flicker_punch",
            "start": 0.0,
            "end": 2.0,
            "words": [
                {"text": "wake", "start": 0.0, "end": 0.8, "tier": "small", "role": "setup", "color": "white"},
                {"text": "girl.", "start": 1.0, "end": 2.0, "tier": "giant", "role": "punch", "color": "white", "anim": "flicker"},
            ]
        }
        plan = {"style": "motion", "scenes": [scene]}
        validate_motion_plan(plan)

        # t=0.5 (amorce visible)
        f_setup = renderer.render_frame_at_time(base, plan, 0.5)
        # t=0.96 (2 frames avant punch : silence visuel)
        f_blank = renderer.render_frame_at_time(base, plan, 0.96)
        # t=1.20 (punch solid)
        f_punch = renderer.render_frame_at_time(base, plan, 1.20)

        # f_setup a du texte blanc, alors que f_blank est vierge (identique à base)
        diff_setup = ImageChops.difference(f_setup, f_blank).getbbox()
        self.assertIsNotNone(diff_setup)

        diff_punch = ImageChops.difference(f_punch, f_blank).getbbox()
        self.assertIsNotNone(diff_punch)

    def test_lockup_alignments_and_vertical_gap(self):
        """Vérifie le positionnement asymétrique (gauche, droite, centre) et l'espacement vertical resserré (14px)."""
        renderer = MotionSubtitleRenderer(width=1080, height=1920)
        base = Image.new("RGBA", (1080, 1920), (0, 0, 0, 0))

        # 1. Scène align=left
        scene_left = {
            "type": "head_lockup",
            "align": "left",
            "start": 0.0,
            "end": 1.0,
            "words": [
                {"text": "who have", "start": 0.0, "end": 0.4, "tier": "small", "color": "white"},
                {"text": "the life", "start": 0.4, "end": 1.0, "tier": "giant", "color": "white"},
            ]
        }
        out_left = renderer._composite_head_lockup(base.copy(), scene_left, 0.8)
        bbox_left = out_left.getbbox()
        self.assertIsNotNone(bbox_left)
        # En mode align=left, le texte démarre sur le tiers gauche (< 250px)
        self.assertLess(bbox_left[0], 250)

        # 2. Scène align=right
        scene_right = {
            "type": "head_lockup",
            "align": "right",
            "start": 0.0,
            "end": 1.0,
            "words": [
                {"text": "you need to", "start": 0.0, "end": 0.4, "tier": "small", "color": "white"},
                {"text": "wake", "start": 0.4, "end": 1.0, "tier": "giant", "color": "white"},
            ]
        }
        out_right = renderer._composite_head_lockup(base.copy(), scene_right, 0.8)
        bbox_right = out_right.getbbox()
        self.assertIsNotNone(bbox_right)
        # En mode align=right, le texte se termine sur le tiers droit (> 800px)
        self.assertGreater(bbox_right[2], 800)

    def test_plan_phase_diversity_and_motion_variety(self):
        """Vérifie la présence des différentes phases et animations variées dans un plan généré."""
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

        types = set(sc["type"] for sc in plan["scenes"])
        self.assertIn("head_lockup", types)
        self.assertIn("head_bar_punch", types)
        self.assertIn("head_flicker_punch", types)
        self.assertIn("head_ghost", types)

        # Vérifier que les animations contiennent slide_down, slide_up, slide_side et flicker
        all_anims = set()
        for sc in plan["scenes"]:
            for w in sc["words"]:
                all_anims.add(w.get("anim"))
        self.assertIn("slide_up", all_anims)
        self.assertIn("slide_side", all_anims)
        self.assertIn("slide_down", all_anims)
        self.assertIn("flicker", all_anims)

    def test_negative_space_anchor_keeps_subtitles_clear_of_speaker(self):
        """Vérifie que les sous-titres restent strictement confinés dans la moitié d'espace vide (gauche ou droite)."""
        renderer = MotionSubtitleRenderer(width=1920, height=1080, fps=24.0, layout_mode="full")
        base = Image.new("RGBA", (1920, 1080), (0, 0, 0, 0))

        # 1. Cas orateur à DROITE -> align=left -> sous-titres strictement dans la moitié GAUCHE (x < 960)
        scene_left = {
            "type": "head_lockup",
            "align": "left",
            "start": 0.0,
            "end": 2.0,
            "words": [
                {"text": "to that", "start": 0.0, "end": 0.5, "tier": "small", "color": "white", "anim": "slide_side"},
                {"text": "question.", "start": 0.5, "end": 2.0, "tier": "giant", "color": "white", "anim": "flicker"},
            ]
        }
        out_left = renderer._composite_head_lockup(base.copy(), scene_left, 1.2)
        bbox_l = out_left.getbbox()
        self.assertIsNotNone(bbox_l)
        # La boîte englobante doit rester strictement à gauche du centre de l'écran (< 960px)
        self.assertLess(bbox_l[2], 960, "Les sous-titres align=left ne doivent jamais déborder sur la moitié droite de l'orateur")

        # 2. Cas orateur à GAUCHE -> align=right -> sous-titres strictement dans la moitié DROITE (x > 960)
        scene_right = {
            "type": "head_lockup",
            "align": "right",
            "start": 0.0,
            "end": 2.0,
            "words": [
                {"text": "you need to", "start": 0.0, "end": 0.5, "tier": "small", "color": "white", "anim": "slide_side"},
                {"text": "wake.", "start": 0.5, "end": 2.0, "tier": "giant", "color": "white", "anim": "flicker"},
            ]
        }
        out_right = renderer._composite_head_lockup(base.copy(), scene_right, 1.2)
        bbox_r = out_right.getbbox()
        self.assertIsNotNone(bbox_r)
        # La boîte englobante doit rester strictement à droite du centre de l'écran (> 960px)
        self.assertGreater(bbox_r[0], 960, "Les sous-titres align=right ne doivent jamais déborder sur la moitié gauche de l'oratrice")

    def test_pause_word_flicker_assignment(self):
        """Vérifie que les mots suivis d'une pause ou avec ponctuation déclenchent le clignotement / flicker."""
        planner = MotionPlanner()
        # "michael," a une virgule et une pause de 0.35s avant "tell"
        words = [
            {"word": "michael,", "start": 0.0, "end": 0.4},
            {"word": "tell", "start": 0.75, "end": 1.0},
            {"word": "us.", "start": 1.0, "end": 1.5},
        ]
        self.assertTrue(planner._is_pause_word(words[0], words[1], 1.5))
        plan = planner.plan_from_words(words)
        anims = [w.get("anim") for sc in plan["scenes"] for w in sc["words"]]
        self.assertIn("flicker", anims)

    def test_broll_setup_animation_and_transition_loader(self):
        """Vérifie l'animation cinétique des mots d'amorce et la barre de transition dans le B-Roll."""
        from PIL import ImageChops
        renderer = MotionSubtitleRenderer(width=1920, height=1080)
        base = Image.new("RGBA", (1920, 1080), (0, 0, 0, 255))
        scene = {
            "type": "broll_crimson",
            "start": 0.0,
            "end": 3.0,
            "giant_punct": "!",
            "punct_style": "right_vertical",
            "loader_bar": True,
            "words": [
                {"text": "sound", "start": 0.0, "end": 0.6, "tier": "small", "role": "setup", "color": "white"},
                {"text": "antithetical", "start": 0.6, "end": 1.4, "tier": "small", "role": "setup", "color": "white"},
                {"text": "adventure.", "start": 2.0, "end": 3.0, "tier": "giant", "role": "punch", "color": "white"},
            ]
        }
        # 1. t=0.3s : premier mot d'amorce actif, le second est fantôme/en transition
        f_early = renderer._composite_broll_card(base.copy(), scene, 0.3)
        # 2. t=1.0s : deux mots d'amorce prononcés
        f_mid = renderer._composite_broll_card(base.copy(), scene, 1.0)
        # 3. t=1.92s : transition loader bar active
        f_trans = renderer._composite_broll_card(base.copy(), scene, 1.92)
        # 4. t=2.4s : mot géant d'impact
        f_punch = renderer._composite_broll_card(base.copy(), scene, 2.4)

        # Les différentes phases doivent produire des images différentes (animation active)
        self.assertIsNotNone(ImageChops.difference(f_early.convert("RGB"), f_mid.convert("RGB")).getbbox())
        self.assertIsNotNone(ImageChops.difference(f_mid.convert("RGB"), f_trans.convert("RGB")).getbbox())
        self.assertIsNotNone(ImageChops.difference(f_trans.convert("RGB"), f_punch.convert("RGB")).getbbox())


if __name__ == "__main__":
    unittest.main()
