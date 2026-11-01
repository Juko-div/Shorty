"""
Tests unitaires pour le module de transcription haute performance (tools/transcriber.py).
Vérifie le décodage direct en mémoire (RAM) et la compatibilité du format Whisper.
"""

import unittest
import numpy as np
from pathlib import Path
from tools.transcriber import extract_audio_waveform, extract_audio

class TestTranscriber(unittest.TestCase):
    def setUp(self):
        # Utilise la vidéo modèle d'expérimentation présente dans le repo
        self.sample_video = Path("experiments/inputs/Video-5532.mp4")

    def test_extract_audio_waveform_in_memory(self):
        """Vérifie que l'audio est extrait directement en RAM sous forme de tableau NumPy float32 16kHz."""
        if not self.sample_video.exists():
            self.skipTest("Vidéo de test introuvable")

        waveform = extract_audio_waveform(self.sample_video)
        
        # Vérifications de type et de forme
        self.assertIsInstance(waveform, np.ndarray)
        self.assertEqual(waveform.dtype, np.float32)
        self.assertEqual(waveform.ndim, 1) # Mono
        
        # Vérification des bornes audio normalisées [-1.0, 1.0]
        self.assertTrue(np.all(waveform >= -1.0))
        self.assertTrue(np.all(waveform <= 1.0))
        
        # Vérification de la durée approximative (Video-5532 fait ~11.7s -> ~187k échantillons à 16kHz)
        duration_sec = len(waveform) / 16000.0
        self.assertAlmostEqual(duration_sec, 11.7, delta=0.5)

    def test_extract_audio_disk_fallback(self):
        """Vérifie que l'extraction classique sur disque reste fonctionnelle."""
        if not self.sample_video.exists():
            self.skipTest("Vidéo de test introuvable")

        out_wav = Path("temp/test_extract.wav")
        try:
            path = extract_audio(self.sample_video, output_wav_path=out_wav)
            self.assertTrue(Path(path).exists())
            self.assertGreater(Path(path).stat().st_size, 1000)
        finally:
            out_wav.unlink(missing_ok=True)

if __name__ == "__main__":
    unittest.main()
