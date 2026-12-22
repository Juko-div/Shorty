import unittest
from unittest.mock import patch

from tests import test_campaign_project as fixture
from tools.engine.face_observations import Face, FaceObservation
from tools.shorty_sdk import LocalProject


class CampaignProjectDuoTests(unittest.TestCase):
    def setUp(self):
        sample = fixture.CampaignProjectTests()
        self.addCleanup(sample.doCleanups)
        sample.setUp()
        self.sample = sample
        sample.metadata.update(width=1920, height=1080)
        sample.clip["mode"] = "split"
        fixture.write_json(sample.selection, sample.plan)
        fixture.write_json(sample.profile, {
            "name": "Synthetic fixture", "genre": "podcast", "default_mode": "split",
            "duo_mode": "split", "sub_template": "simple", "no_title": True,
        })
        patches = (
            patch("tools.clip_boundaries.resolve_clip_boundaries", return_value=(
                1.07, 3.75, {"start": "unconfirmed", "end": "unconfirmed"},
            )),
            patch("tools.face_tracks.collect_observations", return_value=(
                FaceObservation(0, (Face(.25, .51, 15), Face(.75, .53, 15))),
                FaceObservation(.24, (Face(.30, .51, 15), Face(.75, .53, 15))),
            )),
            patch("tools.podcast.plan_podcast", side_effect=AssertionError("No analysis proxy")),
        )
        self.align, self.faces, _ = [probe.start() for probe in patches]
        for probe in patches:
            self.addCleanup(probe.stop)

    def import_duo(self, *options):
        return self.sample.import_clip("--allow-draft", "--project-framing", "duo", *options)

    def test_split_profile_imports_adjusted_bounds_as_two_editable_views(self):
        sample = self.sample
        before = sample.snapshot()
        result = self.import_duo("--project-subtitles")
        local = LocalProject(sample.destination)
        document = local.open().to_document()
        cut, audio, _ = [track["items"][0] for track in document["tracks"]]
        self.assertEqual(result["state"], "draft")
        self.assertEqual(result["outputs"], [])
        self.assertEqual(document["schema"], "shorty.project/v1")
        self.assertEqual(document["revision"], 0)
        decision = result["campaign_import"]
        self.assertEqual(decision["options"]["mode"], "split")
        self.assertEqual(decision["options"]["duo_mode"], "split")
        self.assertEqual(decision["approved_bounds"], [1, 4])
        self.assertEqual(decision["effective_bounds"], [1.07, 3.75])
        self.assertEqual(decision["alignment"]["approved_bounds"], [1, 4])
        self.align.assert_called_once()
        self.faces.assert_called_once_with(sample.source, 1.07, 2.68)
        self.assertEqual(cut["type"], "framed_video")
        self.assertEqual(cut["framing"]["layouts"], [[0, "duo"]])
        self.assertEqual(len(cut["framing"]["tracks"]["left"]), 2)
        self.assertEqual(len(cut["framing"]["tracks"]["right"]), 1)
        self.assertIs(cut["audio"], False)
        self.assertEqual((audio["id"], audio["source_start"], audio["duration"]), ("source-audio", 1.07, 2.68))
        page = local.list_subtitles()
        self.assertEqual(page["style"]["position"], "center")
        self.assertEqual([cue["text"] for cue in page["items"]], ["Été", "ici."])
        local.update_subtitle(page["items"][0]["id"], revision=0, text="Correction")
        self.assertEqual(local.open().to_document()["tracks"][:-1], document["tracks"][:-1])
        after = sample.snapshot()
        self.assertEqual({name: after[name] for name in before}, before)

    def test_refuses_strict_import_conflicting_choices_and_ambiguous_faces(self):
        sample = self.sample
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "requiert --save-project et --allow-draft"):
            sample.import_clip("--project-framing", "duo")
        with self.assertRaisesRegex(ValueError, "mode duo split explicite"):
            self.import_duo("--duo-mode", "speaker")
        with self.assertRaisesRegex(ValueError, "format et le mode duo split"):
            self.import_duo("--mode", "full")
        with self.assertRaisesRegex(ValueError, "cadrage de campagne explicite"):
            self.import_duo("--framing-focus", "speaker")
        self.align.assert_not_called()
        self.faces.assert_not_called()
        self.assertEqual(sample.snapshot(), before)
        self.faces.return_value = (
            FaceObservation(0, (Face(.25, .5, 15), Face(.5, .5, 15), Face(.75, .5, 15))),
        )
        with self.assertRaisesRegex(ValueError, "Plus de deux visages"):
            self.import_duo()
        self.assertEqual(sample.snapshot(), before)

    def test_conflicting_approved_clip_mode_is_refused(self):
        sample = self.sample
        sample.clip["mode"] = "full"
        fixture.write_json(sample.selection, sample.plan)
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "format approuvé du clip"):
            self.import_duo()
        self.faces.assert_not_called()
        self.assertEqual(sample.snapshot(), before)

    def test_anchors_preserve_draft_safety_without_blocking_a_video_only_draft(self):
        anchor = {"word": "ici.", "start": 3.1, "end": 3.5, "time": 3.6}
        self.align.return_value = (1.07, 3.75, {"end": "aligned", "end_word": anchor})
        before = self.sample.snapshot()
        with self.assertRaisesRegex(ValueError, "corrections locales des mots"):
            self.import_duo("--project-subtitles")
        self.faces.assert_not_called()
        self.assertEqual(self.sample.snapshot(), before)
        result = self.import_duo()
        self.assertEqual(result["state"], "draft")
        self.assertEqual(result["campaign_import"]["alignment"]["audio_boundaries"]["end_word"], anchor)
        self.assertEqual(LocalProject(self.sample.destination).list_subtitles()["items"], [])

    def test_unchanged_anchor_allows_subtitle_track(self):
        anchor = {"word": "ici.", "start": 3.1, "end": 3.5, "time": 3.5}
        self.align.return_value = (1.07, 3.75, {"end": "aligned", "end_word": anchor})
        self.import_duo("--project-subtitles")
        subtitles = LocalProject(self.sample.destination).list_subtitles()
        self.assertAlmostEqual(subtitles["items"][-1]["end"], 2.43)
