import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools import shorty3, shorty3_mcp
from tools.shorty_sdk import LocalProject


class ProjectBleepTests(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "project.json"
        source_words = [
            {"word": "fuck", "start": 4.7, "end": 5.1},
            {"word": "shit", "start": 5.2, "end": 5.5},
            {"word": "hello", "start": 5.5, "end": 6},
            {"word": "fuck", "start": 6, "end": 6.5},
            {"word": "bite", "start": 6.5, "end": 6.75},
        ]
        self.document = {
            "schema": "shorty.project/v1", "revision": 7,
            "output": {"width": 1080, "height": 1920, "fps": 30},
            "media": [{"id": "source", "path": "missing-source.mp4"}],
            "tracks": [
                {"items": [
                    {"id": "cut", "type": "video", "media": "source", "start": 10,
                     "source_start": 5, "duration": 4, "words": source_words},
                    {"id": "audio", "type": "audio", "media": "source", "start": 10.3,
                     "source_start": 1, "duration": 1.5},
                ]},
                {"type": "subtitles", "items": [
                    {"id": "correction", "type": "subtitle", "start": 10.25, "duration": .25,
                     "text": "polite correction"},
                    {"id": "added", "type": "subtitle", "start": 12, "duration": .25,
                     "text": "fuck"},
                ]},
            ],
        }
        self.write()
        self.local = LocalProject(self.path)
        for target in ("av.open", "tools.ffmpeg.get_video_metadata", "tools.shorty3.render",
                       "tools.shorty3.save", "tools.shorty_sdk.LocalProject.commit"):
            guard = patch(target, side_effect=AssertionError("Unexpected call to " + target))
            guard.start()
            self.addCleanup(guard.stop)

    def write(self):
        self.path.write_text(json.dumps(self.document), encoding="utf-8")

    def test_window_uses_absolute_project_seconds_and_half_open_boundaries(self):
        data = self.local.bleep(10.1, .9)
        self.assertEqual(data["revision"], 7)
        self.assertEqual(data["word_count"], 2)
        self.assertEqual(data["coverage"], "partial")
        self.assertEqual(data["media_items_without_words"], 1)
        self.assertEqual(data["occurrences"], [{"word": "shit", "start": 10.2, "end": 10.5}])
        self.assertEqual(data["scope"], "transcript_words_only")
        self.assertEqual(data["outputs"], [])
        self.assertEqual(self.local.bleep(9.9, .15)["occurrences"],
                         [{"word": "fuck", "start": 10, "end": 10.1}])
        self.assertEqual(self.local.bleep(10.3, .1)["occurrences"], data["occurrences"])
        self.assertNotIn("words", data)

    def test_no_words_differs_from_no_detection_and_ignores_corrected_subtitles(self):
        clean_words = self.local.bleep(10.5, .5)
        no_words = self.local.bleep(12, .5)
        self.assertEqual(clean_words["total_profanities"], no_words["total_profanities"])
        self.assertEqual(clean_words["word_count"], 1)
        self.assertEqual(no_words["word_count"], 0)
        self.assertEqual(no_words["coverage"], "no_words")
        self.assertEqual(no_words["media_items_without_words"], 1)
        self.assertIn("Aucun son", no_words["limitations"])
        self.document["tracks"][0]["items"][0].pop("words")
        self.write()
        self.assertEqual(self.local.bleep(10, 1)["coverage"], "no_words")

    def test_exact_audio_mirror_can_share_the_video_transcript(self):
        video, audio = self.document["tracks"][0]["items"]
        for key in ("start", "source_start", "duration"):
            audio[key] = video[key]
        self.write()
        result = self.local.bleep(10, 1)
        self.assertEqual(result["coverage"], "words_available")
        self.assertEqual(result["media_items_without_words"], 0)
        self.assertEqual(result["word_count"], 3)
        audio["media"] = "another-source"
        self.write()
        self.assertEqual(self.local.bleep(10, 1)["coverage"], "partial")
        audio["media"] = video["media"]
        audio["source_start"] += .1
        self.write()
        self.assertEqual(self.local.bleep(10, 1)["coverage"], "partial")

    def test_exact_end_remains_exclusive_after_mapping_large_source_offsets(self):
        cut = self.document["tracks"][0]["items"][0]
        cut.update(start=0, source_start=284.18, words=[
            {"word": "shit", "start": 286.02, "end": 286.26},
        ])
        self.write()
        self.assertEqual(self.local.bleep(0, 1.84)["occurrences"], [])
        self.assertEqual(self.local.bleep(1.84, .5)["occurrences"],
                         [{"word": "shit", "start": 1.84, "end": 2.08}])

    def test_cli_sdk_and_mcp_share_language_filter_and_pagination(self):
        before = self.path.read_bytes()
        args = dict(start=10, duration=2, limit=1, offset=1, lang="en")
        via_sdk = self.local.bleep(**args)
        self.assertEqual(via_sdk["lang"], "en")
        self.assertEqual(via_sdk["total_profanities"], 3)
        self.assertEqual(via_sdk["next_offset"], 2)
        self.assertEqual(via_sdk["occurrences"], [{"word": "shit", "start": 10.2, "end": 10.5}])
        self.assertEqual(self.local.bleep(10, 2, lang="fr")["total_profanities"], 4)
        self.assertIsNone(self.local.bleep(10, 2, limit=1, offset=2, lang="en")["next_offset"])
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = shorty3.main([
                "bleep", str(self.path), "--start", "10", "--duration", "2",
                "--offset", "1", "--limit", "1", "--lang", "en",
            ])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue()), via_sdk)
        result = shorty3_mcp.call("bleep", dict(args, project=str(self.path)))
        self.assertFalse(result["isError"])
        self.assertEqual(json.loads(result["content"][0]["text"]), via_sdk)
        self.assertEqual(self.path.read_bytes(), before)
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_limited_inputs_and_tool_discovery(self):
        for params in (
            {"start": -1}, {"start": float("inf")}, {"duration": 30.1}, {"duration": True},
            {"duration": 0}, {"offset": -1}, {"limit": 21}, {"limit": True}, {"lang": "de"},
        ):
            with self.subTest(params=params):
                args = dict(start=10, duration=1) | params
                with self.assertRaises(ValueError):
                    self.local.bleep(**args)
                result = shorty3_mcp.call("bleep", dict(args, project=str(self.path)))
                self.assertTrue(result["isError"])
        tool = next(tool for tool in shorty3_mcp.tools_list() if tool["name"] == "bleep")
        self.assertEqual(tool["inputSchema"]["properties"]["limit"]["maximum"], 20)
        self.assertEqual(tool["inputSchema"]["properties"]["lang"]["enum"], ["fr", "en", "es"])
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            self.assertEqual(shorty3.main(["capabilities"]), 0)
        self.assertIn("bleep", json.loads(stdout.getvalue())["operations"])
