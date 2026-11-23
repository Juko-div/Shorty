"""
Tests unitaires pour tools/manifest.py (Manifeste de rendu & réactivation de --skip-existing).
"""

import json
import tempfile
import unittest
from pathlib import Path

from tools.manifest import (
    compute_file_digest,
    get_cached_file_digest,
    build_clip_identity,
    write_export_manifest,
    verify_export_manifest,
    get_manifest_path,
    MANIFEST_SCHEMA_VERSION,
)


class TestManifest(unittest.TestCase):
    def setUp(self):
        self.temp_dir = tempfile.TemporaryDirectory()
        self.dir_path = Path(self.temp_dir.name)

        # Création d'une vidéo source factice
        self.source_video = self.dir_path / "source.mp4"
        self.source_video.write_bytes(b"FAKE_VIDEO_SOURCE_BYTES_123456789")

        # Options de rendu factices
        self.render_params = {
            "mode": "crop_card_1to1",
            "sub_template": "editorial_hybrid",
            "duo_mode": "speaker",
            "enable_subtitles": True,
            "enable_title": True,
            "title_duration": 3.0,
            "watermark_path": None,
            "guest_name": None,
            "bleep": False,
            "bleep_sound": "duck",
            "money_sfx": False,
            "encoder": "auto",
            "exposure": None,
            "sharpen": False,
            "video_filter": None,
            "square_bg": "blur",
        }

    def tearDown(self):
        self.temp_dir.cleanup()

    def test_compute_file_digest(self):
        digest1 = compute_file_digest(self.source_video)
        self.assertIsInstance(digest1, str)
        self.assertEqual(len(digest1), 64)

        # Vérification du cache
        digest2 = get_cached_file_digest(self.source_video)
        self.assertEqual(digest1, digest2)

    def test_build_clip_identity_determinism(self):
        id1 = build_clip_identity(
            video_path=self.source_video,
            start=10.0,
            end=25.0,
            hook_title="Test Titre",
            render_params=self.render_params,
        )
        id2 = build_clip_identity(
            video_path=self.source_video,
            start=10.0,
            end=25.0,
            hook_title="Test Titre",
            render_params=self.render_params,
        )
        self.assertEqual(id1["identity_hash"], id2["identity_hash"])

        # Différence si le titre change
        id3 = build_clip_identity(
            video_path=self.source_video,
            start=10.0,
            end=25.0,
            hook_title="Autre Titre",
            render_params=self.render_params,
        )
        self.assertNotEqual(id1["identity_hash"], id3["identity_hash"])

        # Différence si les bornes changent
        id4 = build_clip_identity(
            video_path=self.source_video,
            start=10.0,
            end=25.5,
            hook_title="Test Titre",
            render_params=self.render_params,
        )
        self.assertNotEqual(id1["identity_hash"], id4["identity_hash"])

        # Différence si le mode change
        params_diff = dict(self.render_params, mode="full")
        id5 = build_clip_identity(
            video_path=self.source_video,
            start=10.0,
            end=25.0,
            hook_title="Test Titre",
            render_params=params_diff,
        )
        self.assertNotEqual(id1["identity_hash"], id5["identity_hash"])

    def test_write_and_verify_manifest_success(self):
        export_file = self.dir_path / "export_001.mp4"
        export_file.write_bytes(b"RENDERED_CLIP_BYTES_987654321")

        identity = build_clip_identity(
            video_path=self.source_video,
            start=5.0,
            end=20.0,
            hook_title="Mon Premier Short",
            render_params=self.render_params,
        )

        manifest_path = write_export_manifest(export_file, identity, extra_meta={"slug": "clip_001"})
        self.assertTrue(manifest_path.exists())
        self.assertEqual(manifest_path, get_manifest_path(export_file))

        # Vérification positive
        is_valid, reason = verify_export_manifest(export_file, identity)
        self.assertTrue(is_valid)
        self.assertEqual(reason, "Manifeste et export conformes")

    def test_verify_manifest_tampered_video(self):
        export_file = self.dir_path / "export_tampered.mp4"
        export_file.write_bytes(b"ORIGINAL_BYTES")

        identity = build_clip_identity(
            video_path=self.source_video,
            start=5.0,
            end=20.0,
            hook_title="Titre",
            render_params=self.render_params,
        )
        write_export_manifest(export_file, identity)

        # Falsification du fichier vidéo
        export_file.write_bytes(b"MODIFIED_BYTES_CORRUPTED")

        is_valid, reason = verify_export_manifest(export_file, identity)
        self.assertFalse(is_valid)
        self.assertIn("modifié", reason.lower())

    def test_verify_manifest_changed_options(self):
        export_file = self.dir_path / "export_options.mp4"
        export_file.write_bytes(b"SOME_BYTES")

        identity1 = build_clip_identity(
            video_path=self.source_video,
            start=5.0,
            end=20.0,
            hook_title="Titre",
            render_params=self.render_params,
        )
        write_export_manifest(export_file, identity1)

        # Changement d'option dans la nouvelle requête
        new_params = dict(self.render_params, bleep=True)
        identity2 = build_clip_identity(
            video_path=self.source_video,
            start=5.0,
            end=20.0,
            hook_title="Titre",
            render_params=new_params,
        )

        is_valid, reason = verify_export_manifest(export_file, identity2)
        self.assertFalse(is_valid)
        self.assertIn("différente", reason.lower())

    def test_verify_manifest_missing_files(self):
        export_file = self.dir_path / "non_existent.mp4"
        identity = build_clip_identity(
            video_path=self.source_video,
            start=0.0,
            end=10.0,
            hook_title="Absent",
            render_params=self.render_params,
        )
        is_valid, reason = verify_export_manifest(export_file, identity)
        self.assertFalse(is_valid)
        self.assertIn("absent", reason.lower())

        # Fichier vide (0 octets)
        empty_file = self.dir_path / "empty.mp4"
        empty_file.write_bytes(b"")
        is_valid, reason = verify_export_manifest(empty_file, identity)
        self.assertFalse(is_valid)
        self.assertIn("0 octets", reason.lower())


if __name__ == "__main__":
    unittest.main()
