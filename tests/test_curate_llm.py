import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch, MagicMock

from tools.cli import build_parser
from tools.curate_llm import curate_transcript_with_llm


class TestCurateLLM(unittest.TestCase):
    """Tests unitaires pour la curation autonome LLM (Chantier 5)."""

    def setUp(self):
        self.parser = build_parser()

    def test_curate_llm_api_unavailable_graceful_handoff(self):
        """Vérifie que l'absence de clé API déclenche un handoff propre pour l'agent Antigravity sans crash."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            video = tmp / "video.mp4"
            video.write_text("fake video", encoding="utf-8")
            transcript = tmp / "transcript.json"
            transcript.write_text(json.dumps({"duration": 30.0, "segments": []}), encoding="utf-8")

            with patch("tools.curate_llm.get_gemini_api_key", return_value=None):
                result = curate_transcript_with_llm(
                    video_path=video,
                    transcript_path=transcript,
                    destination_folder=tmp / "curation"
                )

            self.assertEqual(result["status"], "api_unavailable")
            self.assertEqual(result["reason"], "missing_api_key")
            self.assertTrue(Path(result["request_path"]).exists())
            self.assertTrue(Path(result["transcript_path"]).exists())

    def test_curate_llm_success_with_guardrail_auto_correction(self):
        """Vérifie que la réponse du LLM est validée et auto-corrigée par les guardrails pour garantir un plan 100% conforme."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            video = tmp / "video.mp4"
            video.write_text("fake video", encoding="utf-8")

            transcript_content = {
                "duration": 40.0,
                "segments": [
                    {
                        "start": 10.0,
                        "end": 25.0,
                        "text": "Bonjour tout le monde ceci est un test de propos complet",
                        "words": [
                            {"word": "Bonjour", "start": 10.0, "end": 10.5},
                            {"word": "monde", "start": 24.0, "end": 25.0}
                        ]
                    }
                ]
            }
            transcript = tmp / "transcript.json"
            transcript.write_text(json.dumps(transcript_content), encoding="utf-8")

            # Réponse LLM brute avec une borne de début à 10.2s (coupant 'Bonjour' à 10.0s)
            mock_llm_response = {
                "clips": [
                    {
                        "start": 10.2,
                        "end": 25.0,
                        "hook_title": "LE GRAND SECRET DÉVOILÉ",
                        "title_reason": "Hook fort",
                        "local_idea": "Une idée forte et résolue",
                        "payoff": "Résolution claire",
                        "closure_kind": "partial_local",
                        "ending_reason": "Fin naturelle",
                        "requires_external_context": False,
                        "cuts_required_response": False
                    }
                ]
            }

            fake_http_resp = MagicMock()
            fake_http_resp.read.return_value = json.dumps({
                "candidates": [
                    {"content": {"parts": [{"text": json.dumps(mock_llm_response)}]}}
                ]
            }).encode("utf-8")
            fake_http_resp.__enter__.return_value = fake_http_resp

            with patch("tools.curate_llm.get_gemini_api_key", return_value="fake_key"), \
                 patch("urllib.request.urlopen", return_value=fake_http_resp):
                result = curate_transcript_with_llm(
                    video_path=video,
                    transcript_path=transcript,
                    destination_folder=tmp / "curation"
                )

            self.assertEqual(result["status"], "success")
            self.assertTrue(result["valid"])
            self.assertEqual(result["clips_count"], 1)

            # Vérification de l'auto-correction guardrail : la borne a été ajustée au mot Whisper exact (10.0s) !
            plan_file = Path(result["plan_path"])
            saved_plan = json.loads(plan_file.read_text(encoding="utf-8"))
            self.assertEqual(saved_plan["clips"][0]["start"], 10.0)
            self.assertEqual(saved_plan["schema_version"], "shorty.curation/v1")
            self.assertEqual(saved_plan["status"], "approved")

    def test_cli_curate_json_command(self):
        """Vérifie que la commande 'curate --json' prépare la délégation sous-agent zéro-API en JSON pur."""
        import os
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            video = tmp / "video.mp4"
            video.write_text("fake video", encoding="utf-8")
            transcript = tmp / "transcript.json"
            transcript.write_text(json.dumps({"duration": 30.0, "segments": []}), encoding="utf-8")

            captured = io.StringIO()
            old_cwd = os.getcwd()
            try:
                os.chdir(tmp)
                with patch("sys.stdout", captured), \
                     patch("tools.cli.resolve_video_path", return_value=str(video)):
                    args = self.parser.parse_args([
                        "curate", str(video),
                        "--transcript", str(transcript),
                        "--json"
                    ])
                    args.func(args)
            finally:
                os.chdir(old_cwd)

            output = captured.getvalue().strip()
            data = json.loads(output)
            self.assertEqual(data["status"], "delegation_required")
            self.assertTrue(data["delegation_required"])
            self.assertEqual(data["delegate_to"], "shortform-curator")
            self.assertTrue(Path(data["curator_prompt_path"]).exists())
            self.assertTrue(Path(data["curation_view_path"]).exists())
            self.assertTrue(Path(data["request_path"]).exists())


if __name__ == "__main__":
    unittest.main()
