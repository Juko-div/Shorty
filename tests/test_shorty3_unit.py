import copy
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import shorty3


class ProjectTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)
        self.path = self.root / "project.json"
        self.project = {
            "schema": shorty3.SCHEMA,
            "revision": 0,
            "output": {"width": 320, "height": 180, "fps": 30},
            "media": [],
            "tracks": [
                {
                    "items": [
                        {"type": "shape", "start": 1, "duration": 3, "color": "blue"},
                        {"type": "text", "start": 2, "duration": 1, "text": "Été"},
                    ]
                }
            ],
        }
        shorty3.save(self.path, self.project)

    def tearDown(self):
        self.tmp.cleanup()

    def test_window_and_word_mapping(self):
        p = copy.deepcopy(self.project)
        p["tracks"].append(
            {
                "items": [
                    {
                        "type": "video",
                        "media": "x",
                        "start": 0,
                        "source_start": 10,
                        "duration": 3,
                        "words": [{"word": "fin", "start": 11.5, "end": 12.2}],
                    }
                ]
            }
        )
        segment = shorty3.window(p, 1, 2)
        item = segment["tracks"][1]["items"][0]
        self.assertEqual(item["source_start"], 11)
        self.assertEqual(item["duration"], 2)
        self.assertAlmostEqual(shorty3.words(segment)[0]["start"], 0.5)

    def test_revision_conflict_and_restore_snapshot(self):
        changed = copy.deepcopy(self.project)
        changed["tracks"][0]["items"][0]["color"] = "red"
        shorty3.apply(self.path, changed, 0, "couleur")
        with self.assertRaisesRegex(ValueError, "Conflit"):
            shorty3.apply(self.path, changed, 0, "conflit")
        previous = shorty3.load(self.root / "project.history" / "00000000.json")
        self.assertEqual(previous, self.project)
        restored = shorty3.apply(self.path, previous, 1, "restauration")
        self.assertEqual(restored["tracks"], self.project["tracks"])
        self.assertEqual(restored["revision"], 2)

    def test_invalid_project_and_missing_file(self):
        p = copy.deepcopy(self.project)
        p["tracks"][0]["items"].append(
            {"type": "video", "media": "missing", "start": 0, "duration": 2}
        )
        errors, _ = shorty3.validate(p, self.path)
        self.assertTrue(any("non référencé" in e for e in errors))
        p["schema"] = "future"
        errors, _ = shorty3.validate(p, self.path)
        self.assertTrue(any("Version" in e for e in errors))

    def test_cloud_refinement_denied_with_keys(self):
        from tools.transcriber import refine_transcript_with_gemini

        with (
            patch.dict(
                os.environ, {"GEMINI_API_KEY": "fake-key", "SHORTY_ALLOW_CLOUD": "0"}
            ),
            self.assertRaisesRegex(RuntimeError, "désactivé"),
        ):
            refine_transcript_with_gemini({"segments": []})

    def test_mcp_unicode(self):
        request = {
            "jsonrpc": "2.0",
            "id": 1,
            "method": "tools/call",
            "params": {"name": "open", "arguments": {"project": str(self.path)}},
        }
        result = subprocess.run(
            [sys.executable, "-B", "-m", "tools.shorty3_mcp"],
            input=(json.dumps(request, ensure_ascii=False) + "\n").encode("utf-8"),
            capture_output=True,
            check=True,
        )
        reply = json.loads(result.stdout.decode("utf-8"))
        data = json.loads(reply["result"]["content"][0]["text"])
        self.assertEqual(data["project_data"]["tracks"][0]["items"][1]["text"], "Été")


if __name__ == "__main__":
    unittest.main()
