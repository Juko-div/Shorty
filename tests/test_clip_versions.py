"""Real renders: a clip is corrected from what was kept beside it, and the old clip stays."""
import contextlib
import io
import json
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

from tests.test_recut_render import make_source
from tools import cutter, shorty3_mcp
from tools.clip_files import prepare
from tools.commands import clip as clips
from tools.ffmpeg import get_ffmpeg_exe
from tools.manifest import compute_file_digest, get_manifest_path, get_montage_path, load_montage

DETECTORS = ("tools.reframer.detect_camera_cuts_and_crops", "tools.reframer.detect_speaker_positions",
             "tools.reframer.analyze_hybrid_segments", "tools.subtitles_detector.detect_caption_intervals",
             "tools.podcast.plan_podcast")


def decoded(path):
    with av.open(str(path)) as video:
        pictures = [frame.to_ndarray(format="gray") for frame in video.decode(video=0)]
    with av.open(str(path)) as video:
        sound = np.concatenate([frame.to_ndarray() for frame in video.decode(audio=0)], axis=1)
    return np.stack(pictures), sound


def before_encoding(path):
    """Pictures that the encoder receives, without the noise of the compression."""
    with tempfile.TemporaryDirectory() as folder:
        montage, _ = prepare(load_montage(path)[0], Path(folder), "raw")
        graph = montage.graph()
        graph.picture(f"{graph.video}format=gray", "v")
        found = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-ss", str(montage.start), "-t", str(montage.duration), *graph.inputs,
                                "-filter_complex", graph.text, "-map", graph.video, "-f", "rawvideo", "-", "-map", graph.audio,
                                "-f", "null", "-"], capture_output=True, check=True, stdin=subprocess.DEVNULL)
    return np.frombuffer(found.stdout, np.uint8).reshape(-1, 1920, 1080)


class ClipVersions(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.first = Path(folder.name).resolve() / "first"
        cls.first.mkdir()
        make_source(cls.first)
        with contextlib.redirect_stdout(io.StringIO()):
            cutter.cut_and_reframe(cls.first / "source.mp4", 2.0, 5.0, mode="full", snap_boundaries=False, hook_title="Old title",
                                   transcript_path=cls.first / "words.json", output_path=cls.first / "clips" / "one.mp4",
                                   encoder="cpu", sub_template="simple", bleep=True, bleep_sound="beep", loudnorm=False)

    def setUp(self):
        self.clip = self.first / "clips" / "one.mp4"
        self.before = compute_file_digest(self.clip)
        self.addCleanup(shutil.rmtree, self.clip.parent / "corrections", True)

    def answer(self, action, *args, **options):
        with contextlib.redirect_stderr(io.StringIO()):
            return clips.answer(action, *args, **options)

    def code(self, action, *args):
        data, failed = self.answer(action, *args)
        self.assertTrue(failed, data)
        return data["error"]["code"]

    def test_title_corrected_without_any_detector(self):
        with contextlib.ExitStack() as stack:
            for name in DETECTORS:
                stack.enter_context(patch(name, side_effect=AssertionError(name)))
            data, failed = self.answer(clips.edit, self.clip, [{"action": "set-title", "text": "A better one"}])
        self.assertFalse(failed, data)
        new = Path(data["clip"])
        self.assertEqual((new.name, new.parent.name), ("one_v2.mp4", "corrections"))
        self.assertEqual(compute_file_digest(self.clip), self.before)
        (old, voice), (seen, heard) = decoded(self.clip), decoded(new)
        np.testing.assert_array_equal(voice, heard)
        self.assertEqual(old.shape, seen.shape)
        changed = np.flatnonzero((before_encoding(self.clip) != before_encoding(new)).any(axis=(0, 2)))
        self.assertTrue(200 < changed.min() and changed.max() < 350, changed)
        self.assertLess(np.abs(old[:, 350:].astype(int) - seen[:, 350:]).mean(), 0.1)
        manifest = json.loads(get_manifest_path(new).read_text(encoding="utf-8"))
        self.assertEqual((manifest["clip"]["hook_title"], manifest["metadata"]["corrects"]), ("A better one", "one.mp4"))
        # A corrected clip can be corrected again, in the same series.
        again, failed = self.answer(clips.edit, new, [{"action": "remove-effect", "effect": "audio.bleep"}])
        self.assertFalse(failed, again)
        self.assertEqual(Path(again["clip"]).name, "one_v3.mp4")
        self.assertGreater(np.abs(decoded(again["clip"])[1] - voice).max(), 0.05)
        shown, _ = self.answer(clips.show, self.clip)
        self.assertEqual([Path(path).name for path in shown["versions"]], ["one_v2.mp4", "one_v3.mp4"])
        self.assertEqual((shown["title"], self.answer(clips.show, new)[0]["title"]), ("Old title", "A better one"))

    def test_the_caption_to_publish_follows_the_clip(self):
        manifest = get_manifest_path(self.clip)
        manifest.write_text(json.dumps({"metadata": {"slug": "one", "index": 1, "title": "Old title", "preparation_hash": "0",
                                                     "caption": "Old title #tag"}}), encoding="utf-8")
        self.addCleanup(manifest.unlink)
        for _ in range(2):
            data, failed = self.answer(clips.edit, self.clip, [{"action": "set-title", "text": "A better one"}])
            self.assertFalse(failed, data)
            self.assertIn("old title", data["warnings"][0])
        listed = json.loads((Path(data["clip"]).parent / ".manifests" / "captions_ready_to_post.json").read_text(encoding="utf-8"))
        self.assertEqual([(item["slug"], item["title"], item["caption"]) for item in listed],
                         [("one_v2", "A better one", "Old title #tag"), ("one_v3", "A better one", "Old title #tag")])
        self.assertNotIn("preparation_hash", json.loads(get_manifest_path(data["clip"]).read_text(encoding="utf-8"))["metadata"])

    def test_a_problem_with_the_caption_keeps_the_clip(self):
        manifest = get_manifest_path(self.clip)
        manifest.write_text(json.dumps({"metadata": {"title": "Old title", "caption": "#tag"}}), encoding="utf-8")
        self.addCleanup(manifest.unlink)
        listed = self.clip.parent / "corrections" / ".manifests" / "captions_ready_to_post.json"
        listed.parent.mkdir(parents=True)
        listed.write_text("{", encoding="utf-8")
        data, failed = self.answer(clips.edit, self.clip, [{"action": "set-title", "text": "New"}])
        self.assertFalse(failed, data)
        self.assertTrue(Path(data["clip"]).is_file() and data["warnings"])

    def test_command_and_mcp_give_the_same_answer(self):
        from tools.cli import build_parser

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            args = build_parser().parse_args(["clip", "show", str(self.clip)])
            args.func(args)
        shown = json.loads(output.getvalue())
        self.assertEqual(json.loads(shorty3_mcp.call("clip-show", {"clip": str(self.clip)})["content"][0]["text"]), shown)
        self.assertIn(["w1", "shit", 3.0, 3.4, True], shown["words"]["rows"])

    def test_preview_shows_what_will_be_rendered(self):
        edits = [{"action": "set-title", "text": "A better one"}, {"action": "set-word", "word": "w1", "text": "ship"}]
        data, failed = self.answer(clips.preview, self.clip, edits)
        self.assertFalse(failed, data)
        self.assertEqual((data["moments"], len(data["files"])), ([1.0, 1.2], 2))
        new, _ = self.answer(clips.edit, self.clip, edits)
        from PIL import Image

        for file, moment in zip(data["files"], data["moments"]):
            picture = np.asarray(Image.open(file).convert("L"), int)
            rendered = decoded(new["clip"])[0][round(moment * 30)]
            small = np.asarray(Image.fromarray(rendered).resize(picture.shape[::-1], Image.Resampling.BICUBIC), int)
            self.assertLess(np.abs(small - picture).mean(), 2)
        chosen, failed = self.answer(clips.preview, self.clip, None, at=[2.0, 0.5])
        self.assertEqual((failed, chosen["moments"], len(chosen["files"])), (False, [0.5, 2.0], 2))
        shutil.rmtree(Path(chosen["files"][0]).parent)
        excerpt, failed = self.answer(clips.preview, self.clip, None, 1.0, 1.0)
        self.assertFalse(failed, excerpt)
        pictures, sound = decoded(excerpt["files"][0])
        self.assertEqual(pictures.shape, (30, 960, 540))
        self.assertGreater(np.abs(sound).max(), 0.05)
        for folder in {Path(data["files"][0]).parent, Path(excerpt["files"][0]).parent}:
            shutil.rmtree(folder)

    def test_refusals(self):
        title = [{"action": "set-title", "text": "New"}]
        self.assertEqual(self.code(clips.edit, self.first / "absent.mp4", title), "no_clip")
        self.assertEqual(self.code(clips.edit, self.clip, [{"action": "set-title"}]), "invalid_edit")
        logo = [{"action": "add-effect", "effect": {"type": "overlay.logo", "file": "absent.png"}}]
        self.assertEqual(self.code(clips.edit, self.clip, logo), "missing_file")
        self.assertEqual(self.code(clips.preview, self.clip, None, 9.0, 1.0), "invalid_cut")
        for at in ([], [9.0], ["1"], 1):
            self.assertEqual(self.code(clips.preview, self.clip, None, None, None, at), "invalid_cut")
        montage = get_montage_path(self.clip)
        kept = montage.read_bytes()
        for text in (None, "{", json.dumps({**json.loads(kept), "clip": {"sha256": "0"}})):
            with self.subTest(text=text and text[:20]):
                montage.unlink() if text is None else montage.write_text(text, encoding="utf-8")
                self.assertEqual(self.code(clips.show, self.clip), "no_montage")
                montage.write_bytes(kept)
        source = self.first / "source.mp4"
        content = source.read_bytes()
        try:
            source.write_bytes(content + b"0")
            self.assertEqual(self.code(clips.edit, self.clip, title), "source_changed")
            source.unlink()
            self.assertEqual(self.code(clips.edit, self.clip, title), "source_missing")
        finally:
            source.write_bytes(content)
        self.assertEqual(list(self.clip.parent.rglob("*_v*")), [])

    def test_the_content_of_a_table_counts_in_the_version(self):
        from tests.test_sfx_color import cube

        found = set()
        for line in ("{r} {g} {b}", "{b} {g} {r}"):
            table = cube(self.first / "film.cube", line)
            data, failed = self.answer(clips.edit, self.clip, [{"action": "add-effect", "effect": {"type": "image.lut", "file": str(table)}}])
            self.assertFalse(failed, data)
            found.add(json.loads(get_manifest_path(data["clip"]).read_text(encoding="utf-8"))["identity_hash"])
        self.assertEqual(len(found), 2)

    def test_a_failed_render_leaves_nothing(self):
        with patch("tools.render._encode", side_effect=RuntimeError("full disk")):
            self.assertEqual(self.code(clips.edit, self.clip, [{"action": "set-title", "text": "New"}]), "render_failed")
        self.assertEqual([path for path in (self.clip.parent / "corrections").rglob("*") if path.is_file()], [])
        self.assertEqual(compute_file_digest(self.clip), self.before)

    def test_two_corrections_never_take_the_same_name(self):
        first, claim = clips._next_version(self.clip)
        second, other = clips._next_version(self.clip)
        self.assertNotEqual(first, second)
        claim.unlink(), other.unlink()


if __name__ == "__main__":
    unittest.main()
