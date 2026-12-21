import json
import unittest
from dataclasses import asdict
from unittest.mock import patch

from tools.campaign_render import CampaignBatch, cutter_args, prepare


def batch(**overrides):
    layout = dict(mode="full", duo_mode="split", framing_focus=None, enable_title=True,
                  watermark_path=None, watermark_config=None, end_cta=None, guest_name=None,
                  exposure=None, sharpen=False, video_filter=None, title_font=None, square_bg="blur",
                  title_duration=3, source_caption_policy="complement")
    flags = dict(sub_template="simple", encoder="cpu", **overrides)
    return CampaignBatch("source.mp4", __file__, "transcript", "library", layout, flags,
                         {"min_duration": 1, "max_duration": 60}, False, True)


class CampaignRenderTests(unittest.TestCase):
    def test_plan_is_serializable_and_single_source_of_render_options(self):
        c = dict(start=10, end=12, title_duration=8, intro="pixel", keywords=["A"])
        plan = batch(intro="flash", force_subs=True).resolve(c, "Title")
        c["keywords"].clear()
        self.assertEqual(json.loads(json.dumps(asdict(plan)))["options"]["title_keywords"], ["A"])
        self.assertEqual(plan.options["title_duration"], 2)
        self.assertEqual(plan.options["intro"], "pixel")
        self.assertIsNone(plan.preparation.source_caption_policy)
        call = cutter_args(plan, "out.mp4")
        for key in plan.options:
            self.assertEqual(call[key], plan.manifest_params()[key])

    def test_approved_and_effective_bounds_are_distinct(self):
        plan = batch().resolve(dict(start=5, end=10), "Title")
        with patch("tools.podcast.prepare_podcast", return_value=(5, 9.8, {"intervals": []})) as mock:
            prepared = prepare(plan, {}, {"duration": 15})
        self.assertEqual(prepared.approved_bounds, (5, 10))
        self.assertEqual(plan.end, 10)
        self.assertEqual(cutter_args(prepared, "x")["end_time"], 9.8)
        self.assertTrue(mock.call_args.kwargs["align"])
        self.assertEqual(mock.call_args.kwargs["max_duration"], 60)

    def test_director_and_title_precedence(self):
        b = batch(micro_snap=True)
        b.layout["title_duration"] = None
        b.layout["enable_title"] = False
        edit = {"intervals": [{"frame": "split"}]}
        requested = b.resolve(dict(start=1, end=8, title_duration=1, _edit_plan=edit), "Title")
        with patch("tools.podcast.prepare_podcast") as podcast, patch(
                "tools.boundary.micro_snap_approved_boundaries") as snap:
            plan = prepare(requested, {}, {"duration": 10})
        podcast.assert_not_called()
        snap.assert_not_called()
        self.assertEqual(plan.edit_plan, edit)
        self.assertIsNone(plan.options["title_duration"])
        self.assertIsNone(plan.hook_title)

    def test_legacy_and_composed_captions(self):
        with patch("tools.podcast.prepare_podcast", return_value=(1, 5, None)) as mock:
            prepare(batch(preview_legacy=True).resolve(dict(start=1, end=5), "x"), {}, {"duration": 9})
            mock.assert_not_called()
            b = batch()
            b.flags["sub_template"] = "motion"
            prepare(b.resolve(dict(start=1, end=5, _editorial_plan={"version": 1}), "x"),
                    {}, {"duration": 9})
            self.assertFalse(mock.call_args.kwargs["align"])
            self.assertFalse(mock.call_args.kwargs["captions"])

    def test_campaign_never_publishes_after_manifest_failure(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tools import cli

        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "video.mp4"
            source.write_bytes(b"source")
            plan = root / "approved.json"
            plan.write_text("{}", encoding="utf8")
            transcript = root / "transcript.json"
            transcript.write_text("{}", encoding="utf8")
            args = cli.build_parser().parse_args([
                "batch", str(source), "--clips", str(plan), "--out-dir", directory,
                "--no-title", "--no-subs", "--encoder", "cpu",
            ])
            args.campaign_run = True
            args.prefix = "case"
            clips = [dict(start=0, end=1, caption="caption", hook_title="Title")]
            with patch.object(cli, "get_video_metadata", return_value=None), patch.object(
                cli, "check_and_clean_on_video_switch"
            ), patch("tools.curation.load_curated_plan", return_value=(clips, transcript)), patch(
                "tools.manifest.render_library_digest", return_value="library"
            ), patch.object(cli, "cut_and_reframe"), patch(
                "tools.manifest.write_export_manifest", side_effect=OSError("disk full")
            ), patch("traceback.print_exc"):
                result = args.func(args)
            self.assertIn(1, result["render_errors"])
            self.assertEqual(result["records"], [])
