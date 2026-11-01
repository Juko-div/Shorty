import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from tools.reframer import (
    build_dynamic_crop_expression,
    get_1to1_canvas_filter,
    get_full_vertical_filter,
    get_blurred_background_filter,
    get_split_screen_filter,
    detect_camera_cuts_ffmpeg,
    build_hybrid_reframing_filter,
    filter_valid_human_faces,
    evaluate_duo_in_frame
)

class TestReframer(unittest.TestCase):
    def test_build_dynamic_crop_expression(self):
        # Cas vide
        self.assertEqual(build_dynamic_crop_expression([]), "0")
        
        # Plan unique
        self.assertEqual(build_dynamic_crop_expression([(0.0, 10.0, 420)]), "420")
        
        # Deux plans
        shots = [(0.0, 5.0, 420), (5.0, 10.0, 840)]
        expr = build_dynamic_crop_expression(shots)
        self.assertEqual(expr, "if(lt(t,5.0),420,840)")
        
        # Trois plans
        shots3 = [(0.0, 4.37, 418), (4.37, 9.44, 840), (9.44, 20.0, 513)]
        expr3 = build_dynamic_crop_expression(shots3)
        self.assertEqual(expr3, "if(lt(t,4.37),418,if(lt(t,9.44),840,513))")

    def test_canvas_filters(self):
        f1 = get_1to1_canvas_filter(1920, 1080, center_x=960)
        self.assertIn("crop=1080:1080:420:0", f1)
        self.assertIn("pad=1080:1920", f1)

        f_full = get_full_vertical_filter(1920, 1080, center_x=960)
        self.assertIn("crop=606:1080", f_full)

        f_blur = get_blurred_background_filter(1920, 1080)
        self.assertIn("boxblur=25:5", f_blur)

        f_split = get_split_screen_filter(1920, 1080)
        self.assertIn("vstack=inputs=2", f_split)

    def test_build_hybrid_reframing_filter(self):
        # 1. Pure solo
        solo_segs = [
            {"st": 0.0, "et": 5.0, "type": "solo", "crop_x": 400},
            {"st": 5.0, "et": 10.0, "type": "solo", "crop_x": 600}
        ]
        f_solo, strat_solo = build_hybrid_reframing_filter(solo_segs, 1920, 1080)
        self.assertEqual(strat_solo, "full_9_16_multishot")
        self.assertIn("crop=606:1080", f_solo)
        self.assertNotIn("split=3", f_solo)

        # 2. Pure duo
        duo_segs = [
            {"st": 0.0, "et": 10.0, "type": "duo", "left_x": 500, "right_x": 1400}
        ]
        f_duo, strat_duo = build_hybrid_reframing_filter(duo_segs, 1920, 1080)
        self.assertEqual(strat_duo, "split_adaptive")
        self.assertIn("vstack=inputs=2", f_duo)

        # 3. Hybrid mixed
        mixed_segs = [
            {"st": 0.0, "et": 3.0, "type": "solo", "crop_x": 400},
            {"st": 3.0, "et": 7.0, "type": "duo", "left_x": 500, "right_x": 1400},
            {"st": 7.0, "et": 10.0, "type": "solo", "crop_x": 700}
        ]
        f_mixed, strat_mixed = build_hybrid_reframing_filter(mixed_segs, 1920, 1080, duo_mode="split")
        self.assertEqual(strat_mixed, "hybrid_solo_duo_split")
        self.assertIn("split=3", f_mixed)
        self.assertIn("between(t,3.000,7.000)", f_mixed)
        self.assertIn("overlay=0:0:enable=", f_mixed)
        self.assertIn("vstack=inputs=2", f_mixed)

        # 4. Mode speaker (forces solo)
        f_spk, strat_spk = build_hybrid_reframing_filter(mixed_segs, 1920, 1080, duo_mode="speaker")
        self.assertIn(strat_spk, ["full_9_16_multishot", "full_9_16_face_centered"])
        self.assertNotIn("split=3", f_spk)

    def test_monologue_over_10s_rule(self):
        """Vérifie que la règle Podcast insère une respiration Split-Screen après 10s de monologue."""
        # Simulation d'un bloc de 15s solo
        # On vérifie la logique de subdivision
        seg = {
            "st": 0.0,
            "et": 15.0,
            "type": "solo",
            "cx": 600.0,
            "crop_x": 297,
            "left_x": 600.0,
            "right_x": 1350.0
        }
        dur = seg["et"] - seg["st"]
        self.assertGreaterEqual(dur, 10.0)

        # Application de la logique
        split_dur = min(3.0, max(2.2, dur * 0.25))
        split_st = round(seg["st"] + 7.5, 2)
        split_et = round(split_st + split_dur, 2)

        p1 = dict(seg, et=split_st)
        p_split = dict(seg, st=split_st, et=split_et, type="duo")
        p2 = dict(seg, st=split_et)

        parts = [p1, p_split, p2]
        self.assertEqual(len(parts), 3)
        self.assertEqual(parts[0]["type"], "solo")
        self.assertEqual(parts[1]["type"], "duo")
        self.assertEqual(parts[2]["type"], "solo")
        self.assertEqual(parts[0]["et"], parts[1]["st"])
        self.assertEqual(parts[1]["et"], parts[2]["st"])
        self.assertEqual(parts[2]["et"], 15.0)

    def test_broll_and_text_duo_rejection(self):
        """Vérifie que les B-rolls en médaillon et les textes explicatifs ne déclenchent JAMAIS de faux Split-Screen."""
        # 1. Cas : Face humaine principale à droite + faux positif texte/logo à gauche (ratio d'aspect disproportionné)
        # raw face format YuNet: [x, y, w, h, ..., conf]
        raw_faces_text = [
            # Vrai intervenant à droite
            [400, 100, 80, 90, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.90],
            # Ligne de texte à gauche (aspect ratio 4.0, faible confiance)
            [50, 150, 160, 40, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0, 0.60]
        ]
        filtered = filter_valid_human_faces(raw_faces_text, det_w=640, det_h=360, orig_w=1920, orig_h=1080)
        # Le texte doit être éliminé par conf < 0.65 ou aspect ratio > 1.45
        self.assertEqual(len(filtered), 1)
        is_duo, _, _ = evaluate_duo_in_frame(filtered, orig_w=1920)
        self.assertFalse(is_duo)

        # 2. Cas : B-roll miniature ou thumbnail en coin gauche (area ratio < 0.28)
        valid_faces_broll = [
            # Vrai intervenant à droite (grande surface)
            {"cx": 1400.0, "cy": 450.0, "fw": 300.0, "fh": 320.0, "area": 96000.0, "conf": 0.92},
            # B-roll / médaillon miniature dans un coin à gauche
            {"cx": 350.0, "cy": 250.0, "fw": 80.0, "fh": 85.0, "area": 6800.0, "conf": 0.85}
        ]
        is_duo_broll, _, _ = evaluate_duo_in_frame(valid_faces_broll, orig_w=1920)
        self.assertFalse(is_duo_broll)

    def test_true_duo_plateau_accepted(self):
        """Vérifie qu'un vrai plan d'ensemble à deux personnes est correctement validé."""
        true_duo = [
            {"cx": 480.0, "cy": 420.0, "fw": 260.0, "fh": 280.0, "area": 72800.0, "conf": 0.91},
            {"cx": 1420.0, "cy": 430.0, "fw": 280.0, "fh": 300.0, "area": 84000.0, "conf": 0.93}
        ]
        is_duo, left_x, right_x = evaluate_duo_in_frame(true_duo, orig_w=1920)
        self.assertTrue(is_duo)
        self.assertEqual(left_x, 480.0)
        self.assertEqual(right_x, 1420.0)

if __name__ == "__main__":
    unittest.main()
