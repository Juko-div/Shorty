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
        with patch("tools.decide.passage.prepare", return_value=(5, 9.8, {"intervals": []})) as mock:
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
        with patch("tools.decide.passage.prepare") as podcast, patch(
                "tools.boundary.micro_snap_approved_boundaries") as snap:
            plan = prepare(requested, {}, {"duration": 10})
        podcast.assert_not_called()
        snap.assert_not_called()
        self.assertEqual(plan.edit_plan, edit)
        self.assertIsNone(plan.options["title_duration"])
        self.assertIsNone(plan.hook_title)

    def test_legacy_and_composed_captions(self):
        with patch("tools.decide.passage.prepare", return_value=(1, 5, None)) as mock:
            prepare(batch(preview_legacy=True).resolve(dict(start=1, end=5), "x"), {}, {"duration": 9})
            mock.assert_not_called()
            b = batch()
            b.flags["sub_template"] = "motion"
            prepare(b.resolve(dict(start=1, end=5, _editorial_plan={"version": 1}), "x"),
                    {}, {"duration": 9})
            self.assertFalse(mock.call_args.kwargs["align"])

    def test_a_request_has_the_defaults_of_its_command(self):
        """A campaign and the command line must not drift apart."""
        from dataclasses import fields

        from tools.batch import BatchRequest
        from tools.cli import build_parser
        from tools.commands.curate import AnalysisRequest

        for request, argv, internal in (
                (BatchRequest("v", "c"), ["batch", "v", "--clips", "c"], {"prefix", "lang", "campaign_run", "retry_exports", "duration_blocked"}),
                (AnalysisRequest("v"), ["analyze", "v"], {"curation_directory"})):
            parsed = vars(build_parser().parse_args(argv))
            names = {item.name for item in fields(request)}
            with self.subTest(command=argv[0]):
                self.assertEqual({name: getattr(request, name) for name in names - internal}, {name: parsed[name] for name in names - internal})
                self.assertEqual(set(parsed) - names - {"command", "func", "no_gemini"}, set())

    def test_a_clip_that_fails_for_any_reason_leaves_the_others(self):
        import subprocess
        from pathlib import Path
        from tempfile import TemporaryDirectory

        from tools import batch as batches

        failures = {2: subprocess.TimeoutExpired("ffmpeg", 60), 3: KeyError("x"), 4: ValueError("no")}

        def cut(**options):
            if options["start_time"] in failures:
                raise failures[options["start_time"]]
            Path(options["output_path"]).write_bytes(b"clip")

        for workers in (1, 2):
            with self.subTest(workers=workers), TemporaryDirectory() as directory:
                root = Path(directory)
                source, plan, transcript = root / "video.mp4", root / "approved.json", root / "transcript.json"
                source.write_bytes(b"source")
                plan.write_text("{}", encoding="utf8")
                transcript.write_text("{}", encoding="utf8")
                request = batches.BatchRequest(str(source), str(plan), out_dir=str(root / "clips"), prefix="case", no_title=True, no_subs=True, encoder="cpu", workers=workers)
                clips = [dict(start=number, end=number + 1, caption="caption", hook_title="Title") for number in (1, 2, 3, 4, 5)]
                with patch.object(batches, "get_video_metadata", return_value=None), patch.object(batches, "check_and_clean_on_video_switch"), \
                        patch("tools.curation.load_curated_plan", return_value=(clips, transcript)), patch("tools.manifest.render_library_digest", return_value="library"), \
                        patch.object(batches, "cut_and_reframe", cut), patch("tools.manifest.write_export_manifest"):
                    report = batches.render_batch(request)
                self.assertEqual((report["status"], report["total_rendered"], sorted(report["render_errors"])), ("incomplete", 2, [2, 3, 4]))
                self.assertEqual(report["render_errors"][2]["type"], "TimeoutExpired")
                self.assertEqual(Path(report["posts_markdown"]).read_text(encoding="utf-8").count("**Fichier vidéo**"), 2)

    def test_campaign_never_publishes_after_manifest_failure(self):
        from pathlib import Path
        from tempfile import TemporaryDirectory
        from tools import batch as batches

        with TemporaryDirectory() as directory:
            root = Path(directory)
            source = root / "video.mp4"
            source.write_bytes(b"source")
            plan = root / "approved.json"
            plan.write_text("{}", encoding="utf8")
            transcript = root / "transcript.json"
            transcript.write_text("{}", encoding="utf8")
            request = batches.BatchRequest(str(source), str(plan), out_dir=directory, prefix="case", no_title=True, no_subs=True,
                                           encoder="cpu", campaign_run=True)
            clips = [dict(start=0, end=1, caption="caption", hook_title="Title")]
            with patch.object(batches, "get_video_metadata", return_value=None), patch.object(
                batches, "check_and_clean_on_video_switch"
            ), patch("tools.curation.load_curated_plan", return_value=(clips, transcript)), patch(
                "tools.manifest.render_library_digest", return_value="library"
            ), patch.object(batches, "cut_and_reframe"), patch(
                "tools.manifest.write_export_manifest", side_effect=OSError("disk full")
            ), patch("traceback.print_exc"):
                result = batches.render_batch(request)
            self.assertIn(1, result["render_errors"])
            self.assertEqual(result["records"], [])
