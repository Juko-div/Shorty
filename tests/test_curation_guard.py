"""
Tests unitaires pour tools/curation_guard.py (Guardrails Anti-Divagation pour IA).
"""

import json
import tempfile
import unittest
from pathlib import Path

from tools.curation_guard import validate_curated_plan_strict, diagnose_clip
from tools.curation import file_digest


class TestCurationGuard(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.folder = Path(self.temp_dir.name)

        # Création d'un transcript factice
        self.words = [
            {"word": "The", "start": 0.0, "end": 0.3},
            {"word": "cost", "start": 0.4, "end": 0.9},
            {"word": "of", "start": 1.0, "end": 1.2},
            {"word": "choice", "start": 1.3, "end": 1.8},
            {"word": "is", "start": 1.9, "end": 2.1},
            {"word": "real.", "start": 2.2, "end": 2.7},
            {"word": "and", "start": 2.8, "end": 3.0},
        ]
        self.transcript_file = self.folder / "transcript.json"
        self.transcript_file.write_text(
            json.dumps({"duration": 10.0, "segments": [{"words": self.words}]}),
            encoding="utf-8"
        )

        self.valid_clip = {
            "start": 0.0,
            "end": 2.7,
            "hook_title": "The Cost of Choice",
            "selection_method": "semantic_subagent",
            "title_reason": "Direct statement",
            "local_idea": "Choice has costs",
            "payoff": "Statement concludes",
            "closure_kind": "partial_local",
            "ending_reason": "Clean stop",
            "requires_external_context": False,
            "cuts_required_response": False
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_valid_clip_passes_diagnostics(self):
        diags = diagnose_clip(self.valid_clip, 0, self.words, 10.0, min_duration=1.0, max_duration=10.0)
        self.assertEqual(len(diags), 0)

    def test_word_truncated_provides_suggested_fix(self):
        # Coupure au milieu du mot "choice" (1.3s -> 1.8s) avec end = 1.5s
        bad_clip = dict(self.valid_clip, end=1.5)
        diags = diagnose_clip(bad_clip, 0, self.words, 10.0)
        trunc_errors = [d for d in diags if d["code"] == "END_WORD_TRUNCATED"]
        self.assertEqual(len(trunc_errors), 1)
        self.assertEqual(trunc_errors[0]["truncated_word"], "choice")
        self.assertEqual(trunc_errors[0]["suggested_fix"]["end"], 1.8)

    def test_title_too_long_or_too_short(self):
        # 1 mot : trop court
        bad_title_short = dict(self.valid_clip, hook_title="Choice")
        diags = diagnose_clip(bad_title_short, 0, self.words, 10.0)
        self.assertTrue(any(d["code"] == "TITLE_WORD_COUNT_INVALID" for d in diags))

        # Plus de 42 caractères : trop long
        bad_title_long = dict(self.valid_clip, hook_title="This Is A Truly Incredibly Long Title That Will Overflow")
        diags = diagnose_clip(bad_title_long, 0, self.words, 10.0)
        self.assertTrue(any(d["code"] == "TITLE_TOO_LONG_CHARS" for d in diags))

    def test_dangling_ending_warning(self):
        # Fin sur "and" (mot de liaison pendant)
        dangling_clip = dict(self.valid_clip, end=3.0)
        diags = diagnose_clip(dangling_clip, 0, self.words, 10.0)
        self.assertTrue(any(d["code"] == "SUSPICIOUS_DANGLING_ENDING" for d in diags))

    def test_full_plan_validation_strict(self):
        plan_data = {
            "schema_version": "shorty.curation/v1",
            "status": "approved",
            "transcript_path": "transcript.json",
            "transcript_sha256": file_digest(self.transcript_file),
            "reviewer": {"role": "shortform-curator", "name": "ai-agent"},
            "clips": [self.valid_clip]
        }
        plan_file = self.folder / "plan.json"
        plan_file.write_text(json.dumps(plan_data), encoding="utf-8")

        result = validate_curated_plan_strict(plan_file)
        self.assertTrue(result["valid"])
        self.assertEqual(result["error_count"], 0)
        self.assertEqual(len(result["clips_summary"]), 1)

    def test_require_editorial_and_overlap_warnings(self):
        plan_data = {
            "schema_version": "shorty.curation/v1",
            "status": "approved",
            "transcript_path": "transcript.json",
            "transcript_sha256": file_digest(self.transcript_file),
            "reviewer": {"role": "shortform-curator", "name": "ai-agent"},
            "clips": [self.valid_clip, dict(self.valid_clip)],
        }
        plan_file = self.folder / "plan_editorial.json"
        plan_file.write_text(json.dumps(plan_data), encoding="utf-8")

        result = validate_curated_plan_strict(plan_file, require_editorial=True)
        self.assertFalse(result["valid"])
        codes = [d["code"] for d in result["diagnostics"]]
        self.assertIn("MISSING_EDITORIAL_PLAN", codes)
        self.assertIn("CLIP_OVERLAP_WARNING", codes)


if __name__ == "__main__":
    unittest.main()
