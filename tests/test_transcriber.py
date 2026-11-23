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

    def test_get_gemini_api_key(self):
        """Vérifie que la clé Gemini est chargée depuis .env ou l'environnement."""
        from tools.transcriber import get_gemini_api_key
        key = get_gemini_api_key()
        self.assertIsNotNone(key)
        self.assertTrue(len(key) > 15)

    def test_refine_transcript_preserves_word_timestamps(self):
        """Vérifie que la supervision préserve 100% des horodatages mot-à-mot (start/end)."""
        from tools.transcriber import refine_transcript_with_gemini
        import unittest.mock as mock

        dummy_transcript = {
            "duration": 5.0,
            "segments": [{
                "id": 0,
                "start": 0.0,
                "end": 2.5,
                "text": "I am eating solty licorish",
                "words": [
                    {"word": "I", "start": 0.0, "end": 0.3, "probability": 0.99},
                    {"word": "am", "start": 0.35, "end": 0.6, "probability": 0.98},
                    {"word": "eating", "start": 0.65, "end": 1.1, "probability": 0.95},
                    {"word": "solty", "start": 1.15, "end": 1.7, "probability": 0.52},
                    {"word": "licorish", "start": 1.75, "end": 2.4, "probability": 0.48},
                ]
            }]
        }

        mock_response = mock.MagicMock()
        mock_response.read.return_value = (
            b'{"candidates": [{"content": {"parts": [{"text": "{\\"segments\\": [{\\"seg_idx\\": 0, \\"words\\": [\\"I\\", \\"am\\", \\"eating\\", \\"salty\\", \\"liquorice\\"]}]}"}]}}]}'
        )
        mock_response.__enter__.return_value = mock_response

        with mock.patch("urllib.request.urlopen", return_value=mock_response):
            refined = refine_transcript_with_gemini(dummy_transcript, api_key="dummy_test_key")
            words = refined["segments"][0]["words"]

            # Vérification de la rectification orthographique
            self.assertEqual(words[3]["word"], "salty")
            self.assertEqual(words[4]["word"], "liquorice")

            # Vérification stricte des timestamps inchangés
            self.assertEqual(words[3]["start"], 1.15)
            self.assertEqual(words[3]["end"], 1.7)
            self.assertEqual(words[4]["start"], 1.75)
            self.assertEqual(words[4]["end"], 2.4)
            self.assertEqual(refined["segments"][0]["text"], "I am eating salty liquorice")

    def test_parse_youtube_json3(self):
        """Vérifie que le parseur YouTube JSON3 convertit fidèlement en format Whisper sans calcul CPU."""
        import tempfile
        import json
        from tools.transcriber import parse_youtube_json3

        dummy_json3 = {
            "events": [
                {
                    "tStartMs": 500,
                    "dDurationMs": 2000,
                    "segs": [
                        {"utf8": "Hello", "tOffsetMs": 0},
                        {"utf8": " world", "tOffsetMs": 400}
                    ]
                }
            ]
        }
        with tempfile.NamedTemporaryFile("w", suffix=".json3", delete=False, encoding="utf-8") as f:
            json.dump(dummy_json3, f)
            tmp_path = f.name

        try:
            res = parse_youtube_json3(tmp_path, duration=2.5)
            self.assertEqual(res["source"], "youtube_captions")
            self.assertEqual(len(res["segments"]), 1)
            self.assertEqual(len(res["words"]), 2)
            self.assertEqual(res["words"][0]["word"], "Hello")
            self.assertEqual(res["words"][0]["start"], 0.5)
            self.assertEqual(res["words"][1]["word"], "world")
            self.assertEqual(res["words"][1]["start"], 0.9)
        finally:
            Path(tmp_path).unlink(missing_ok=True)


if __name__ == "__main__":
    unittest.main()
