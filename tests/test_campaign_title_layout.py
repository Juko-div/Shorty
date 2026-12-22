import subprocess
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import av
from PIL import Image

from tools import emoji, shorty3, title
from tools.engine.project import Project
from tools.engine.validation import validate_document
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty3_review import _fingerprint
from tools.shorty3_title import render_full_title
from tools.shorty_sdk import LocalProject


HEADLINE = "The Best Part of the Entire Conversation Is What Happens Next"


def document(**overrides):
    headline = dict(id="headline", type="text", title_layout="full", text=HEADLINE,
                    start=0, duration=0.2)
    headline.update(overrides)
    return {
        "schema": shorty3.SCHEMA,
        "output": dict(width=1080, height=1920, fps=10),
        "media": [],
        "tracks": [{"items": [dict(type="shape", start=0, duration=0.5, color="black"),
                              headline]}],
    }


class CampaignTitleTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.root = Path(root.name)

    def test_only_full_unstyled_text_is_supported(self):
        self.assertFalse(validate_document(document()).errors)
        for overrides in (
            {"title_layout": None}, {"title_layout": "square"}, {"type": "shape"},
            {"font_size": 52}, {"font": "custom"}, {"color": "white"}, {"x": 0},
            {"move": {}}, {"fade_in": 0.1}, {"position": "center"},
        ):
            with self.subTest(overrides=overrides):
                self.assertTrue(validate_document(document(**overrides)).errors)
        wrong_size = document()
        wrong_size["output"]["width"] = 720
        self.assertTrue(validate_document(wrong_size).errors)

    def test_full_requires_nonblank_text_within_project_limit(self):
        missing = document()
        missing["tracks"][0]["items"][1].pop("text")
        self.assertTrue(validate_document(missing).errors)
        for text in (None, 1, "", "   ", "a" * 2001):
            with self.subTest(text=str(text)[:16]):
                self.assertTrue(validate_document(document(text=text)).errors)
        self.assertFalse(validate_document(document(text="a" * 2000)).errors)
        del missing["tracks"][0]["items"][1]["title_layout"]
        self.assertFalse(validate_document(missing).errors)

    def test_overlay_matches_campaign_pixels_at_both_sizes(self):
        expected_path = self.root / "campaign.png"
        title.create_title_overlay(HEADLINE, expected_path, layout_mode="full")
        with Image.open(expected_path) as expected:
            x1, y1, x2, y2 = expected.getchannel("A").getbbox()
            self.assertLess(abs((x1 + x2) / 2 - 540), 15)
            self.assertGreaterEqual(y1, 240)
            self.assertGreater(y2 - y1, 65)
            for size in ((1080, 1920), (360, 640)):
                with self.subTest(size=size):
                    actual_path = self.root / "project.png"
                    render_full_title(HEADLINE, actual_path, size)
                    with Image.open(actual_path) as actual:
                        reference = expected.resize(size, Image.Resampling.LANCZOS)
                        self.assertEqual(actual.size, size)
                        self.assertTrue(actual.tobytes() == reference.tobytes())

    def test_offline_emoji_asset_changes_fingerprint(self):
        project = document(text="A headline \U0001f525")
        with patch.object(emoji, "EMOJIS_DIR", self.root), patch(
            "tools.emoji.urllib.request.urlopen"
        ) as network:
            missing = _fingerprint(project, self.root)
            render_full_title("A headline \U0001f525", self.root / "output.png", (360, 640))
            network.assert_not_called()
            Image.new("RGBA", (20, 20), "red").save(self.root / "1f525.png")
            self.assertNotEqual(missing, _fingerprint(project, self.root))

    def test_cache_tracks_font_file(self):
        font = self.root / "title.otf"
        font.write_bytes(b"font")
        project = document()
        with patch.object(title, "get_bold_font", return_value=SimpleNamespace(path=font)):
            previous = _fingerprint(project, self.root)
            font.write_bytes(b"updated font")
            self.assertNotEqual(previous, _fingerprint(project, self.root))

    def test_full_title_bypasses_scene_cache(self):
        project = document()
        project["output"]["scene_cache"] = True
        with patch("tools.shorty3_cache.render_cached") as scene_cache, patch(
            "tools.shorty3_title.render_full_title", side_effect=ValueError("render sentinel")
        ):
            with self.assertRaisesRegex(ValueError, "render sentinel"):
                shorty3.render(project, self.root / "project.json", self.root / "out.mp4")
            scene_cache.assert_not_called()

    def test_preview_cut_and_title_restoration(self):
        source = self.root / "source.mp4"
        subprocess.run([
            get_ffmpeg_exe(), "-hide_banner", "-loglevel", "error", "-nostdin",
            "-f", "lavfi", "-i", "color=black:s=32x32:r=10:d=0.6",
            "-c:v", "mpeg4", str(source),
        ], check=True, timeout=30)
        project = document()
        project["media"] = [{"id": "source", "path": source.name}]
        project["tracks"][0]["items"][0] = dict(
            id="cut", type="video", media="source", start=0, duration=0.5,
        )
        local = LocalProject(self.root / "project.json")
        revision = local.create(Project(project)).revision
        first = local.preview(0, 0.5)
        self.assertFalse(first["cached"])
        self.assertTrue(local.preview(0, 0.5)["cached"])
        with av.open(first["outputs"][0]) as media:
            frames = [
                frame.to_image().convert("L").point(lambda level: 255 if level >= 180 else 0).getbbox()
                for frame in media.decode(video=0)
            ]
        self.assertEqual([bounds is not None for bounds in frames], [True, True, False, False, False])
        changed = local.update_title("headline", revision=revision, text="New title", duration=0.3)
        self.assertFalse(local.preview(0, 0.5)["cached"])
        local.restore(revision, revision=changed.revision)
        restored = local.preview(0, 0.5)
        self.assertTrue(restored["cached"])
        self.assertEqual(restored["outputs"], first["outputs"])
