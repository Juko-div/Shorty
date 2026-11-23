import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.cli import build_parser
from tools.curation import file_digest


class TestAgentCliJson(unittest.TestCase):
    """Tests unitaires pour l'interface Agent-First avec sorties JSON strictes et diagnostics IA."""

    def setUp(self):
        self.parser = build_parser()

    def test_formats_json(self):
        """Vérifie que 'formats --json' produit un dictionnaire JSON valide."""
        captured = io.StringIO()
        with patch("sys.stdout", captured):
            args = self.parser.parse_args(["formats", "--json"])
            args.func(args)

        output = captured.getvalue().strip()
        data = json.loads(output)
        self.assertIsInstance(data, dict)
        self.assertIn("card", data)
        self.assertIn("full", data)

    def test_templates_json(self):
        """Vérifie que 'templates --json' produit un dictionnaire JSON valide."""
        captured = io.StringIO()
        with patch("sys.stdout", captured):
            args = self.parser.parse_args(["templates", "--json"])
            args.func(args)

        output = captured.getvalue().strip()
        data = json.loads(output)
        self.assertIsInstance(data, dict)
        self.assertIn("karaoke", data)

    def test_campaign_list_json(self):
        """Vérifie que 'campaign list --json' produit une liste JSON."""
        captured = io.StringIO()
        with patch("sys.stdout", captured):
            args = self.parser.parse_args(["campaign", "list", "--json"])
            args.func(args)

        output = captured.getvalue().strip()
        data = json.loads(output)
        self.assertIsInstance(data, list)

    def test_list_json(self):
        """Vérifie que 'list --json' produit un dictionnaire avec inputs et outputs."""
        captured = io.StringIO()
        with patch("sys.stdout", captured):
            args = self.parser.parse_args(["list", "--json"])
            args.func(args)

        output = captured.getvalue().strip()
        data = json.loads(output)
        self.assertIsInstance(data, dict)
        self.assertIn("inputs", data)
        self.assertIn("outputs", data)

    def test_clean_json(self):
        """Vérifie que 'clean --json' produit un dictionnaire avec deleted_files_count."""
        captured = io.StringIO()
        with patch("sys.stdout", captured):
            args = self.parser.parse_args(["clean", "--json"])
            args.func(args)

        output = captured.getvalue().strip()
        data = json.loads(output)
        self.assertIsInstance(data, dict)
        self.assertEqual(data.get("status"), "success")
        self.assertIn("deleted_files_count", data)

    def test_curate_check_json_valid_plan(self):
        """Vérifie qu'un plan valide renvoie un rapport JSON avec valid=True et 0 erreur."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            video_file = tmp / "video.mp4"
            video_file.write_text("fake video content", encoding="utf-8")

            transcript_file = tmp / "transcript.json"
            transcript_content = {
                "duration": 30.0,
                "segments": [
                    {
                        "start": 10.0,
                        "end": 25.0,
                        "words": [
                            {"word": "Bonjour", "start": 10.0, "end": 10.5},
                            {"word": "monde", "start": 24.0, "end": 25.0}
                        ]
                    }
                ]
            }
            transcript_file.write_text(json.dumps(transcript_content), encoding="utf-8")
            t_sha = file_digest(transcript_file)

            plan_dict = {
                "schema_version": "shorty.curation/v1",
                "video_path": str(video_file),
                "transcript_path": "transcript.json",
                "transcript_sha256": t_sha,
                "status": "approved",
                "curator": "shortform-curator",
                "clips": [
                    {
                        "start": 10.0,
                        "end": 25.0,
                        "hook_title": "LE GRAND SECRET DÉVOILÉ",
                        "title_reason": "Curiosité forte",
                        "local_idea": "Une révélation inattendue sur le projet",
                        "payoff": "La solution finale est expliquée",
                        "ending_reason": "Chute complète sans question en suspens"
                    }
                ]
            }
            plan_file = tmp / "plan.json"
            plan_file.write_text(json.dumps(plan_dict), encoding="utf-8")

            captured = io.StringIO()
            with patch("sys.stdout", captured):
                args = self.parser.parse_args(["curate-check", str(plan_file), "--video", str(video_file), "--json"])
                args.func(args)

            output = captured.getvalue().strip()
            report = json.loads(output)
            self.assertTrue(report["valid"])
            self.assertEqual(report["error_count"], 0)
            self.assertEqual(len(report["clips_summary"]), 1)

    def test_curate_check_json_invalid_plan_with_actionable_diagnostics(self):
        """Vérifie qu'un plan invalide (mot tronqué) sort en erreur avec diagnostic et suggested_fix actionnable."""
        with tempfile.TemporaryDirectory() as tmp_dir:
            tmp = Path(tmp_dir)
            video_file = tmp / "video.mp4"
            video_file.write_text("fake video content", encoding="utf-8")

            transcript_file = tmp / "transcript.json"
            transcript_content = {
                "duration": 30.0,
                "segments": [
                    {
                        "start": 10.0,
                        "end": 25.0,
                        "words": [
                            {"word": "Bonjour", "start": 10.0, "end": 10.5},
                            {"word": "monde", "start": 24.0, "end": 25.0}
                        ]
                    }
                ]
            }
            transcript_file.write_text(json.dumps(transcript_content), encoding="utf-8")
            t_sha = file_digest(transcript_file)

            plan_dict = {
                "schema_version": "shorty.curation/v1",
                "video_path": str(video_file),
                "transcript_path": "transcript.json",
                "transcript_sha256": t_sha,
                "status": "approved",
                "curator": "shortform-curator",
                "clips": [
                    {
                        "start": 10.2,  # Coupe le mot 'Bonjour' (10.0 - 10.5) en plein milieu
                        "end": 25.0,
                        "hook_title": "Titre Trop Court",
                        "title_reason": "Raison",
                        "local_idea": "Idée",
                        "payoff": "Payoff",
                        "ending_reason": "Fin"
                    }
                ]
            }
            plan_file = tmp / "plan.json"
            plan_file.write_text(json.dumps(plan_dict), encoding="utf-8")

            captured = io.StringIO()
            with patch("sys.stdout", captured):
                args = self.parser.parse_args(["curate-check", str(plan_file), "--video", str(video_file), "--json"])
                with self.assertRaises(SystemExit) as cm:
                    args.func(args)
                self.assertEqual(cm.exception.code, 1)

            output = captured.getvalue().strip()
            report = json.loads(output)
            self.assertFalse(report["valid"])
            self.assertGreater(report["error_count"], 0)

            # Diagnostic actionnable pour l'IA
            diag_codes = [d["code"] for d in report["diagnostics"]]
            self.assertIn("START_WORD_TRUNCATED", diag_codes)

            # Vérification de la suggestion de correction pour le LLM
            start_diag = next(d for d in report["diagnostics"] if d["code"] == "START_WORD_TRUNCATED")
            self.assertIsNotNone(start_diag.get("suggested_fix"))
            self.assertEqual(start_diag["suggested_fix"]["start"], 10.0)

    def test_manual_render_editorial_sandbox_enforced(self):
        """Vérifie que 'render-editorial' bloque l'écriture directe dans output/."""
        from tools.cli import cmd_render_editorial
        args = self.parser.parse_args(["render-editorial", "fake.mp4", "--output", "output/forbidden.mp4"])
        with self.assertRaisesRegex(ValueError, "experiments/previews"):
            cmd_render_editorial(args)

    def test_lazy_tools_package_exports(self):
        """Vérifie que le package tools expose tous ses symboles en lazy-loading (PEP 562)."""
        import tools
        self.assertTrue(hasattr(tools, "get_ffmpeg_exe"))
        self.assertTrue(hasattr(tools, "validate_and_sanitize_layout_options"))
        with self.assertRaises(AttributeError):
            _ = tools.non_existent_symbol_xyz


if __name__ == "__main__":
    unittest.main()
