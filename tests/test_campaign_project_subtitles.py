import unittest

from tests import test_campaign_project as fixture
from tools.manifest import render_library_digest
from tools.shorty_sdk import LocalProject


class CampaignProjectSubtitlesTests(unittest.TestCase):
    def setUp(self):
        sample = fixture.CampaignProjectTests()
        self.addCleanup(sample.doCleanups)
        sample.setUp()
        self.sample = sample

    def test_import_generates_an_independent_editable_draft_track(self):
        sample = self.sample
        before = sample.snapshot()
        result = sample.import_clip(
            "--allow-draft", "--project-subtitles", "--micro-snap", "--no-loudnorm",
        )
        local = LocalProject(sample.destination)
        project = local.open().to_document()
        decision = project["decisions"][0]
        self.assertEqual(result["state"], "draft")
        self.assertEqual(project["revision"], 0)
        self.assertTrue(decision["project_subtitles"])
        self.assertEqual(decision["render_library_sha256"], render_library_digest())
        self.assertRegex(decision["render_library_sha256"], "^[0-9a-f]{64}$")
        self.assertEqual(decision["effective_bounds"], [1.07, 3.75])
        self.assertEqual(project["media"][0]["sha256"], fixture.digest(sample.source))
        self.assertEqual([track["items"][0]["id"] for track in project["tracks"][:-1]], ["cut", "title", "source-audio"])
        self.assertEqual(project["tracks"][1]["items"][0]["text"], "Été témoin")
        page = local.list_subtitles()
        self.assertEqual(page["style"]["preset"], "simple")
        self.assertEqual([cue["text"] for cue in page["items"]], ["Été", "ici."])
        self.assertAlmostEqual(page["items"][0]["start"], 0.08)
        self.assertAlmostEqual(page["items"][-1]["end"], 2.43)
        self.assertTrue(any("style, de l’animation et du placement de campagne" in reason
                            for reason in result["limitations"]))
        self.assertTrue(any("Incrustations source non détectées" in reason
                            for reason in result["limitations"]))
        cue = page["items"][0]
        local.update_subtitle(cue["id"], revision=0, text="Été révisé")
        self.assertEqual(local.list_subtitles()["items"][0]["text"], "Été révisé")
        self.assertEqual(local.open().to_document()["tracks"][:-1], project["tracks"][:-1])
        after = sample.snapshot()
        self.assertEqual({name: after[name] for name in before}, before)

    def test_option_requires_an_explicit_draft_and_enabled_campaign_subtitles(self):
        sample = self.sample
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "requiert --save-project et --allow-draft"):
            sample.import_clip("--project-subtitles")
        batch = sample.parser.parse_args([
            "batch", str(sample.source), "--clips", str(sample.selection), "--project-subtitles",
        ])
        with self.assertRaisesRegex(ValueError, "requiert --save-project et --allow-draft"):
            batch.func(batch)
        with self.assertRaisesRegex(ValueError, "sous-titres de campagne activés"):
            sample.import_clip("--allow-draft", "--project-subtitles", "--no-subs")
        self.assertEqual(sample.snapshot(), before)

    def test_existing_editorial_plan_is_refused(self):
        sample = self.sample
        editor = sample.root / "editorial.json"
        fixture.write_json(editor, {
            "source_start": 1, "timebase": "clip_relative", "scenes": [
                {"type": "narrative_flow", "start": 0, "end": 1,
                 "words": [{"text": "Été", "start": 0.1, "end": 0.5}]},
            ],
        })
        sample.clip["editorial_plan"] = editor.name
        fixture.write_json(sample.selection, sample.plan)
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "plan éditorial de sous-titres"):
            sample.import_clip("--allow-draft", "--project-subtitles")
        self.assertEqual(sample.snapshot(), before)

    def test_no_usable_words_prevents_creation(self):
        sample = self.sample
        fixture.write_json(sample.transcript, {"duration": 6, "timebase": "source", "segments": []})
        sample.plan["transcript_sha256"] = fixture.digest(sample.transcript)
        sample.clip["visual_only"] = True
        fixture.write_json(sample.selection, sample.plan)
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "Aucun mot exploitable"):
            sample.import_clip("--allow-draft", "--project-subtitles")
        self.assertEqual(sample.snapshot(), before)

    def test_unchanged_boundary_anchor_is_allowed_but_a_correction_is_refused(self):
        sample = self.sample
        edit_path = sample.root / "edit.json"
        sample.clip["edit_plan"] = edit_path.name
        fixture.write_json(sample.selection, sample.plan)
        anchor = {"word": "ici.", "start": 3.1, "end": 3.5, "time": 3.5}
        edit = {
            "schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": 1,
            "intervals": [{"start": 0, "end": 3, "frame": "wide"}], "approved_bounds": [1, 4],
            "audio_boundaries": {"end": "aligned", "end_word": anchor},
        }
        fixture.write_json(edit_path, edit)
        result = sample.import_clip("--allow-draft", "--project-subtitles")
        self.assertEqual(result["state"], "draft")
        self.assertEqual(LocalProject(sample.destination).list_subtitles()["items"][-1]["end"], 2.5)
        anchor["time"] = 3.6
        fixture.write_json(edit_path, edit)
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "corrections locales des mots"):
            sample.import_clip("--allow-draft", "--project-subtitles", destination=sample.root / "other.json")
        self.assertEqual(sample.snapshot(), before)
