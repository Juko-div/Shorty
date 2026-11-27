"""Tests unitaires couvrant les correctifs d'audit P0/P1/P2 de Shorty AI."""

import argparse
import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import config
from tools.boundary import micro_snap_approved_boundaries
from tools.campaign import apply_campaign_and_layout_defaults
from tools.curate_llm import _build_campaign_context, _format_transcript_for_prompt
from tools.curation import (
    autofix_curated_plan,
    build_curation_view_markdown,
    prepare_curation,
    prepare_captions_handoff,
)
from tools.curation_guard import validate_curated_plan_strict
from tools.layout_specs import validate_and_sanitize_layout_options
from tools.qa import audit_caption_compliance, audit_exports_folder


def _make_sample_transcript(duration: float = 120.0) -> dict:
    words = []
    t = 10.0
    sample_sentence = [
        "Most", "people", "fail", "because", "they", "wait", "for", "permission",
        "instead", "of", "testing", "their", "idea", "today", "in", "real", "life.",
        "Here", "is", "the", "exact", "rule", "that", "changed", "everything", "for", "us."
    ]
    for idx, w in enumerate(sample_sentence):
        start = round(t, 2)
        end = round(t + 0.55, 2)
        words.append({"word": w, "start": start, "end": end})
        # Ajouter une pause longue au milieu pour tester les marqueurs
        t = end + (1.6 if idx == 12 else 0.15)
    seg1_words = words[:13]
    seg2_words = words[13:]
    return {
        "language": "en",
        "duration": duration,
        "segments": [
            {
                "id": 0,
                "start": seg1_words[0]["start"],
                "end": seg1_words[-1]["end"],
                "text": " ".join(w["word"] for w in seg1_words),
                "words": seg1_words,
            },
            {
                "id": 1,
                "start": seg2_words[0]["start"],
                "end": seg2_words[-1]["end"],
                "text": " ".join(w["word"] for w in seg2_words),
                "words": seg2_words,
            },
        ],
    }


class TestAuditFixes(unittest.TestCase):
    def test_default_gemini_model_is_valid(self):
        self.assertEqual(config.DEFAULT_GEMINI_MODEL, "gemini-2.5-flash")
        self.assertNotIn("3.5", config.DEFAULT_GEMINI_MODEL)

    def test_card_vs_card_title_separation(self):
        # 1. Mode card (sans titre) -> doit désactiver le titre et avertir
        mode, duo, enable_title, t_dur, warnings = validate_and_sanitize_layout_options(
            mode="card", duo_mode="speaker", enable_title=True, title_duration=5.0
        )
        self.assertEqual(mode, "card")
        self.assertFalse(enable_title)
        self.assertIsNone(t_dur)
        self.assertTrue(any("crop_card_title" in w for w in warnings))

        # 2. Mode crop_card_title (avec titre permanent par défaut) -> doit autoriser le titre
        mode2, duo2, enable_title2, t_dur2, warnings2 = validate_and_sanitize_layout_options(
            mode="crop_card_title", duo_mode="speaker", enable_title=True, title_duration=None
        )
        self.assertEqual(mode2, "crop_card_title")
        self.assertTrue(enable_title2)
        self.assertIsNone(t_dur2)
        self.assertFalse(any("titre interdit" in w.lower() for w in warnings2))

    def test_apply_campaign_and_layout_defaults_card_variants_and_end_cta(self):
        # Variant card (sans titre)
        args_card = argparse.Namespace(
            mode="card", duo_mode=None, no_title=False, title_duration=None,
            watermark=None, end_cta=None, guest_name=None, exposure=None,
            sharpen=False, video_filter=None, title_font=None, square_bg="blur",
        )
        campaign = {
            "name": "Test Campaign",
            "end_cta": "assets/campaigns/test/cta.png",
            "watermark": {"file": "assets/wm.png", "position": "top_left"},
        }
        opts_card = apply_campaign_and_layout_defaults(args_card, campaign, is_vertical=False, is_json=True)
        self.assertFalse(opts_card["enable_title"])
        self.assertTrue(args_card.no_title)
        self.assertEqual(opts_card["end_cta"], "assets/campaigns/test/cta.png")

        # Variant card_title (avec titre permanent)
        args_title = argparse.Namespace(
            mode="card_title", duo_mode=None, no_title=False, title_duration=4.0,
            watermark=None, end_cta=None, guest_name=None, exposure=None,
            sharpen=False, video_filter=None, title_font=None, square_bg="blur",
        )
        opts_title = apply_campaign_and_layout_defaults(args_title, campaign, is_vertical=False, is_json=True)
        self.assertEqual(opts_title["mode"], "crop_card_title")
        self.assertTrue(opts_title["enable_title"])
        self.assertFalse(args_title.no_title)
        self.assertIsNone(opts_title["title_duration"])

    def test_prepare_curation_generates_curation_view_markdown(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "demo.mp4"
            video.write_bytes(b"FAKE_VIDEO_DATA")
            dest = tmp_path / "curation"
            transcript = _make_sample_transcript()
            campaign = {
                "name": "Whop Demo",
                "sponsor": "BrandX",
                "rules": ["Mentionner @brandx en ligne 1", "Pas d'insultes"],
                "mentions": ["@brandx"],
                "hashtags": ["#brandx"],
            }
            req_path = prepare_curation(
                video=video,
                transcript=transcript,
                directory=dest,
                count=3,
                minimum=15.0,
                maximum=60.0,
                genre="podcast",
                campaign=campaign,
            )
            req_data = json.loads(req_path.read_text(encoding="utf-8"))
            self.assertEqual(req_data["curation_view_path"], "curation_view.md")
            view_file = dest / "curation_view.md"
            self.assertTrue(view_file.exists())
            content = view_file.read_text(encoding="utf-8")
            self.assertIn("Whop Demo", content)
            self.assertIn("Mentionner @brandx", content)
            self.assertIn("[pause", content)
            self.assertIn("Protocole recommandé", content)

    def test_autofix_curated_plan_repairs_plumbing_and_truncated_words(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "demo.mp4"
            video.write_bytes(b"FAKE_VIDEO_DATA_12345")
            dest = tmp_path / "curation"
            transcript = _make_sample_transcript()
            prepare_curation(video, transcript, dest, count=2, minimum=15.0, maximum=60.0)

            words = [w for s in transcript["segments"] for w in s["words"]]
            # Plan volontairement incomplet + début coupant le 1er mot en plein milieu (10.30s au lieu de 10.0s)
            broken_plan = {
                "clips": [
                    {
                        "start": words[0]["start"] + 0.30,
                        "end": words[-1]["end"] - 0.25,
                        "hook_title": "Stop Waiting For Permission",
                        "title_reason": "Résume l'idée centrale prononcée dès le début.",
                        "local_idea": "Les gens échouent parce qu'ils attendent une autorisation.",
                        "payoff": "Il partage la règle qui a tout changé.",
                        "ending_reason": "Fin nette sur la phrase conclusive.",
                        "requires_external_context": False,
                        "cuts_required_response": False,
                    }
                ]
            }
            plan_path = dest / "plan.json"
            plan_path.write_text(json.dumps(broken_plan, indent=2), encoding="utf-8")

            report = autofix_curated_plan(plan_path, video_path=video, reviewer_name="test-agent", write_back=True)
            self.assertTrue(report["valid_after_fix"], f"Diagnostics restants: {report['remaining_diagnostics']}")
            self.assertGreaterEqual(len(report["changes"]), 4)

            repaired = json.loads(plan_path.read_text(encoding="utf-8"))
            self.assertEqual(repaired["schema_version"], "shorty.curation/v1")
            self.assertEqual(repaired["status"], "approved")
            self.assertEqual(repaired["reviewer"]["name"], "test-agent")
            self.assertLessEqual(repaired["clips"][0]["start"], words[0]["start"])
            self.assertGreaterEqual(repaired["clips"][0]["end"], words[-1]["end"])

    def test_curation_guard_enforces_explicit_campaign_duration_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "demo.mp4"
            video.write_bytes(b"FAKE_VIDEO_DATA")
            dest = tmp_path / "curation"
            transcript = _make_sample_transcript()
            prepare_curation(video, transcript, dest, count=1, minimum=10.0, maximum=60.0)
            words = [w for s in transcript["segments"] for w in s["words"]]
            plan = {
                "schema_version": "shorty.curation/v1",
                "status": "approved",
                "source_path": str(video.resolve()),
                "transcript_path": "transcript.json",
                "transcript_sha256": hashlib.sha256((dest / "transcript.json").read_bytes()).hexdigest(),
                "reviewer": {"role": "shortform-curator", "name": "agent"},
                "clips": [{
                    "start": words[0]["start"],
                    "end": words[-1]["end"],
                    "hook_title": "Stop Waiting For Permission",
                    "selection_method": "semantic_subagent",
                    "title_reason": "Fidèle au début.",
                    "local_idea": "Tester son idée tout de suite.",
                    "payoff": "La règle qui a tout changé.",
                    "closure_kind": "partial_local",
                    "ending_reason": "Phrase terminée.",
                    "requires_external_context": False,
                    "cuts_required_response": False,
                }],
            }
            plan_path = dest / "plan.json"
            plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

            # Valide avec min=10s
            ok_report = validate_curated_plan_strict(plan_path, video, min_duration=10.0, max_duration=60.0)
            self.assertTrue(ok_report["valid"])

            # Rejeté si la campagne exige min=35s
            strict_report = validate_curated_plan_strict(plan_path, video, min_duration=35.0, max_duration=60.0)
            self.assertFalse(strict_report["valid"])
            self.assertTrue(any(d["code"] == "DURATION_TOO_SHORT" for d in strict_report["diagnostics"]))

    def test_micro_snap_approved_boundaries_preserves_words_and_bounds(self):
        with tempfile.TemporaryDirectory() as tmp:
            t_file = Path(tmp) / "t.json"
            transcript = _make_sample_transcript()
            t_file.write_text(json.dumps(transcript), encoding="utf-8")
            words = [w for s in transcript["segments"] for w in s["words"]]
            orig_start = words[0]["start"]
            orig_end = words[-1]["end"]

            from tools.boundary import load_all_words
            all_words = load_all_words(str(t_file))
            new_start, new_end = micro_snap_approved_boundaries(
                all_words=all_words,
                start_time=orig_start,
                end_time=orig_end,
                max_shift=0.25,
                min_duration=15.0,
                max_duration=40.0,
            )
            self.assertLessEqual(new_start, orig_start)
            self.assertGreaterEqual(new_end, orig_end)
            self.assertLessEqual(abs(new_start - orig_start), 0.251)
            self.assertLessEqual(abs(new_end - orig_end), 0.251)
            self.assertGreaterEqual(new_end - new_start, 15.0)
            self.assertLessEqual(new_end - new_start, 40.0)

    def test_curate_llm_campaign_context_and_balanced_formatting(self):
        ctx = _build_campaign_context({
            "name": "LADBible Snack Wars",
            "sponsor": "LADBible",
            "genre": "entertainment",
            "rules": ["Garder les réactions drôles"],
            "mentions": ["@ladbible"],
        })
        self.assertIn("LADBible Snack Wars", ctx)
        self.assertIn("Garder les réactions drôles", ctx)
        self.assertIn("@ladbible", ctx)

        # Vérifie que la troncature équilibrée conserve le début ET la fin d'un très long transcript
        long_segments = [
            {"start": i * 10.0, "end": i * 10.0 + 8.0, "text": f"Segment number {i} with unique content marker_{i}"}
            for i in range(400)
        ]
        formatted = _format_transcript_for_prompt({"segments": long_segments}, max_chars=2500)
        self.assertIn("marker_0", formatted)
        self.assertIn("marker_399", formatted)

    def test_qa_caption_compliance_and_folder_audit(self):
        campaign = {
            "name": "Reach Core",
            "mentions": ["@reachcore"],
            "hashtags": ["#reach", "#ai"],
            "first_line_mention_mandatory": True,
        }
        bad_cap = "Super extrait viral !\n\nSuivez @reachcore #reach"
        res_bad = audit_caption_compliance(bad_cap, campaign)
        self.assertTrue(any("first_line_mention_mandatory" in e for e in res_bad["errors"]))
        self.assertTrue(any("#ai" in w for w in res_bad["warnings"]))

        good_cap = "@reachcore — Super extrait viral !\n\n#reach #ai"
        res_good = audit_caption_compliance(good_cap, campaign)
        self.assertEqual(res_good["errors"], [])
        self.assertEqual(res_good["warnings"], [])

        # Audit d'un dossier complet sans FFmpeg
        with tempfile.TemporaryDirectory() as tmp:
            out_dir = Path(tmp) / "exports"
            out_dir.mkdir()
            (out_dir / "clip_01.mp4").write_bytes(b"\x00" * 4096)
            (out_dir / "POSTS.md").write_text("# Posts\n", encoding="utf-8")
            manifests = out_dir / ".manifests"
            manifests.mkdir()
            (manifests / "captions_ready_to_post.json").write_text(
                json.dumps([{"slug": "clip_01", "file": str(out_dir / "clip_01.mp4"), "caption": good_cap}]),
                encoding="utf-8",
            )
            with mock.patch("tools.qa.load_campaign_profile", return_value=campaign):
                folder_report = audit_exports_folder(out_dir, campaign_name="reach_core", check_ffmpeg=False)
            self.assertTrue(folder_report["passed"])
            self.assertEqual(folder_report["total_clips"], 1)
            self.assertEqual(folder_report["failed_clips"], 0)

    def test_cli_parser_curate_render_and_new_commands(self):
        # Si PIL/cv2 n'est pas installé dans l'environnement CI minimal, on mocke les imports lourds de cli
        dummy_cutter = mock.MagicMock()
        dummy_sub_det = mock.MagicMock()
        dummy_downloader = mock.MagicMock()
        dummy_subtitles = mock.MagicMock()
        with mock.patch.dict(sys.modules, {
            "tools.cutter": dummy_cutter,
            "tools.subtitles_detector": dummy_sub_det,
            "tools.downloader": dummy_downloader,
            "tools.subtitles": dummy_subtitles,
        }):
            import importlib
            import tools.cli as cli_mod
            importlib.reload(cli_mod)
            parser = cli_mod.build_parser()

            curate_args = parser.parse_args(["curate", "demo.mp4", "--render", "--campaign", "reach_core"])
            self.assertIsNone(curate_args.mode)
            for attr in (
                "podcast", "no_subs", "force_subs", "no_title", "duo_mode",
                "watermark", "end_cta", "bleep", "bleep_sound", "money_sfx",
                "out_dir", "exposure", "sharpen", "video_filter", "square_bg",
                "title_duration", "guest_name", "micro_snap", "no_loudnorm",
            ):
                self.assertTrue(hasattr(curate_args, attr), f"Attribut manquant sur curate: {attr}")

            fix_args = parser.parse_args(["curate-fix", "plan.json", "--video", "demo.mp4", "--dry-run", "--json"])
            self.assertEqual(fix_args.command, "curate-fix")
            self.assertTrue(fix_args.dry_run)

            qa_args = parser.parse_args(["qa", "output/demo", "--campaign", "reach_core", "--contact-sheets", "--json"])
            self.assertEqual(qa_args.command, "qa")
            self.assertTrue(qa_args.contact_sheets)

            check_args = parser.parse_args(["curate-check", "plan.json", "--video", "demo.mp4", "--campaign", "reach_core", "--fix"])
            self.assertTrue(check_args.fix)
            self.assertEqual(check_args.campaign, "reach_core")

            batch_args = parser.parse_args(["batch", "demo.mp4", "--clips", "plan.json", "--mode", "crop_card_title", "--micro-snap", "--no-loudnorm"])
            self.assertEqual(batch_args.mode, "crop_card_title")
            self.assertTrue(batch_args.micro_snap)
            self.assertTrue(batch_args.no_loudnorm)

            prep_cap_args = parser.parse_args(["prepare-captions", "plan.json", "--video", "demo.mp4", "--style", "kinetic", "--json"])
            self.assertEqual(prep_cap_args.command, "prepare-captions")
            self.assertEqual(prep_cap_args.style, "kinetic")
            self.assertTrue(prep_cap_args.json)

            curate_resume_args = parser.parse_args(["curate", "demo.mp4", "--plan", "plan.json", "--fix", "--render"])
            self.assertEqual(curate_resume_args.plan, "plan.json")
            self.assertTrue(curate_resume_args.fix)
            self.assertTrue(curate_resume_args.render)

    def test_curator_delegation_prompt_and_enriched_curation_view(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "long_podcast.mp4"
            video.write_bytes(b"FAKE_LONG_VIDEO")
            dest = tmp_path / "curation"

            # Vidéo longue (>= 240s) avec question, chiffre, débit rapide et pause
            transcript = {
                "language": "en",
                "duration": 320.0,
                "segments": [
                    {
                        "id": 0,
                        "start": 10.0,
                        "end": 12.0,
                        "text": "Why did we lose $50,000 in 24 hours?",
                        "words": [
                            {"word": "Why", "start": 10.0, "end": 10.2},
                            {"word": "did", "start": 10.2, "end": 10.4},
                            {"word": "we", "start": 10.4, "end": 10.6},
                            {"word": "lose", "start": 10.6, "end": 10.8},
                            {"word": "$50,000", "start": 10.8, "end": 11.2},
                            {"word": "in", "start": 11.2, "end": 11.4},
                            {"word": "24", "start": 11.4, "end": 11.7},
                            {"word": "hours?", "start": 11.7, "end": 12.0},
                        ],
                    },
                    {
                        "id": 1,
                        "start": 200.0,
                        "end": 205.0,
                        "text": "Because nobody checked the contract.",
                        "words": [
                            {"word": "Because", "start": 200.0, "end": 201.0},
                            {"word": "nobody", "start": 201.0, "end": 202.0},
                            {"word": "checked", "start": 202.0, "end": 203.0},
                            {"word": "the", "start": 203.0, "end": 204.0},
                            {"word": "contract.", "start": 204.0, "end": 205.0},
                        ],
                    },
                ],
            }

            req_path = prepare_curation(
                video=video,
                transcript=transcript,
                directory=dest,
                count=3,
                minimum=15.0,
                maximum=60.0,
                genre="podcast",
            )
            req_data = json.loads(req_path.read_text(encoding="utf-8"))
            self.assertTrue(req_data["delegation_required"])
            self.assertEqual(req_data["delegate_to"], "shortform-curator")
            self.assertEqual(req_data["curator_prompt_path"], "curator_prompt.md")

            prompt_file = dest / "curator_prompt.md"
            self.assertTrue(prompt_file.exists())
            prompt_text = prompt_file.read_text(encoding="utf-8")
            self.assertIn("shortform-curator", prompt_text)
            self.assertIn("shorty.curation/v1", prompt_text)

            view_text = (dest / "curation_view.md").read_text(encoding="utf-8")
            self.assertIn("### Chapitre 1", view_text)
            self.assertIn("### Chapitre 2", view_text)
            self.assertIn("❓", view_text)
            self.assertIn("🔢", view_text)
            self.assertIn("⚡", view_text)

    def test_prepare_captions_handoff_generates_clip_relative_words_and_prompt(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "demo.mp4"
            video.write_bytes(b"FAKE_VIDEO")
            dest = tmp_path / "curation"
            transcript = _make_sample_transcript()
            prepare_curation(video, transcript, dest, count=1, minimum=10.0, maximum=60.0)
            words = [w for s in transcript["segments"] for w in s["words"]]
            plan = {
                "schema_version": "shorty.curation/v1",
                "status": "approved",
                "source_path": str(video.resolve()),
                "transcript_path": "transcript.json",
                "transcript_sha256": hashlib.sha256((dest / "transcript.json").read_bytes()).hexdigest(),
                "reviewer": {"role": "shortform-curator", "name": "shortform-curator-subagent"},
                "clips": [{
                    "start": words[0]["start"],
                    "end": words[-1]["end"],
                    "hook_title": "Stop Waiting For Permission",
                    "selection_method": "semantic_subagent",
                    "title_reason": "Fidèle au hook.",
                    "local_idea": "Tester son idée tout de suite.",
                    "payoff": "La règle exacte partagée.",
                    "closure_kind": "partial_local",
                    "ending_reason": "Fin nette.",
                    "requires_external_context": False,
                    "cuts_required_response": False,
                }],
            }
            plan_path = dest / "plan.json"
            plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

            handoff = prepare_captions_handoff(plan_path, video_path=video, style="editorial")
            self.assertEqual(handoff["delegate_to"], "shorty-editorial-director")
            self.assertEqual(handoff["clips_count"], 1)
            self.assertTrue(Path(handoff["director_prompt_path"]).exists())
            self.assertTrue(Path(handoff["manifest_path"]).exists())
            self.assertIn("editorial.json", handoff["style_charter_path"])

            clip_words_file = Path(handoff["handoff_dir"]) / "clip_01_words.json"
            self.assertTrue(clip_words_file.exists())
            clip_words_data = json.loads(clip_words_file.read_text(encoding="utf-8"))
            self.assertGreater(len(clip_words_data["words"]), 5)
            # Timings doivent être clip-relatifs (premier mot à ~0.0s, pas 10.0s)
            self.assertAlmostEqual(clip_words_data["words"][0]["start"], 0.0, places=2)

    def test_curation_guard_quality_scorecard_and_editorial_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "demo.mp4"
            video.write_bytes(b"FAKE_VIDEO")
            dest = tmp_path / "curation"

            # Clip 1 : démarre par un mot faible ("So") + trou de 5s (dead air) + faible densité
            # Clip 2 : même titre que Clip 1 (duplicate title)
            words_clip1 = [
                {"word": "So", "start": 10.0, "end": 10.4},
                {"word": "basically", "start": 10.5, "end": 11.0},
                {"word": "after", "start": 16.0, "end": 16.5},
                {"word": "silence", "start": 20.0, "end": 20.5},
                {"word": "done.", "start": 25.0, "end": 25.5},
            ]
            words_clip2 = [
                {"word": "Never", "start": 30.0, "end": 30.4},
                {"word": "trust", "start": 30.5, "end": 30.9},
                {"word": "bad", "start": 31.0, "end": 31.4},
                {"word": "data", "start": 31.5, "end": 31.9},
                {"word": "when", "start": 32.0, "end": 32.4},
                {"word": "building", "start": 32.5, "end": 33.0},
                {"word": "real", "start": 33.1, "end": 33.5},
                {"word": "products", "start": 33.6, "end": 34.1},
                {"word": "at", "start": 34.2, "end": 34.5},
                {"word": "scale.", "start": 34.6, "end": 35.2},
            ]
            transcript = {
                "language": "en",
                "duration": 60.0,
                "segments": [
                    {"id": 0, "start": 10.0, "end": 25.5, "text": "So basically after silence done.", "words": words_clip1},
                    {"id": 1, "start": 30.0, "end": 35.2, "text": "Never trust bad data when building real products at scale.", "words": words_clip2},
                ],
            }
            prepare_curation(video, transcript, dest, count=2, minimum=5.0, maximum=40.0)
            plan = {
                "schema_version": "shorty.curation/v1",
                "status": "approved",
                "source_path": str(video.resolve()),
                "transcript_path": "transcript.json",
                "transcript_sha256": hashlib.sha256((dest / "transcript.json").read_bytes()).hexdigest(),
                "reviewer": {"role": "shortform-curator", "name": "shortform-curator-subagent"},
                "clips": [
                    {
                        "start": 10.0,
                        "end": 25.5,
                        "hook_title": "The Exact Same Title",
                        "selection_method": "semantic_subagent",
                        "title_reason": "Test.",
                        "local_idea": "Test idea 1.",
                        "payoff": "Test payoff 1.",
                        "closure_kind": "partial_local",
                        "ending_reason": "Done.",
                        "requires_external_context": False,
                        "cuts_required_response": False,
                    },
                    {
                        "start": 30.0,
                        "end": 35.2,
                        "hook_title": "The Exact Same Title",
                        "selection_method": "semantic_subagent",
                        "title_reason": "Test.",
                        "local_idea": "Test idea 2.",
                        "payoff": "Test payoff 2.",
                        "closure_kind": "partial_local",
                        "ending_reason": "Done.",
                        "requires_external_context": False,
                        "cuts_required_response": False,
                    },
                ],
            }
            plan_path = dest / "plan.json"
            plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

            report = validate_curated_plan_strict(plan_path, video, min_duration=5.0, max_duration=40.0)
            self.assertTrue(report["valid"])
            self.assertIn("plan_quality_score", report)
            self.assertLess(report["plan_quality_score"], 100)
            warning_codes = {d["code"] for d in report["diagnostics"] if d.get("severity") == "warning"}
            self.assertIn("WEAK_COLD_OPEN_WARNING", warning_codes)
            self.assertIn("DEAD_AIR_WARNING", warning_codes)
            self.assertIn("LOW_SPEECH_DENSITY_WARNING", warning_codes)
            self.assertIn("DUPLICATE_TITLE_WARNING", warning_codes)

    def test_transcriber_defaults_to_zero_api_local_mode(self):
        import inspect
        from tools.transcriber import transcribe_audio, process_video_to_transcript
        self.assertIs(inspect.signature(transcribe_audio).parameters["gemini_refine"].default, False)
        self.assertIs(inspect.signature(process_video_to_transcript).parameters["gemini_refine"].default, False)

    def test_kallaway_prompt_injection_and_genre_playbooks(self):
        from tools.curation import build_curator_delegation_prompt

        prompt_podcast = build_curator_delegation_prompt(
            video=Path("demo_podcast.mp4"),
            folder=Path("campaigns/curation/demo_podcast"),
            count=4,
            minimum=20.0,
            maximum=60.0,
            genre="podcast",
        )
        self.assertIn("kallaway-shortform/SKILL.md", prompt_podcast)
        self.assertIn("1 CLIP = 1 SEULE IDÉE", prompt_podcast)
        self.assertIn("value_insight", prompt_podcast)
        self.assertIn("myth_shatter", prompt_podcast)
        self.assertIn("hook_mechanism", prompt_podcast)

        prompt_cinema = build_curator_delegation_prompt(
            video=Path("demo_cinema.mp4"),
            folder=Path("campaigns/curation/demo_cinema"),
            count=3,
            minimum=15.0,
            maximum=55.0,
            genre="entertainment",
        )
        self.assertIn("kallaway-shortform/SKILL.md", prompt_cinema)
        self.assertIn("tension_clash", prompt_cinema)
        self.assertIn("comedy_reaction", prompt_cinema)

    def test_kallaway_vague_title_and_multi_idea_warnings(self):
        with tempfile.TemporaryDirectory() as tmp:
            tmp_path = Path(tmp)
            video = tmp_path / "demo.mp4"
            video.write_bytes(b"FAKE_VIDEO")
            dest = tmp_path / "curation"

            # Clip contenant plusieurs connecteurs de changement de sujet + titre vague
            text_words = (
                "First let me explain pricing strategy for startups today. "
                "Speaking of which we should talk about hiring designers. "
                "On another note my morning routine changed completely last year."
            ).split()
            words = []
            t = 5.0
            for w in text_words:
                words.append({"word": w, "start": round(t, 2), "end": round(t + 0.45, 2)})
                t += 0.55

            transcript = {
                "language": "en",
                "duration": 60.0,
                "segments": [{
                    "id": 0,
                    "start": words[0]["start"],
                    "end": words[-1]["end"],
                    "text": " ".join(text_words),
                    "words": words,
                }],
            }
            prepare_curation(video, transcript, dest, count=1, minimum=5.0, maximum=40.0)
            plan = {
                "schema_version": "shorty.curation/v1",
                "status": "approved",
                "source_path": str(video.resolve()),
                "transcript_path": "transcript.json",
                "transcript_sha256": hashlib.sha256((dest / "transcript.json").read_bytes()).hexdigest(),
                "reviewer": {"role": "shortform-curator", "name": "shortform-curator-subagent"},
                "clips": [{
                    "start": words[0]["start"],
                    "end": words[-1]["end"],
                    "hook_title": "Best Podcast Moment",
                    "selection_method": "semantic_subagent",
                    "title_reason": "Test vague title.",
                    "local_idea": "Pricing and hiring and routine.",
                    "payoff": "Done.",
                    "closure_kind": "partial_local",
                    "ending_reason": "Done.",
                    "requires_external_context": False,
                    "cuts_required_response": False,
                }],
            }
            plan_path = dest / "plan.json"
            plan_path.write_text(json.dumps(plan, indent=2), encoding="utf-8")

            report = validate_curated_plan_strict(plan_path, video, min_duration=5.0, max_duration=40.0)
            self.assertTrue(report["valid"])
            warning_codes = {d["code"] for d in report["diagnostics"] if d.get("severity") == "warning"}
            self.assertIn("VAGUE_TITLE_WARNING", warning_codes)
            self.assertIn("MULTI_IDEA_RISK_WARNING", warning_codes)

    def test_reframer_virtual_cameraman_smooth_pan_and_split_smart(self):
        # Importer tools.reframer même dans un environnement CI minimal sans numpy/scipy
        stubs = {}
        try:
            import numpy  # noqa: F401
        except ImportError:
            fake_np = mock.MagicMock()
            fake_np.ndarray = object
            fake_np.float32 = float
            fake_np.zeros = lambda n, dtype=None: [0.0] * n
            fake_np.sum = lambda arr: sum(arr) if hasattr(arr, "__iter__") else 0.0
            stubs["numpy"] = fake_np
            stubs["scipy"] = mock.MagicMock()
            stubs["scipy.signal"] = mock.MagicMock()
            stubs["scipy.fft"] = mock.MagicMock()

        with mock.patch.dict(sys.modules, stubs):
            import importlib
            import tools.diarization as diar_mod
            import tools.reframer as refr_mod
            if stubs:
                importlib.reload(diar_mod)
                importlib.reload(refr_mod)

            # 1. Speech-Lip Synchrony : locuteur en phase vs auditeur décorrélé
            rms = [0.01, 0.12, 0.18, 0.02, 0.15, 0.19, 0.01, 0.14]
            lip_speaker = [0.4, 5.2, 7.1, 0.6, 6.0, 7.5, 0.5, 5.8]
            lip_nodder = [4.0, 0.5, 0.4, 5.0, 0.5, 0.4, 4.8, 0.6]
            sync_spk = diar_mod.compute_lip_audio_synchrony(lip_speaker, rms)
            sync_nod = diar_mod.compute_lip_audio_synchrony(lip_nodder, rms)
            self.assertGreater(sync_spk, 0.85)
            self.assertLess(sync_nod, 0.0)

            # Quand les diffs labiaux instantanés sont égaux, la synchronie tranche pour le vrai locuteur
            p_l = diar_mod.SpeakerProfile("left")
            p_r = diar_mod.SpeakerProfile("right")
            picked = diar_mod.classify_active_speaker_multimodal(
                audio_features={"rms": 0.08, "f0": 0.0, "centroid": 0.0, "bands": [0.0, 0.0, 0.0, 0.0]},
                diff_left_lip=4.0,
                diff_right_lip=4.0,
                profile_left=p_l,
                profile_right=p_r,
                sync_left=sync_nod,
                sync_right=sync_spk,
            )
            self.assertEqual(picked, "right")

            # 2. Virtual Cameraman : deadband anti-tremblement sur sujet quasi fixe
            steady_samples = [(0.0, 960.0), (0.5, 980.0), (1.0, 945.0), (1.5, 975.0), (2.0, 960.0)]
            steady_segs = refr_mod.smooth_face_trajectory(steady_samples, crop_w=606, frame_w=1920)
            self.assertEqual(len(steady_segs), 1)
            self.assertEqual(steady_segs[0][2], steady_segs[0][3])

            # 3. Virtual Cameraman : pan fluide à vitesse plafonnée sur sujet qui traverse l'écran
            moving_samples = [(0.0, 320.0), (1.0, 800.0), (2.0, 1450.0), (3.0, 1650.0)]
            moving_segs = refr_mod.smooth_face_trajectory(
                moving_samples, crop_w=606, frame_w=1920, max_pan_speed_px_s=260.0
            )
            self.assertGreaterEqual(len(moving_segs), 2)
            # La caméra progresse vers la droite sans sauter au-delà de la vitesse max et reste dans [0, 1314]
            self.assertGreater(moving_segs[-1][3], moving_segs[0][2])
            for _, _, x0, x1 in moving_segs:
                self.assertGreaterEqual(x0, 0)
                self.assertLessEqual(x1, 1920 - 606)

            # 4. Expression FFmpeg : 3-tuples (coupe franche) et 4-tuples (pan linéaire)
            self.assertEqual(
                refr_mod.build_dynamic_crop_expression([(0.0, 5.0, 420), (5.0, 10.0, 840)]),
                "if(lt(t,5.0),420,840)",
            )
            ramp_expr = refr_mod.build_smooth_crop_expression([(0.0, 2.0, 200, 400)])
            self.assertIn("200+(200)*(t-0.000)/2.000", ramp_expr)

            # 5. Split-Screen règle des tiers verticale (left_y / right_y) + duo_mode='smart'
            f_split_y = refr_mod.get_split_screen_filter(1920, 1080, left_x=480, right_x=1440, left_y=500, right_y=360)
            self.assertIn("vstack=inputs=2", f_split_y)

            hybrid_segs = [
                {"st": 0.0, "et": 4.0, "type": "solo", "crop_x": 1100, "cx": 1400.0, "left_x": 480.0, "right_x": 1400.0, "left_y": 500.0, "right_y": 360.0},
                {"st": 4.0, "et": 6.5, "type": "duo", "crop_x": 180, "cx": 480.0, "left_x": 480.0, "right_x": 1400.0, "left_y": 500.0, "right_y": 360.0},
            ]
            f_smart, strat_smart = refr_mod.build_hybrid_reframing_filter(hybrid_segs, 1920, 1080, duo_mode="smart")
            self.assertEqual(strat_smart, "hybrid_solo_duo_split")
            self.assertIn("split=3", f_smart)
            # Vérifie que y1 et y2 sont bien différents (règle des tiers personnalisée par visage)
            self.assertIn(":227,", f_smart)  # int(500 - 756 * 0.36) = 227
            self.assertIn(":87,", f_smart)   # int(360 - 756 * 0.36) = 87

            # 6. filter_valid_human_faces avec min_conf personnalisé + champ facing
            raw_face = [[300, 100, 90, 100, 325, 130, 365, 130, 345, 155, 330, 178, 360, 178, 0.55]]
            strict_res = refr_mod.filter_valid_human_faces(raw_face, 640, 360, 1920, 1080, min_conf=0.65)
            relaxed_res = refr_mod.filter_valid_human_faces(raw_face, 640, 360, 1920, 1080, min_conf=0.45)
            self.assertEqual(len(strict_res), 0)
            self.assertEqual(len(relaxed_res), 1)
            self.assertIn("facing", relaxed_res[0])

    def test_clipping_duration_defaults_and_25s_target_warning(self):
        from config import (
            DEFAULT_CLIP_MIN_DURATION,
            DEFAULT_CLIP_TARGET_MAX_DURATION,
            DEFAULT_CLIP_MAX_DURATION,
        )
        from tools.cli import build_parser

        self.assertEqual(DEFAULT_CLIP_MIN_DURATION, 12.0)
        self.assertEqual(DEFAULT_CLIP_TARGET_MAX_DURATION, 25.0)
        self.assertEqual(DEFAULT_CLIP_MAX_DURATION, 30.0)

        parser = build_parser()
        for cmd in ("analyze", "curate", "auto"):
            args = parser.parse_args([cmd, "demo.mp4"])
            self.assertEqual(args.min_duration, 12.0)
            self.assertEqual(args.max_duration, 30.0)

        with tempfile.TemporaryDirectory() as td:
            dest = Path(td)
            video = dest / "sample.mp4"
            video.write_bytes(b"fake")
            transcript = dest / "transcript.json"
            transcript.write_text(
                json.dumps({
                    "duration": 60.0,
                    "language": "en",
                    "segments": [
                        {
                            "start": 0.0,
                            "end": 14.0,
                            "text": "Why most creators fail in the first two seconds.",
                            "words": [
                                {"word": "Why", "start": 0.0, "end": 0.4},
                                {"word": "seconds.", "start": 13.5, "end": 14.0},
                            ],
                        },
                        {
                            "start": 14.0,
                            "end": 27.5,
                            "text": "Cut the intro completely and open on the sharpest claim.",
                            "words": [
                                {"word": "Cut", "start": 14.0, "end": 14.4},
                                {"word": "claim.", "start": 27.0, "end": 27.5},
                            ],
                        },
                        {
                            "start": 27.5,
                            "end": 34.0,
                            "text": "And that extra tangent kills retention right away.",
                            "words": [
                                {"word": "And", "start": 27.5, "end": 27.8},
                                {"word": "away.", "start": 33.5, "end": 34.0},
                            ],
                        },
                    ],
                }),
                encoding="utf-8",
            )
            # Clip 27.5s : valide sous le plafond 30s mais signale OVER_TARGET_DURATION_WARNING (> 25.5s)
            plan_27 = {
                "schema_version": "shorty.curation/v1",
                "status": "approved",
                "transcript_file": str(transcript),
                "clips": [{
                    "start": 0.0,
                    "end": 27.5,
                    "hook_title": "Cut Your Intro Completely",
                    "selection_method": "semantic_subagent",
                    "title_reason": "Direct concrete promise from the opening hook.",
                    "local_idea": "Start directly on the sharpest claim instead of warming up.",
                    "payoff": "Opening on the sharp claim immediately protects retention.",
                    "closure_kind": "complete",
                    "ending_reason": "Ends cleanly on the core takeaway.",
                    "requires_external_context": False,
                    "cuts_required_response": False,
                }],
            }
            p27 = dest / "plan27.json"
            p27.write_text(json.dumps(plan_27), encoding="utf-8")
            rep27 = validate_curated_plan_strict(p27, video, min_duration=12.0, max_duration=30.0)
            self.assertTrue(rep27["valid"])
            warn_codes = {d["code"] for d in rep27["diagnostics"] if d.get("severity") == "warning"}
            self.assertIn("OVER_TARGET_DURATION_WARNING", warn_codes)

            # Clip 34.0s : rejeté par le plafond strict 30s (DURATION_TOO_LONG)
            plan_34 = json.loads(json.dumps(plan_27))
            plan_34["clips"][0]["end"] = 34.0
            p34 = dest / "plan34.json"
            p34.write_text(json.dumps(plan_34), encoding="utf-8")
            rep34 = validate_curated_plan_strict(p34, video, min_duration=12.0, max_duration=30.0)
            self.assertFalse(rep34["valid"])
            err_codes = {d["code"] for d in rep34["diagnostics"] if d.get("severity") == "error"}
            self.assertIn("DURATION_TOO_LONG", err_codes)

    def test_local_vision_models_math_and_neural_diarization_gating(self):
        from tools.vision_models import (
            compute_mouth_aspect_ratio,
            cosine_similarity,
            mar_to_lip_activity_score,
            get_local_models_status,
        )

        # 1. Mouth Aspect Ratio (MAR) : bouche fermée vs parole active + invariance d'échelle
        mar_closed = compute_mouth_aspect_ratio((50, 50), (50, 51), (25, 50.5), (75, 50.5))
        mar_open = compute_mouth_aspect_ratio((50, 42), (50, 58), (25, 50), (75, 50))
        mar_open_scaled = compute_mouth_aspect_ratio((200, 184), (200, 216), (150, 200), (250, 200))
        self.assertLess(mar_closed, 0.04)
        self.assertGreater(mar_open, 0.25)
        self.assertAlmostEqual(mar_open, mar_open_scaled, places=5)

        # Conversion MAR -> score labial
        self.assertEqual(mar_to_lip_activity_score(0.02, prev_mar=0.02), 0.0)
        self.assertGreater(mar_to_lip_activity_score(0.28, prev_mar=0.06), 12.0)

        # 2. Similarité cosinus pour embeddings vocaux
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0, 0.0], [1.0, 0.0, 0.0]), 1.0, places=5)
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0, 0.0], [0.0, 1.0, 0.0]), 0.0, places=5)
        self.assertAlmostEqual(cosine_similarity([1.0, 0.0], [-1.0, 0.0]), -1.0, places=5)

        # 3. Diagnostic local_models toujours disponible sans crash
        status = get_local_models_status()
        self.assertIn("runtimes", status)
        self.assertIn("models", status)
        for key in ("yunet_face", "mediapipe_facemesh", "silero_vad", "speaker_embedding", "yolov8n_subject"):
            self.assertIn(key, status["models"])
            self.assertIn("active", status["models"][key])

        # 4. Silero VAD gating + séparation par embedding neuronal sur voix de même F0
        stubs = {}
        try:
            import numpy  # noqa: F401
        except ImportError:
            fake_np = mock.MagicMock()
            fake_np.ndarray = object
            fake_np.float32 = float
            fake_np.zeros = lambda n, dtype=None: [0.0] * n
            fake_np.sum = lambda arr: sum(arr) if hasattr(arr, "__iter__") else 0.0
            stubs["numpy"] = fake_np
            stubs["scipy"] = mock.MagicMock()
            stubs["scipy.signal"] = mock.MagicMock()
            stubs["scipy.fft"] = mock.MagicMock()

        with mock.patch.dict(sys.modules, stubs):
            import importlib
            import tools.diarization as diar_mod
            if stubs:
                importlib.reload(diar_mod)

            # Deux locuteurs avec le MÊME pitch F0 (125 Hz) mais deux embeddings vocaux distincts
            prof_l = diar_mod.SpeakerProfile(
                "left", f0_median=125.0, spectral_centroid=1400.0, embedding=[1.0, 0.0, 0.0, 0.0]
            )
            prof_r = diar_mod.SpeakerProfile(
                "right", f0_median=125.0, spectral_centroid=1400.0, embedding=[0.0, 1.0, 0.0, 0.0]
            )
            feats_r = {
                "rms": 0.09,
                "f0": 125.0,
                "centroid": 1400.0,
                "bands": [0.0, 0.0, 0.0, 0.0],
                "embedding": [0.05, 0.99, 0.0, 0.0],
            }

            # Silero VAD bas (bruit/musique/rire) -> abstention obligatoire
            self.assertIsNone(
                diar_mod.classify_active_speaker_multimodal(
                    audio_features=feats_r,
                    diff_left_lip=5.0,
                    diff_right_lip=5.0,
                    profile_left=prof_l,
                    profile_right=prof_r,
                    speech_prob=0.12,
                )
            )
            # Silero VAD actif -> l'embedding neuronal sépare immédiatement les 2 voix identiques en F0
            self.assertEqual(
                diar_mod.classify_active_speaker_multimodal(
                    audio_features=feats_r,
                    diff_left_lip=4.0,
                    diff_right_lip=4.0,
                    profile_left=prof_l,
                    profile_right=prof_r,
                    speech_prob=0.92,
                ),
                "right",
            )


if __name__ == "__main__":
    unittest.main()


