"""
Tests unitaires pour le module de bleeping et censure des grossièretés (tools/bleeper.py).
Chantier 04 de la Roadmap.
"""

import unittest
from tools.bleeper import (
    normalize_token,
    is_profanity,
    mask_profane_word,
    find_profanities_in_words,
    build_bleep_intervals,
    build_audio_bleep_filter,
    audit_transcript_profanities,
    resolve_bleep_sound,
    get_available_bleep_sounds,
    generate_coin_cling_sound,
    generate_bell_ding_sound,
    BLEEP_SOUND_REGISTRY
)

class TestBleeper(unittest.TestCase):
    def test_normalization(self):
        self.assertEqual(normalize_token("fuck!"), "fuck")
        self.assertEqual(normalize_token("...FUCK..."), "fuck")
        self.assertEqual(normalize_token("enculé"), "encule")
        self.assertEqual(normalize_token("bâtard,"), "batard")
        self.assertEqual(normalize_token("fuuuuck"), "fuck")
        self.assertEqual(normalize_token("shiiiit!"), "shit")

    def test_is_profanity_detection(self):
        # Mots anglais
        self.assertTrue(is_profanity("fuck"))
        self.assertTrue(is_profanity("FUCKING"))
        self.assertTrue(is_profanity("motherfucker"))
        self.assertTrue(is_profanity("shit"))
        self.assertTrue(is_profanity("bullshit"))
        self.assertTrue(is_profanity("bitch"))
        self.assertTrue(is_profanity("asshole"))
        self.assertTrue(is_profanity("cunt"))

        # Mots français
        self.assertTrue(is_profanity("putain"))
        self.assertTrue(is_profanity("PUTAIN!"))
        self.assertTrue(is_profanity("merde"))
        self.assertTrue(is_profanity("connard"))
        self.assertTrue(is_profanity("connasse"))
        self.assertTrue(is_profanity("salope"))
        self.assertTrue(is_profanity("enculé"))
        self.assertTrue(is_profanity("chier"))
        self.assertTrue(is_profanity("bordel"))

        # Mots déjà censurés avec des astérisques (Whisper / YouTube)
        self.assertTrue(is_profanity("f***"))
        self.assertTrue(is_profanity("f**k"))
        self.assertTrue(is_profanity("s***"))
        self.assertTrue(is_profanity("b****"))

        # Mots innocents (aucun faux positif autorisé !)
        self.assertFalse(is_profanity("assistant"))
        self.assertFalse(is_profanity("class"))
        self.assertFalse(is_profanity("pass"))
        self.assertFalse(is_profanity("canal"))
        self.assertFalse(is_profanity("canard"))
        self.assertFalse(is_profanity("bonjour"))
        self.assertFalse(is_profanity("pendant"))
        self.assertFalse(is_profanity("bordeaux"))

        # Faux-amis selon la langue (ex: 'bite' en français vs en anglais)
        self.assertTrue(is_profanity("bite", lang="fr"))
        self.assertFalse(is_profanity("bite", lang="en"))

    def test_mask_profane_word(self):
        # Format attendu : f***, p*****, etc.
        self.assertEqual(mask_profane_word("fuck"), "f***")
        self.assertEqual(mask_profane_word("fucking"), "f******")
        self.assertEqual(mask_profane_word("FUCK"), "F***")
        self.assertEqual(mask_profane_word("Fuck"), "F***")
        self.assertEqual(mask_profane_word("putain"), "p*****")
        self.assertEqual(mask_profane_word("merde"), "m****")

        # Conservation des mots déjà censurés
        self.assertEqual(mask_profane_word("f***"), "f***")
        self.assertEqual(mask_profane_word('"f***!"'), '"f***!"')
        self.assertEqual(mask_profane_word("s***"), "s***")

        # Conservation de la ponctuation environnante
        self.assertEqual(mask_profane_word('"fuck!"'), '"f***!"')
        self.assertEqual(mask_profane_word("(shit)"), "(s***)")
        self.assertEqual(mask_profane_word("putain..."), "p*****...")

    def test_find_profanities_in_words(self):
        words = [
            {"word": "Hello", "start": 1.0, "end": 1.4},
            {"word": "this", "start": 1.5, "end": 1.8},
            {"word": "is", "start": 1.9, "end": 2.1},
            {"word": "fucking", "start": 2.2, "end": 2.7},
            {"word": "awesome", "start": 2.8, "end": 3.4},
            {"word": "putain", "start": 3.5, "end": 3.9},
        ]
        found = find_profanities_in_words(words, clip_start=0.0, clip_end=4.0)
        self.assertEqual(len(found), 2)
        self.assertEqual(found[0]["clean_word"], "fucking")
        self.assertEqual(found[0]["masked_word"], "f******")
        self.assertEqual(found[1]["clean_word"], "putain")

        # Fenêtre temporelle réduite
        found_sub = find_profanities_in_words(words, clip_start=2.0, clip_end=3.0)
        self.assertEqual(len(found_sub), 1)
        self.assertEqual(found_sub[0]["clean_word"], "fucking")
        self.assertAlmostEqual(found_sub[0]["rel_start"], 0.2, places=2)

    def test_build_bleep_intervals(self):
        profanities = [
            {"rel_start": 1.0, "rel_end": 1.4},
            {"rel_start": 1.45, "rel_end": 1.8},  # Très proche -> doit être fusionné
            {"rel_start": 4.0, "rel_end": 4.5},
        ]
        intervals = build_bleep_intervals(profanities, clip_duration=6.0, padding=0.05, min_gap_merge=0.15)
        # Deux intervalles au lieu de 3 grâce à la fusion
        self.assertEqual(len(intervals), 2)
        # Premier intervalle fusionné : de ~0.95 à ~1.85
        self.assertAlmostEqual(intervals[0][0], 0.95, places=2)
        self.assertAlmostEqual(intervals[0][1], 1.85, places=2)
        # Deuxième intervalle : de ~3.95 à ~4.55
        self.assertAlmostEqual(intervals[1][0], 3.95, places=2)
        self.assertAlmostEqual(intervals[1][1], 4.55, places=2)

    def test_build_audio_bleep_filter(self):
        intervals = [(1.0, 1.5), (3.0, 3.5)]

        # 1. Mode canard (par défaut avec étirement élastique)
        filter_str_duck, out_label_duck = build_audio_bleep_filter(intervals, clip_duration=5.0, sound_type="duck")
        self.assertEqual(out_label_duck, "[aout]")
        self.assertIn("amovie=", filter_str_duck)
        self.assertIn("adelay=delays=1000|1000", filter_str_duck)
        self.assertIn("adelay=delays=3000|3000", filter_str_duck)
        self.assertIn("between(t,1.000,1.500)", filter_str_duck)
        self.assertIn("amix=inputs=2", filter_str_duck)

        # 1b. Mode canard avec 1 seul juron
        single_duck, _ = build_audio_bleep_filter([(2.0, 2.5)], clip_duration=5.0, sound_type="duck")
        self.assertIn("adelay=delays=2000|2000", single_duck)
        self.assertIn("[a_ducks]", single_duck)

        # 2. Mode sinusoïdal classique 1000Hz
        filter_str_sine, out_label_sine = build_audio_bleep_filter(intervals, clip_duration=5.0, sound_type="sine")
        self.assertEqual(out_label_sine, "[aout]")
        self.assertIn("sine=frequency=1000", filter_str_sine)
        self.assertIn("between(t,1.000,1.500)", filter_str_sine)
        self.assertIn("between(t,3.000,3.500)", filter_str_sine)
        self.assertIn("amix=inputs=2", filter_str_sine)
        self.assertIn("normalize=0", filter_str_sine)

        # Aucun intervalle -> None
        self.assertIsNone(build_audio_bleep_filter([], clip_duration=5.0))

    def test_elastic_duck(self):
        from tools.bleeper import get_or_create_elastic_duck
        import wave
        
        # Test 1: durée courte -> fichier de base
        f_base = get_or_create_elastic_duck(0.30)
        self.assertTrue(f_base.exists())
        self.assertEqual(f_base.name, "rubber_duck.wav")

        # Test 2: durée longue (0.75s) -> fichier élastique étiré
        f_stretched = get_or_create_elastic_duck(0.75)
        self.assertTrue(f_stretched.exists())
        self.assertIn("750ms", f_stretched.name)
        with wave.open(str(f_stretched), "rb") as w:
            dur = w.getnframes() / w.getframerate()
            self.assertAlmostEqual(dur, 0.75, places=2)

    def test_audit_transcript_profanities(self):
        transcript_data = {
            "segments": [
                {
                    "words": [
                        {"word": "What", "start": 0.0, "end": 0.5},
                        {"word": "the", "start": 0.6, "end": 0.8},
                        {"word": "fuck", "start": 0.9, "end": 1.3},
                    ]
                },
                {
                    "words": [
                        {"word": "Merde", "start": 2.0, "end": 2.5},
                        {"word": "alors", "start": 2.6, "end": 3.0},
                    ]
                }
            ]
        }
        res = audit_transcript_profanities(transcript_data)
        self.assertEqual(res["total_profanities"], 2)
        self.assertEqual(res["frequency_by_word"]["fuck"], 1)
        self.assertEqual(res["frequency_by_word"]["merde"], 1)

    def test_resolve_bleep_sound(self):
        # Noms canoniques
        self.assertEqual(resolve_bleep_sound("duck")["id"], "duck")
        self.assertEqual(resolve_bleep_sound("coin")["id"], "coin")
        self.assertEqual(resolve_bleep_sound("bell")["id"], "bell")
        self.assertEqual(resolve_bleep_sound("sine")["id"], "sine")

        # Alias populaires (argent, cash, cling, kaching)
        self.assertEqual(resolve_bleep_sound("cling")["id"], "coin")
        self.assertEqual(resolve_bleep_sound("cash")["id"], "coin")
        self.assertEqual(resolve_bleep_sound("money")["id"], "coin")
        self.assertEqual(resolve_bleep_sound("argent")["id"], "coin")
        self.assertEqual(resolve_bleep_sound("kaching")["id"], "coin")

        # Alias cloche / ding
        self.assertEqual(resolve_bleep_sound("ding")["id"], "bell")
        self.assertEqual(resolve_bleep_sound("cloche")["id"], "bell")

        # Alias bip
        self.assertEqual(resolve_bleep_sound("bip")["id"], "sine")
        self.assertEqual(resolve_bleep_sound("beep")["id"], "sine")

        # Valeur inconnue ou None -> Fallback sur duck
        self.assertEqual(resolve_bleep_sound("inconnu")["id"], "duck")
        self.assertEqual(resolve_bleep_sound(None)["id"], "duck")

    def test_available_bleep_sounds(self):
        sounds = get_available_bleep_sounds()
        self.assertIn("duck", sounds)
        self.assertIn("coin", sounds)
        self.assertIn("bell", sounds)
        self.assertIn("sine", sounds)

    def test_generate_coin_cling_sound(self):
        import wave
        p = generate_coin_cling_sound()
        self.assertTrue(p.exists())
        self.assertTrue(p.stat().st_size > 1000)
        with wave.open(str(p), "rb") as w:
            self.assertEqual(w.getnchannels(), 2)
            self.assertEqual(w.getframerate(), 48000)
            dur = w.getnframes() / w.getframerate()
            self.assertAlmostEqual(dur, 0.85, places=2)

    def test_build_audio_bleep_filter_coin(self):
        intervals = [(1.2, 1.6)]
        filter_str, out_label = build_audio_bleep_filter(intervals, clip_duration=5.0, sound_type="coin")
        self.assertEqual(out_label, "[aout]")
        self.assertIn("coin_cling.wav", filter_str)
        self.assertIn("adelay=delays=1200|1200", filter_str)
        self.assertIn("[a_sfx]", filter_str)
        self.assertIn("between(t,1.200,1.600)", filter_str)

    def test_build_audio_bleep_filter_bell(self):
        intervals = [(2.5, 3.0)]
        filter_str, out_label = build_audio_bleep_filter(intervals, clip_duration=5.0, sound_type="bell")
        self.assertEqual(out_label, "[aout]")
        self.assertIn("bell_ding.wav", filter_str)
        self.assertIn("adelay=delays=2500|2500", filter_str)
        self.assertIn("[a_sfx]", filter_str)

if __name__ == "__main__":
    unittest.main()
