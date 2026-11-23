"""Portable curation contracts and editorial policy regressions."""

import json
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools.curation import prepare_curation, load_curated_plan, file_digest
from tools.editorial_plan import apply_animation_policy
from tools.editorial_subtitles import EditorialSubtitleRenderer, FONT_SF_PRO_BOLD, sf_tracking


class TestCuration(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.folder = Path(self.temp.name)
        self.video = self.folder / "video.mp4"
        self.transcript = self.folder / "transcript.json"
        self.transcript.write_text(json.dumps({"duration": 4, "segments": [{"words": [
            {"word": "Choice", "start": 0.1, "end": 0.6},
            {"word": "costs.", "start": 1, "end": 1.5}]}]}), encoding="utf-8")
        self.plan = {"schema_version": "shorty.curation/v1", "status": "approved",
                     "source_path": str(self.video.resolve()), "transcript_path": "transcript.json",
                     "transcript_sha256": file_digest(self.transcript),
                     "reviewer": {"role": "shortform-curator", "name": "test delegated reviewer"},
                     "clips": [{"start": 0, "end": 2, "hook_title": "The cost of choice",
                                "selection_method": "semantic_subagent", "title_reason": "Names the contrast",
                                "local_idea": "Choice has cost", "payoff": "Example ends",
                                "ending_reason": "Before next subject", "closure_kind": "partial_local",
                                "requires_external_context": False, "cuts_required_response": False}]}
        self.path = self.folder / "plan.json"

    def load(self, **kwargs):
        self.path.write_text(json.dumps(self.plan), encoding="utf-8")
        return load_curated_plan(self.path, self.video, **kwargs)

    def test_partial_local_resolution_accepted(self):
        clips, transcript = self.load()
        self.assertEqual(clips[0]["end"], 2)
        self.assertEqual(transcript, self.transcript)

    def test_heuristics_and_legacy_rejected(self):
        self.plan["clips"][0]["selection_method"] = "heuristic_candidate"
        with self.assertRaisesRegex(ValueError, "heuristique"):
            self.load()
        self.plan = self.plan["clips"]
        with self.assertRaisesRegex(ValueError, "approuvé"):
            self.load()

    def test_truncated_response_rejected(self):
        self.plan["clips"][0]["cuts_required_response"] = True
        with self.assertRaisesRegex(ValueError, "interrompue"):
            self.load()

    def test_acoustic_cut_rejected(self):
        self.plan["clips"][0]["end"] = 1.2
        with self.assertRaisesRegex(ValueError, "Mot tronqué"):
            self.load()

    def test_hash_change_rejected(self):
        self.transcript.write_text("{}", encoding="utf-8")
        with self.assertRaisesRegex(ValueError, "modifié"):
            self.load()

    def test_caption_plan_required_before_encoding(self):
        with self.assertRaisesRegex(ValueError, "captions"):
            self.load(require_editorial=True)

    def test_handoff_contains_full_transcript_and_brief(self):
        content = json.loads(self.transcript.read_text(encoding="utf-8"))
        destination = self.folder / "handoff"
        request = prepare_curation(self.video, content, destination, 5, 1, 3,
                                   campaign={"watermark": "logo.png", "hashtags": ["#sponsor"]})
        data = json.loads(request.read_text(encoding="utf-8"))
        self.assertEqual(json.loads((destination / "transcript.json").read_text(encoding="utf-8")), content)
        self.assertEqual(data["campaign"]["hashtags"], ["#sponsor"])
        self.assertEqual(data["authority"], "semantic_subagent")

    def test_request_duration_is_enforced(self):
        prepare_curation(self.video, json.loads(self.transcript.read_text(encoding="utf-8")), self.folder, 5, 3, 4)
        self.plan["transcript_sha256"] = file_digest(self.transcript)
        with self.assertRaisesRegex(ValueError, "durée"):
            self.load()

    def test_analyze_does_not_select_or_render(self):
        from tools.cli import cmd_analyze
        args = SimpleNamespace(video=str(self.video), count=3, min_duration=1, max_duration=3)
        with patch("tools.cli.resolve_video_path", return_value=str(self.video)), \
             patch("tools.cli.check_and_clean_on_video_switch"), \
             patch("tools.cli.process_video_to_transcript", return_value={"words": []}), \
             patch("tools.cli._prepare_agent_curation") as handoff, \
             patch("tools.cli.detect_viral_segments") as detector, \
             patch("tools.cli.cut_and_reframe") as render:
            cmd_analyze(args)
        handoff.assert_called_once()
        detector.assert_not_called()
        render.assert_not_called()

    def test_auto_does_not_select_or_render(self):
        from tools.cli import cmd_auto, build_parser
        args = build_parser().parse_args(["auto", str(self.video), "--no-subs"])
        with patch("tools.cli.resolve_video_path", return_value=str(self.video)), \
             patch("tools.cli.check_and_clean_on_video_switch"), \
             patch("tools.cli.get_video_metadata", return_value={"width": 1920, "height": 1080, "duration": 4}), \
             patch("tools.cli.process_video_to_transcript", return_value={"segments": []}), \
             patch("tools.cli._prepare_agent_curation") as handoff, \
             patch("tools.cli.detect_viral_segments") as detector, \
             patch("tools.cli.cut_and_reframe") as render:
            cmd_auto(args)
        handoff.assert_called_once()
        detector.assert_not_called()
        render.assert_not_called()

    def test_batch_passes_caption_plan_without_snap_or_replanning(self):
        from tools.cli import build_parser, cmd_batch
        captions = {"timebase": "clip_relative", "source_start": 0, "scenes": [
            {"type": "narrative_flow", "start": 0, "end": 2, "words": [
                {"text": "Choice", "start": 0.1, "end": 0.6},
                {"text": "costs.", "start": 1, "end": 1.5}]}]}
        (self.folder / "captions.json").write_text(json.dumps(captions), encoding="utf-8")
        self.plan["clips"][0]["editorial_plan"] = "captions.json"
        self.load(require_editorial=True)
        args = build_parser().parse_args(["batch", str(self.video), "--clips", str(self.path),
                                         "--out-dir", str(self.folder / "exports"),
                                         "--sub-template", "editorial_hybrid", "--force-subs", "--workers", "1"])
        with patch("tools.cli.resolve_video_path", return_value=str(self.video)), \
             patch("tools.cli.check_and_clean_on_video_switch"), \
             patch("tools.cli.cut_and_reframe") as cutter:
            cmd_batch(args)
        self.assertFalse(cutter.call_args.kwargs["snap_boundaries"])
        self.assertEqual(cutter.call_args.kwargs["editorial_plan"], captions)
        self.assertEqual(cutter.call_args.kwargs["start_time"], 0)
        self.assertEqual(cutter.call_args.kwargs["end_time"], 2)
        self.assertEqual(cutter.call_args.kwargs["hook_title"], "The cost of choice")

    def test_batch_skip_existing_with_manifest(self):
        from tools.cli import build_parser, cmd_batch
        from tools.manifest import get_manifest_path
        self.video.write_bytes(b"TEST_VIDEO_BYTES_123")
        self.load()
        export_dir = self.folder / "exports"
        args_first = build_parser().parse_args(["batch", str(self.video), "--clips", str(self.path),
                                               "--out-dir", str(export_dir),
                                               "--no-subs", "--workers", "1"])
        args_skip = build_parser().parse_args(["batch", str(self.video), "--clips", str(self.path),
                                              "--out-dir", str(export_dir),
                                              "--no-subs", "--workers", "1", "--skip-existing"])

        def fake_cutter(**kwargs):
            out_p = Path(kwargs["output_path"])
            out_p.parent.mkdir(parents=True, exist_ok=True)
            out_p.write_bytes(b"RENDERED_VIDEO_CONTENT")
            return str(out_p)

        with patch("tools.cli.resolve_video_path", return_value=str(self.video)), \
             patch("tools.cli.check_and_clean_on_video_switch"), \
             patch("tools.cli.cut_and_reframe", side_effect=fake_cutter) as cutter:
            # 1. Premier passage : cutter est appelé et le manifeste est écrit
            cmd_batch(args_first)
            self.assertEqual(cutter.call_count, 1)

            expected_export = export_dir / f"{self.video.stem}_000.mp4"
            if not expected_export.exists():
                exports = list(export_dir.glob("*.mp4"))
                self.assertTrue(len(exports) > 0)
                expected_export = exports[0]

            manifest_path = get_manifest_path(expected_export)
            self.assertTrue(manifest_path.exists())

            # 2. Deuxième passage avec --skip-existing : cutter ne doit PAS être rappelé
            cutter.reset_mock()
            cmd_batch(args_skip)
            cutter.assert_not_called()

            # 3. Troisième passage avec fichier vidéo altéré : cutter DOIT être rappelé
            expected_export.write_bytes(b"CORRUPTED_TAMPERED_VIDEO")
            cutter.reset_mock()
            cmd_batch(args_skip)
            cutter.assert_called_once()

    def test_manual_render_cannot_write_production(self):
        from tools.cli import build_parser, cmd_render
        args = build_parser().parse_args(["render", str(self.video), "--start", "0", "--end", "1",
                                          "--title", "Not approved", "--output", "output/forbidden.mp4"])
        with self.assertRaisesRegex(ValueError, "previews"):
            cmd_render(args)

    def test_legacy_batch_cannot_write_production(self):
        from tools.cli import build_parser, cmd_batch
        self.path.write_text(json.dumps(self.plan["clips"]), encoding="utf-8")
        args = build_parser().parse_args(["batch", str(self.video), "--clips", str(self.path),
                                         "--preview-legacy", "--out-dir", "output/forbidden"])
        with patch("tools.cli.resolve_video_path", return_value=str(self.video)), \
             patch("tools.cli.check_and_clean_on_video_switch"), \
             patch("tools.cli.cut_and_reframe") as cutter:
            with self.assertRaisesRegex(ValueError, "experiments/previews"):
                cmd_batch(args)
        cutter.assert_not_called()


class TestEditorialPolicy(unittest.TestCase):
    def plan(self):
        return {"scenes": [{"type": "narrative_flow", "start": 0, "end": 5,
                           "words": [{"text": "Truth", "start": i, "end": i + 0.8,
                                      "animation": "neon_flicker"} for i in range(4)]}]}

    def test_pause_from_source_not_held_caption(self):
        plan = self.plan()
        words = [{"word": "Truth", "start": i, "end": i + 0.5} for i in range(4)]
        result = apply_animation_policy(plan, words)
        animations = [w["animation"] for w in result["scenes"][0]["words"]]
        self.assertEqual(animations.count("neon_flicker"), 2)
        self.assertEqual(plan["scenes"][0]["words"][3]["animation"], "neon_flicker")
        self.assertEqual(apply_animation_policy(result, words), result)

    def test_no_pause_or_forged_marker_cannot_enable_flicker(self):
        plan = self.plan()
        plan["animation_policy_applied"] = True
        result = apply_animation_policy(plan, [])
        self.assertTrue(all(w["animation"] == "side_slide" for w in result["scenes"][0]["words"]))

    def test_grand_hero_sfpro_and_exact_tracking(self):
        plan = {"scenes": [{"type": "zigzag", "start": 0, "end": 2,
                           "hero": {"text": "FAILURE", "start": 0, "end": 2,
                                    "font": "sf_pro_stretch", "animation": "none"}}]}
        element = EditorialSubtitleRenderer().get_frame_elements(plan, 1)[0]
        self.assertEqual(element[3], FONT_SF_PRO_BOLD)
        self.assertEqual(element[6], -0.05 * element[4])
        self.assertEqual(sf_tracking(95), -4.75)

    def test_rasterization_preserves_fractional_spacing(self):
        renderer = EditorialSubtitleRenderer()
        with patch.object(renderer, "draw_text_spaced", wraps=renderer.draw_text_spaced) as draw:
            renderer.render_elements([(100, 800, "TEST", FONT_SF_PRO_BOLD, 95,
                                       (255, 228, 94, 255), -4.75, False, 1.15)])
        self.assertEqual(draw.call_args.args[5], -4.75)

    def test_grand_narrative_accent_really_slides(self):
        plan = {"scenes": [{"type": "narrative_flow", "start": 0, "end": 2,
                           "words": [{"text": "Truth", "start": 0, "end": 2,
                                      "font": "sf_pro_stretch", "animation": "side_slide"}]}]}
        renderer = EditorialSubtitleRenderer()
        self.assertLess(renderer.get_frame_elements(plan, 0)[0][0], renderer.get_frame_elements(plan, 1)[0][0])
