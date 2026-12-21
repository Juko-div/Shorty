import json
import tempfile
import unittest
from fractions import Fraction
from pathlib import Path

from tools import shorty3, shorty3_mcp
from tools.engine.timeline import Span
from tools.shorty_sdk import LocalProject


class ProjectTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.path = Path(root.name) / "project.json"
        self.doc = dict(schema=shorty3.SCHEMA, revision=0, media=[],
                        output=dict(width=320, height=180, fps=24),
                        tracks=[dict(items=[dict(type="text", start=0, duration=2,
                                                 text="Été", color="white")])])
        shorty3.save(self.path, self.doc)
        self.local = LocalProject(self.path)

    def test_times_and_pages(self):
        self.assertEqual(Span(0, Fraction(70, 24)).samples(), (0, 140000))
        self.doc["tracks"][0]["items"] *= 13
        shorty3.save(self.path, self.doc)
        self.assertEqual(self.local.inspect(0, 1)["next_offset"], 12)
        self.assertEqual(self.local.inspect(0, 1, 12)["items"][0]["target"], "@0.12")
        self.assertEqual(self.local.inspect(2, 1)["items"], [])

    def test_patch_and_history(self):
        args = dict(project=str(self.path), target="@0.0", text="Après", revision=0)
        result = shorty3_mcp.call("set-text", dict(args, dry_run=True))
        self.assertFalse(result["isError"])
        self.assertEqual(self.local.load(), self.doc)
        self.assertFalse(shorty3_mcp.call("set-text", args)["isError"])
        self.assertTrue(shorty3_mcp.call("set-text", args)["isError"])
        self.assertEqual(shorty3.load(self.path.parent / "project.history/00000000.json"), self.doc)
        self.assertEqual(self.local.load()["revision"], 1)
        self.assertEqual(self.local.inspect(0, 1)["items"][0]["text"], "Après")
        self.assertEqual(self.local.set_text("@0.0", "Après", 1)["revision"], 1)
        with self.assertRaises(ValueError):
            self.local.set_text("missing", "X", 1)
