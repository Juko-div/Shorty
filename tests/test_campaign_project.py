import hashlib
import io
import json
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from tools import cli, shorty3
from tools.shorty_sdk import LocalProject


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def write_json(path, document):
    path.write_text(json.dumps(document, ensure_ascii=False), encoding="utf-8")


class CampaignProjectTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name).resolve()
        self.source = self.root / "fixture.mp4"
        self.source.write_bytes(b"synthetic media identity; never decoded")
        self.transcript = self.root / "transcript.json"
        words = [
            {"word": "Avant", "start": 0.4, "end": 0.7},
            {"word": "Été", "start": 1.15, "end": 1.5},
            {"word": "ici.", "start": 3.1, "end": 3.5},
            {"word": "Après", "start": 4.2, "end": 4.5},
        ]
        write_json(self.transcript, {
            "duration": 6, "timebase": "source",
            "segments": [{"words": words}],
        })
        self.selection = self.root / "plan.json"
        # Synthetic approval fields exercise the production reader without an editorial claim.
        self.clip = {
            "start": 1, "end": 4, "hook_title": "Été témoin", "title_duration": 0.875,
            "selection_method": "semantic_subagent", "closure_kind": "complete",
            "requires_external_context": False, "cuts_required_response": False,
            "title_reason": "synthetic", "local_idea": "synthetic",
            "payoff": "synthetic", "ending_reason": "synthetic",
        }
        self.plan = {
            "schema_version": "shorty.curation/v1", "status": "approved",
            "reviewer": {"role": "shortform-curator", "name": "synthetic fixture"},
            "source_path": str(self.source), "source_sha256": digest(self.source),
            "transcript_path": self.transcript.name, "transcript_sha256": digest(self.transcript),
            "timebase": "source", "clips": [self.clip],
        }
        write_json(self.selection, self.plan)
        self.profile = self.root / "profile.json"
        write_json(self.profile, {
            "name": "Synthetic fixture", "default_mode": "full",
            "min_duration": 1, "max_duration": 5,
        })
        self.destination = self.root / "new-project.json"
        self.metadata = {
            "width": 1080, "height": 1920, "fps": 30.0, "duration": 6.0,
            "rotation": 0, "has_audio": True,
        }
        self.parser = cli.build_parser()
        # Replace media probing only. The CLI, plan reader and SDK save/read are real.
        for module in ("cli", "campaign_project", "ffmpeg"):
            probe = patch(f"tools.{module}.get_video_metadata", return_value=self.metadata)
            probe.start()
            self.addCleanup(probe.stop)
        av_probe = patch("av.open")
        container = av_probe.start().return_value.__enter__.return_value
        self.addCleanup(av_probe.stop)
        container.duration = 6_000_000
        container.streams = [SimpleNamespace(type="video"), SimpleNamespace(type="audio")]
        for target in ("tools.cli.check_and_clean_on_video_switch", "tools.cli.cut_and_reframe",
                       "tools.shorty3.render", "tools.cli.download_youtube_video"):
            guard = patch(target, side_effect=AssertionError(f"Unexpected call to {target}"))
            guard.start()
            self.addCleanup(guard.stop)

    def import_clip(self, *options, destination=None):
        args = self.parser.parse_args([
            "batch", str(self.source), "--campaign", str(self.profile),
            "--clips", str(self.selection), "--clip-index", "1",
            "--save-project", str(destination or self.destination), "--encoder", "cpu",
            "--json", *options,
        ])
        output = io.StringIO()
        with redirect_stdout(output), redirect_stderr(io.StringIO()):
            result = args.func(args)
        self.assertEqual(json.loads(output.getvalue()), result)
        return result

    def snapshot(self):
        return {p.name: p.read_bytes() for p in self.root.iterdir() if p.is_file()}

    def test_strict_import_reopens_prepared_cut_with_audio_and_words(self):
        before = self.snapshot()
        result = self.import_clip("--no-title", "--no-subs", "--no-loudnorm", "--micro-snap")
        project = LocalProject(self.destination).open().to_document()
        self.assertEqual(result["state"], "ready")
        self.assertEqual(result["outputs"], [])
        self.assertEqual(result["limitations"], [])
        self.assertEqual(project["schema"], "shorty.project/v1")
        self.assertEqual(project["revision"], 0)
        self.assertEqual(project["output"], {"width": 1080, "height": 1920, "fps": 30, "encoder": "cpu"})
        decision = result["campaign_import"]
        self.assertEqual(project["decisions"], [decision])
        self.assertEqual(decision["fidelity"], "decisions_only")
        self.assertEqual(decision["approved_bounds"], [1, 4])
        self.assertEqual(decision["prepared_bounds"], [1.07, 3.75])
        self.assertEqual(decision["effective_bounds"], [1.07, 3.75])
        self.assertEqual(decision["plan_sha256"], digest(self.selection))
        self.assertEqual(decision["transcript"], {
            "path": str(self.transcript), "sha256": digest(self.transcript), "timebase": "source",
        })
        self.assertEqual(project["media"], [
            {"id": "source", "path": str(self.source), "sha256": digest(self.source)},
        ])
        cut, audio = (track["items"][0] for track in project["tracks"])
        self.assertIs(cut["audio"], False)
        self.assertNotIn("fade_in", cut)
        self.assertNotIn("fade_out", cut)
        self.assertEqual(audio, {
            "id": "source-audio", "type": "audio", "media": "source",
            "start": 0, "source_start": 1.07, "duration": 2.68, "fade_in": 0.035, "fade_out": 0.06,
        })
        self.assertEqual((cut["start"], cut["source_start"], cut["duration"]), (0, 1.07, 2.68))
        self.assertEqual([(w["word"], w["start"], w["end"]) for w in cut["words"]],
                         [("Été", 1.15, 1.5), ("ici.", 3.1, 3.5)])
        self.assertEqual(shorty3.validate(project, self.destination), ([], 2.68))
        self.assertEqual(set(self.root.iterdir()), {
            self.source, self.selection, self.transcript, self.profile, self.destination,
        })
        after = self.snapshot()
        self.assertEqual({name: after[name] for name in before}, before)

    def test_draft_reports_omissions_and_preserves_an_editable_title(self):
        self.metadata.update(width=1920, height=1080)
        before = self.snapshot()
        with self.assertRaisesRegex(ValueError, "Import fidèle indisponible"):
            self.import_clip("--mode", "blur")
        self.assertEqual(self.snapshot(), before)
        result = self.import_clip("--mode", "blur", "--allow-draft")
        self.assertEqual(result["state"], "draft")
        self.assertEqual(result["campaign_import"]["fidelity"], "draft")
        self.assertEqual(result["limitations"], result["campaign_import"]["differences"])
        self.assertEqual(len(result["limitations"]), 4)
        for label in ("Cadrage", "Titre statique", "Mots horodatés", "sans normalisation"):
            self.assertTrue(any(label in entry for entry in result["limitations"]), label)
        self.assertEqual(result["campaign_import"]["title"]["clip_interval"], [0, 0.88])
        local = LocalProject(self.destination)
        items = local.inspect(0, 1)["items"]
        title = next(item for item in items if item["target"] == "title")
        self.assertEqual((title["kind"], title["text"], title["start"], title["end"]),
                         ("text", "Été témoin", 0, 0.88))
        self.assertEqual(local.list_subtitles()["items"], [])
        self.assertEqual(local.set_text("title", "Titre révisé", 0)["revision"], 1)
        self.assertEqual(local.open().to_document()["decisions"], [result["campaign_import"]])
        after = self.snapshot()
        self.assertEqual({name: after[name] for name in before}, before)

    def test_plan_and_transcript_fingerprints_block_changed_inputs(self):
        for path, error in ((self.source, "Vidéo source modifiée"),
                            (self.transcript, "Transcript modifié")):
            with self.subTest(path=path.name):
                original = path.read_bytes()
                path.write_bytes(original + b" ")
                before = self.snapshot()
                with self.assertRaisesRegex(ValueError, error):
                    self.import_clip("--allow-draft")
                self.assertEqual(self.snapshot(), before)
                path.write_bytes(original)

    def test_incompatible_plans_are_refused_even_as_drafts(self):
        edit = self.root / "edit.json"
        write_json(edit, {
            "schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": 1,
            "intervals": [{"start": 0, "end": 1, "frame": "auto"}, {"start": 1, "end": 3, "frame": "wide"}],
        })
        for fields, error in (({"duo_revision": {}}, "Révision duo non convertible"),
                              ({"edit_plan": edit.name}, "montage complexe")):
            with self.subTest(fields=fields):
                write_json(self.selection, {**self.plan, "clips": [{**self.clip, **fields}]})
                before = self.snapshot()
                with self.assertRaisesRegex(ValueError, error):
                    self.import_clip("--allow-draft")
                self.assertEqual(self.snapshot(), before)

    def test_destination_must_be_new_json_and_a_failed_write_leaves_originals(self):
        before = self.snapshot()
        for destination, error in ((self.selection, FileExistsError),
                                   (self.root / "invalid.mp4", ValueError)):
            with self.subTest(destination=destination.name):
                with self.assertRaises(error):
                    self.import_clip("--allow-draft", destination=destination)
                self.assertEqual(self.snapshot(), before)
        with patch("tools.shorty_sdk.os.link", side_effect=PermissionError("synthetic write denial")):
            with self.assertRaisesRegex(PermissionError, "synthetic write denial"):
                self.import_clip("--allow-draft")
        self.assertEqual(self.snapshot(), before)
        self.assertEqual({p.name for p in self.root.iterdir()}, set(before))
