import tempfile
import unittest
from copy import deepcopy
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from tools import shorty3
from tools.engine.subtitles import DEFAULT_STYLE
from tools.engine.validation import SCHEMA, validate_document


def legacy_document():
    return {
        "schema": SCHEMA,
        "output": {"width": 320, "height": 180, "fps": 24},
        "media": [{"id": "source", "path": "source.mkv"}],
        "tracks": [{"items": [
            {"type": "video", "media": "source", "source_start": "0.5",
             "duration": "2", "audio": True},
            {"type": "text", "text": "Avant", "start": 0.5, "duration": 1},
        ]}],
        "legacy_metadata": {"preserve": True},
    }


class DocumentValidationTests(unittest.TestCase):
    def test_legacy_document_can_be_checked_without_touching_media(self):
        document = legacy_document()
        before = deepcopy(document)
        with (
            patch("builtins.open", side_effect=AssertionError("file opened")),
            patch("pathlib.Path.resolve", side_effect=AssertionError("path resolved")),
            patch("av.open", side_effect=AssertionError("media probed")),
        ):
            validation = validate_document(document)
        self.assertEqual(validation.errors, ())
        self.assertEqual(validation.duration, 2.0)
        self.assertEqual(validation.media[0].path, "source.mkv")
        use, = validation.media_uses
        self.assertEqual((use.id, use.stream, use.source_end, use.audio), ("source", "video", 2.5, True))
        self.assertEqual(document, before)

    def test_reports_document_diagnostics_without_media(self):
        document = legacy_document()
        document.update(brief={"max_duration": 1}, schema="future")
        document["output"]["width"] = 319
        document["media"].append(dict(document["media"][0]))
        document["tracks"][0]["items"].extend([
            {"type": "video", "media": "missing", "duration": 1},
            {"type": "shape", "color": 0, "duration": 1, "width": -1},
            {"type": "text", "duration": 0},
            {"type": "subtitle"},
            {"type": "projector"},
        ])
        validation = validate_document(document)
        self.assertEqual(validation.duration, 2)
        self.assertEqual(validation.errors, (
            "Version de projet inconnue",
            "Dimensions impaires",
            "Identifiant média absent ou dupliqué",
            "Média non référencé : missing",
            "Couleur invalide",
            "Paramètres de calque invalides",
            "Intervalle invalide",
            "Un sous-titre doit appartenir à la piste de sous-titres",
            "Type inconnu : projector",
            "La durée dépasse la limite du brief",
        ))

    def test_validates_cues_and_framing_as_document_rules(self):
        document = legacy_document()
        track = {
            "type": "subtitles", "style": dict(DEFAULT_STYLE, enabled=False),
            "items": [{"type": "subtitle", "id": "s", "start": 0.5, "duration": 1.5, "text": "Avant"}],
        }
        document["tracks"].append(track)
        video = document["tracks"][0]["items"][0]
        video.update(type="framed_video", duration=2, framing={
            "version": 1, "tracks": {"solo": [[0, 0.5, 0.5]]},
            "layouts": [[0, "solo"]], "overrides": {},
        })
        self.assertEqual(validate_document(document).errors, ())
        track["items"][0]["duration"] = 2
        self.assertIn("Subtitle outside the cut", validate_document(document).errors[0])
        track["items"][0]["duration"] = 1.5
        video["framing"]["tracks"]["solo"][0][1] = 2
        self.assertIn("Points de cadrage invalides", validate_document(document).errors[0])
        self.assertTrue(validate_document({"tracks": [None]}).errors[0].startswith("Projet mal formé"))


class LocalValidationTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.project = Path(temp.name) / "project.json"
        self.source = self.project.with_name("source.mkv")
        self.document = legacy_document()

    def test_local_adapter_checks_file_and_digest(self):
        media = self.document["media"][0]
        media["sha256"] = "bad hash"
        with patch("av.open") as probe:
            errors, duration = shorty3.validate(self.document, self.project)
        self.assertEqual((errors, duration), ([f"Média introuvable : {self.source}"], 2))
        probe.assert_not_called()
        self.source.write_bytes(b"synthetic source")
        with patch("av.open", side_effect=OSError("bad container")):
            errors, duration = shorty3.validate(self.document, self.project)
        self.assertEqual(duration, 2)
        self.assertIn("Empreinte différente : source", errors)
        self.assertIn(f"Média illisible : {self.source} (bad container)", errors)

    def test_local_adapter_checks_streams_and_source_bounds_with_one_probe(self):
        self.source.touch()
        media = self.document["media"][0]
        media["sha256"] = shorty3.sha256(self.source)
        video = self.document["tracks"][0]["items"][0]
        self.document["tracks"][0]["items"].append(dict(video, audio=False, source_start=0.55))
        container = MagicMock()
        container.__enter__.return_value = SimpleNamespace(
            duration=2_500_000, streams=[SimpleNamespace(type="video")],
        )
        with patch("av.open", return_value=container) as probe:
            errors, duration = shorty3.validate(self.document, self.project)
        self.assertEqual((errors, duration), (
            [f"Piste video absente : {self.source}", f"Plage hors média : {self.source}"], 2,
        ))
        probe.assert_called_once_with(str(self.source))
