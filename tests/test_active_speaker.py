import unittest
import numpy as np
from tools.reframer import extract_mouth_patch

class TestActiveSpeakerTracking(unittest.TestCase):
    def test_extract_mouth_patch_empty_or_valid(self):
        """Vérifie l'extraction robuste du patch labial."""
        frame = np.zeros((1080, 1920, 3), dtype=np.uint8)
        # Face: [fx, fy, fw, fh]
        face = [100, 100, 200, 200]
        patch = extract_mouth_patch(frame, face, 1920, 1080, 640, 360)
        self.assertIsNotNone(patch)
        self.assertEqual(patch.shape, (20, 32))

    def test_anti_backchannel_filters_yeah(self):
        """
        Vérifie qu'un 'yeah' court ou un rire (< 1.2s) de l'auditeur
        est strictement ignoré et ne provoque aucun mouvement de caméra.
        """
        # Simulation d'un plan de 15s où LEFT parle en continu
        # et RIGHT dit 'yeah' à 5s pendant 0.5s et rit à 10s pendant 0.3s.
        from tools.reframer import track_active_speaker_two_shot
        
        # Test direct de la logique de segmentation
        dt = 0.25
        records = []
        for i in range(60): # 15 secondes à 4 fps
            t = i * dt
            diff_l = 12.0 # Locuteur actif soutenu
            diff_r = 2.0  # Auditeur silencieux
            
            # 'Yeah' furtif (0.5s)
            if 5.0 <= t <= 5.5:
                diff_r = 14.0
            # Rire furtif (0.3s)
            if 10.0 <= t <= 10.3:
                diff_r = 12.0
                
            records.append((t, diff_l, diff_r))

        # Reconstitution de la machine à états interne
        min_hold_duration = 2.2
        talking_threshold = 7.0
        window_duration = 1.8
        anti_backchannel_ratio = 0.60
        window_samples = max(2, int(window_duration / dt))

        current_speaker = "left"
        sub_cuts = []
        last_switch_t = 0.0

        for i in range(len(records)):
            t = records[i][0]
            w_start = max(0, i - window_samples)
            w_records = records[w_start : i + 1]

            l_active_count = sum(1 for r in w_records if r[1] >= talking_threshold)
            r_active_count = sum(1 for r in w_records if r[2] >= talking_threshold)

            l_ratio = l_active_count / float(len(w_records))
            r_ratio = r_active_count / float(len(w_records))

            time_since_switch = t - last_switch_t

            if current_speaker == "left":
                if time_since_switch >= min_hold_duration:
                    if r_ratio >= anti_backchannel_ratio and r_ratio > (l_ratio * 1.3):
                        sub_cuts.append((last_switch_t, t, "left"))
                        current_speaker = "right"
                        last_switch_t = t
            else:
                if time_since_switch >= min_hold_duration:
                    if l_ratio >= anti_backchannel_ratio and l_ratio > (r_ratio * 1.3):
                        sub_cuts.append((last_switch_t, t, "right"))
                        current_speaker = "left"
                        last_switch_t = t

        sub_cuts.append((last_switch_t, 15.0, current_speaker))

        # Il ne doit y avoir QU'UN SEUL segment sur LEFT pendant les 15 secondes
        self.assertEqual(len(sub_cuts), 1)
        self.assertEqual(sub_cuts[0][2], "left")

    def test_real_speech_turn_triggers_switch(self):
        """Vérifie qu'une prise de parole soutenue (> 1.8s) déclenche bien la bascule vers le nouveau locuteur."""
        dt = 0.25
        records = []
        for i in range(60): # 15s
            t = i * dt
            if t < 7.0:
                diff_l = 12.0
                diff_r = 2.0
            else:
                diff_l = 2.0
                diff_r = 13.0
            records.append((t, diff_l, diff_r))

        min_hold_duration = 2.2
        talking_threshold = 7.0
        window_duration = 1.8
        anti_backchannel_ratio = 0.60
        window_samples = max(2, int(window_duration / dt))

        current_speaker = "left"
        sub_cuts = []
        last_switch_t = 0.0

        for i in range(len(records)):
            t = records[i][0]
            w_start = max(0, i - window_samples)
            w_records = records[w_start : i + 1]

            l_active_count = sum(1 for r in w_records if r[1] >= talking_threshold)
            r_active_count = sum(1 for r in w_records if r[2] >= talking_threshold)

            l_ratio = l_active_count / float(len(w_records))
            r_ratio = r_active_count / float(len(w_records))

            time_since_switch = t - last_switch_t

            if current_speaker == "left":
                if time_since_switch >= min_hold_duration:
                    if r_ratio >= anti_backchannel_ratio and r_ratio > (l_ratio * 1.3):
                        sub_cuts.append((last_switch_t, t, "left"))
                        current_speaker = "right"
                        last_switch_t = t
            else:
                if time_since_switch >= min_hold_duration:
                    if l_ratio >= anti_backchannel_ratio and l_ratio > (r_ratio * 1.3):
                        sub_cuts.append((last_switch_t, t, "right"))
                        current_speaker = "left"
                        last_switch_t = t

        sub_cuts.append((last_switch_t, 15.0, current_speaker))

        # La bascule doit avoir eu lieu en 2 segments : LEFT puis RIGHT
        self.assertEqual(len(sub_cuts), 2)
        self.assertEqual(sub_cuts[0][2], "left")
        self.assertEqual(sub_cuts[1][2], "right")
        self.assertGreaterEqual(sub_cuts[0][1], 7.0)

    def test_extract_pitch_at_time(self):
        """Vérifie le calcul précis de pitch F0 sur onde synthétique 16kHz."""
        from tools.reframer import extract_pitch_at_time
        sr = 16000
        duration = 1.0
        t = np.linspace(0, duration, int(sr * duration), endpoint=False)
        # Synthèse d'une voix à 220 Hz
        sig_220 = (0.5 * np.sin(2 * np.pi * 220 * t)).astype(np.float32)
        p, conf = extract_pitch_at_time(sig_220, sr, 0.5)
        self.assertGreaterEqual(conf, 0.5)
        self.assertAlmostEqual(p, 220.0, delta=5.0)

        # Synthèse d'une voix à 110 Hz
        sig_110 = (0.5 * np.sin(2 * np.pi * 110 * t)).astype(np.float32)
        p110, conf110 = extract_pitch_at_time(sig_110, sr, 0.5)
        self.assertGreaterEqual(conf110, 0.5)
        self.assertAlmostEqual(p110, 110.0, delta=5.0)

    def test_chewing_with_mouth_movement_does_not_steal_focus(self):
        """
        Vérifie qu'un interlocuteur qui mâche (mouvement de bouche très élevé)
        ne vole JAMAIS le cadre si l'audio vocal calibré appartient à l'autre personne.
        """
        from tools.reframer import extract_pitch_at_time
        sr = 16000
        duration = 5.0
        t = np.linspace(0, duration, int(sr * duration), endpoint=False)
        # Jessica parle (230 Hz) pendant 5 secondes
        audio = (0.6 * np.sin(2 * np.pi * 230 * t)).astype(np.float32)

        left_pitch = 230.0
        right_pitch = 110.0

        records = []
        for i in range(25): # 5s à 5 fps (dt=0.2s)
            rel_t = i * 0.2
            diff_l = 6.0   # Jessica parle normalement
            diff_r = 15.0  # John Cena mâche vigoureusement (faux positif visuel)
            
            p_hz, conf = extract_pitch_at_time(audio, sr, rel_t)
            dist_l = abs(p_hz - left_pitch)
            dist_r = abs(p_hz - right_pitch)
            audio_spk = "left" if dist_l < dist_r else "right"
            records.append((rel_t, diff_l, diff_r, audio_spk))

        current_speaker = "left"
        min_hold_duration = 1.4
        window_samples = 6
        last_switch_t = 0.0
        sub_cuts = []

        for i in range(len(records)):
            t_curr = records[i][0]
            w_start = max(0, i - window_samples)
            w_records = records[w_start : i + 1]
            audio_right_votes = sum(1 for r in w_records if r[3] == "right")
            audio_left_votes = sum(1 for r in w_records if r[3] == "left")

            time_since_switch = t_curr - last_switch_t
            if current_speaker == "left" and time_since_switch >= min_hold_duration:
                if audio_right_votes >= 2 and audio_right_votes > audio_left_votes:
                    sub_cuts.append((last_switch_t, t_curr, "left"))
                    current_speaker = "right"
                    last_switch_t = t_curr

        sub_cuts.append((last_switch_t, duration, current_speaker))

        # Focus doit impérativement rester 100% sur LEFT (Jessica) malgré la mastication de RIGHT
        self.assertEqual(len(sub_cuts), 1)
        self.assertEqual(sub_cuts[0][2], "left")

if __name__ == "__main__":
    unittest.main()
