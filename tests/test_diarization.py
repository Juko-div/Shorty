import unittest
import numpy as np

from tools.diarization import (
    SpeakerProfile,
    extract_spectral_features_at_time,
    calibrate_speaker_profiles,
    classify_active_speaker_multimodal,
)


class TestDiarizationMultimodal(unittest.TestCase):
    """Tests unitaires pour la diarisation et discrimination multimodale (Chantier 4)."""

    def setUp(self):
        self.sr = 16000

    def test_extract_spectral_features_synthetic(self):
        """Vérifie l'extraction du pitch F0, RMS, centroïde et bandes de formants."""
        duration = 1.0
        t = np.linspace(0, duration, int(self.sr * duration), endpoint=False)
        # Signal voix masculine synthétique à 120 Hz + harmonique à 240 Hz
        sig = (0.5 * np.sin(2 * np.pi * 120 * t) + 0.3 * np.sin(2 * np.pi * 240 * t)).astype(np.float32)

        feats = extract_spectral_features_at_time(sig, self.sr, 0.5)
        self.assertAlmostEqual(feats["f0"], 120.0, delta=4.0)
        self.assertGreater(feats["confidence"], 0.6)
        self.assertGreater(feats["rms"], 0.1)
        self.assertGreater(feats["centroid"], 100.0)
        self.assertEqual(len(feats["bands"]), 4)
        self.assertAlmostEqual(float(np.sum(feats["bands"])), 1.0, places=4)

    def test_same_pitch_different_formants_discrimination(self):
        """
        Cas critique résolu par le Chantier 4 :
        Deux hommes parlent au même pitch (130 Hz), mais ont des timbres différents (conduit vocal).
        L'analyse spectrale doit les discriminer là où l'autocorrélation F0 simple échouait.
        """
        # Locuteur A : énergie concentrée sur formants bas (voix grave, fermée)
        prof_a = SpeakerProfile(
            name="left",
            f0_median=130.0,
            spectral_centroid=600.0,
            band_energies=np.array([0.70, 0.20, 0.08, 0.02], dtype=np.float32)
        )

        # Locuteur B : énergie concentrée sur formants médiums/aigus (voix claire, nasale)
        prof_b = SpeakerProfile(
            name="right",
            f0_median=130.0,
            spectral_centroid=1800.0,
            band_energies=np.array([0.25, 0.30, 0.35, 0.10], dtype=np.float32)
        )

        # Échantillon audio test correspondant au timbre de A
        sample_a_bands = np.array([0.68, 0.22, 0.07, 0.03], dtype=np.float32)
        dist_to_a = prof_a.compute_distance(130.0, 620.0, sample_a_bands)
        dist_to_b = prof_b.compute_distance(130.0, 620.0, sample_a_bands)

        self.assertLess(dist_to_a, dist_to_b, "L'échantillon de A doit être plus proche de A que de B")

        # Échantillon audio test correspondant au timbre de B
        sample_b_bands = np.array([0.22, 0.32, 0.36, 0.10], dtype=np.float32)
        dist_to_a_from_b = prof_a.compute_distance(130.0, 1750.0, sample_b_bands)
        dist_to_b_from_b = prof_b.compute_distance(130.0, 1750.0, sample_b_bands)

        self.assertLess(dist_to_b_from_b, dist_to_a_from_b, "L'échantillon de B doit être plus proche de B que de A")

    def test_multimodal_lip_movement_resolves_ambiguous_voice(self):
        """
        Si les timbres sont ambigus ou quasi identiques,
        le mouvement labial tranche immédiatement vers le vrai locuteur actif.
        """
        prof_left = SpeakerProfile("left", f0_median=150.0)
        prof_right = SpeakerProfile("right", f0_median=150.0)

        audio_features = {
            "f0": 150.0,
            "confidence": 0.5,
            "rms": 0.08,
            "centroid": 1200.0,
            "bands": np.array([0.25, 0.25, 0.25, 0.25], dtype=np.float32)
        }

        # Interlocuteur gauche parle activement (mouvements labiaux élevés)
        # Interlocuteur droit écoute en silence
        winner_left = classify_active_speaker_multimodal(
            audio_features=audio_features,
            diff_left_lip=8.5,
            diff_right_lip=0.5,
            profile_left=prof_left,
            profile_right=prof_right
        )
        self.assertEqual(winner_left, "left")

        # Interlocuteur droit parle activement
        winner_right = classify_active_speaker_multimodal(
            audio_features=audio_features,
            diff_left_lip=0.5,
            diff_right_lip=9.2,
            profile_left=prof_left,
            profile_right=prof_right
        )
        self.assertEqual(winner_right, "right")

    def test_chewing_without_voice_does_not_steal_focus(self):
        """
        Si un interlocuteur mâche ou rit silencieusement (faible RMS ou audio nul),
        la diarisation ne bascule pas le cadrage sur lui.
        """
        prof_left = SpeakerProfile("left", f0_median=200.0)
        prof_right = SpeakerProfile("right", f0_median=120.0)

        # Silence vocal ou bruit de fond ambiant
        audio_silent = {
            "f0": 0.0,
            "confidence": 0.0,
            "rms": 1e-5,
            "centroid": 0.0,
            "bands": np.zeros(4, dtype=np.float32)
        }

        # Mastication sans élocution de la personne de droite
        res = classify_active_speaker_multimodal(
            audio_features=audio_silent,
            diff_left_lip=0.2,
            diff_right_lip=4.0,
            profile_left=prof_left,
            profile_right=prof_right
        )
        # Doit s'abstenir de voler la vedette
        self.assertIn(res, [None, "left"])

    def test_transcript_speaker_hint_precedence(self):
        """Vérifie qu'une vérité terrain du transcript (annoté par IA/Whisper) prime sur l'heuristique."""
        prof_left = SpeakerProfile("left", f0_median=120.0)
        prof_right = SpeakerProfile("right", f0_median=240.0)

        audio_features = {"f0": 120.0, "rms": 0.05}
        result = classify_active_speaker_multimodal(
            audio_features=audio_features,
            diff_left_lip=1.0,
            diff_right_lip=1.0,
            profile_left=prof_left,
            profile_right=prof_right,
            transcript_speaker_hint="right"
        )
        self.assertEqual(result, "right")


if __name__ == "__main__":
    unittest.main()
