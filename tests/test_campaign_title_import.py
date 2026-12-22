import unittest
from unittest.mock import patch

from tests import test_campaign_project as fixture
from tools.engine.clipping import ExportSettings
from tools.shorty_sdk import LocalProject


class CampaignTitleImportTests(unittest.TestCase):
    def setUp(self):
        sample = fixture.CampaignProjectTests()
        self.addCleanup(sample.doCleanups)
        sample.setUp()
        self.sample = sample

    @staticmethod
    def title_item(document):
        return next((item for track in document["tracks"] for item in track["items"]
                     if item["id"] == "title"), None)

    def test_full_layout_is_default_for_compatible_drafts_only(self):
        sample = self.sample
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "Import fidèle indisponible"):
            sample.import_clip("--no-subs", "--no-loudnorm")
        self.assertEqual(sample.snapshot(), before)

        result = sample.import_clip("--allow-draft", "--no-subs", "--no-loudnorm")
        self.assertEqual(result["state"], "draft")
        self.assertEqual(result["outputs"], [])
        self.assertTrue(any("une image plus tôt" in reason
                            for reason in result["limitations"]))
        local = LocalProject(sample.destination)
        document = local.open().to_document()
        self.assertEqual(self.title_item(document), {
            "id": "title", "type": "text", "text": "Été témoin", "start": 0,
            "duration": 0.88, "title_layout": "full",
        })
        provenance = document["decisions"][0]["title"]
        self.assertEqual(provenance["clip_interval"], [0, 0.88])
        self.assertEqual(provenance["title_layout"], "full")
        local.set_text("title", "Titre révisé", 0)
        self.assertEqual(self.title_item(local.open().to_document())["title_layout"], "full")

    def test_guests_keywords_other_formats_and_advercase_keep_generic_title(self):
        sample = self.sample
        for index, flags in enumerate((
            ("--guest-name", "Invité"), ("--title-keywords", "Été"), ("--mode", "blur"),
            ("--sub-template", "advercase"),
        )):
            with self.subTest(flags=flags):
                destination = sample.root / f"draft-{index}.json"
                result = sample.import_clip("--allow-draft", *flags, destination=destination)
                self.assertTrue(any("Titre statique" in reason for reason in result["limitations"]))
                self.assertNotIn("title_layout", result["campaign_import"]["title"])
                self.assertNotIn("title_layout", self.title_item(LocalProject(destination).open().to_document()))

    def test_custom_font_keeps_existing_external_reference_refusal(self):
        sample = self.sample
        fixture.write_json(sample.profile, {
            "name": "Synthetic fixture", "default_mode": "full", "title_font": "custom.otf",
        })
        before = sample.snapshot()
        with self.assertRaisesRegex(ValueError, "title_font"):
            sample.import_clip("--allow-draft")
        self.assertEqual(sample.snapshot(), before)

    def test_disabled_title_does_not_add_a_title_item_or_provenance_layout(self):
        sample = self.sample
        result = sample.import_clip("--allow-draft", "--no-title", "--no-subs", "--no-loudnorm")
        self.assertEqual(result["state"], "ready")
        self.assertIsNone(self.title_item(LocalProject(sample.destination).open().to_document()))
        self.assertNotIn("title_layout", result["campaign_import"]["title"])

    def test_missing_local_emoji_keeps_generic_title(self):
        sample = self.sample
        sample.clip["hook_title"] = "Été témoin 🔥"
        fixture.write_json(sample.selection, sample.plan)
        with patch("tools.emoji.EMOJIS_DIR", sample.root / "missing"):
            result = sample.import_clip("--allow-draft")
        self.assertNotIn("title_layout", result["campaign_import"]["title"])

    def test_project_title_layout_is_optional_and_validated(self):
        source = self.sample.source
        base = LocalProject.from_source(source, 0, 4)
        old_item = self.title_item(base.with_title("title", "Titre témoin").to_document())
        self.assertEqual(old_item, {
            "id": "title", "type": "text", "text": "Titre témoin", "start": 0, "duration": 3,
        })
        self.assertEqual(base.with_title("title", "Titre témoin", title_layout=None).to_document(),
                         base.with_title("title", "Titre témoin").to_document())
        with self.assertRaisesRegex(ValueError, "Disposition de titre inconnue"):
            base.with_title("title", "Titre témoin", title_layout="square")
        small = LocalProject.from_source(source, 0, 4, output=ExportSettings(width=720, height=1280))
        with self.assertRaisesRegex(ValueError, "1080"):
            small.with_title("title", "Titre témoin", title_layout="full")
        self.assertIsNone(self.title_item(base.to_document()))
