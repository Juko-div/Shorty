"""MCP uses the same targeted project transactions as Python and the CLI."""

import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

from tools.engine.clipping import ExportSettings
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty_sdk import LocalProject


ROOT = Path(__file__).resolve().parents[1]


class ProjectEditProtocolTests(unittest.TestCase):
    def setUp(self):
        work = tempfile.TemporaryDirectory()
        self.addCleanup(work.cleanup)
        root = Path(work.name)
        source = root / "source.mkv"
        subprocess.run(
            [
                get_ffmpeg_exe(), "-nostdin", "-v", "error", "-f", "lavfi",
                "-i", "color=black:s=64x96:r=24:d=2", "-c:v", "ffv1", str(source),
            ],
            check=True, capture_output=True, timeout=30,
        )
        self.local = LocalProject(root / "clip.json")
        self.project = str(self.local.path)
        cut = self.local.from_source(
            source, 0, 2, output=ExportSettings(width=64, height=96, fps=24),
            words=[
                {"word": "Début", "start": 0.25, "end": 0.5},
                {"word": "Suite", "start": 1.25, "end": 1.5},
            ],
        )
        self.local.create(cut.with_title("title", "Brouillon", duration=0.5))

    def rpc(self, *requests):
        messages = [
            {"jsonrpc": "2.0", "id": index, "method": method, "params": params}
            for index, (method, params) in enumerate(requests, 1)
        ]
        result = subprocess.run(
            [sys.executable, "-B", "scripts/shorty3_mcp.py"],
            input="".join(json.dumps(message) + "\n" for message in messages),
            cwd=ROOT, check=True, capture_output=True, encoding="utf-8", timeout=45,
        )
        replies = [json.loads(line) for line in result.stdout.splitlines()]
        self.assertEqual([reply["id"] for reply in replies], list(range(1, len(requests) + 1)))
        self.assertTrue(all("result" in reply for reply in replies), replies)
        return [reply["result"] for reply in replies]

    def edit(self, name, **args):
        return "tools/call", {"name": name, "arguments": {"project": self.project, **args}}

    def cli(self, *args):
        result = subprocess.run(
            [sys.executable, "-B", "-X", "utf8", "shorty.py", "project", *args],
            cwd=ROOT, check=True, capture_output=True, encoding="utf-8", timeout=45,
        )
        return json.loads(result.stdout)

    def payload(self, response, *, failed=False):
        self.assertEqual(response["isError"], failed, response)
        self.assertLess(len(json.dumps(response, ensure_ascii=False).encode("utf-8")), 4096)
        return json.loads(response["content"][0]["text"])

    def test_targeted_edits_across_mcp_sdk_cli(self):
        initial = self.local.open().to_document()
        tool_list, generated, first, second, corrected, styled, hidden = self.rpc(
            ("tools/list", {}),
            self.edit("subtitles-generate", revision=0),
            self.edit("subtitles-list", limit=1),
            self.edit("subtitles-list", limit=1, offset=1),
            self.edit("subtitles-edit", revision=1, target="sub-1", text="Début corrigé", end=0.75),
            self.edit("subtitles-style", revision=2, position="center", animation="fade", color="#ABCDEF"),
            self.edit("subtitles-hide", revision=3),
        )
        schemas = {tool["name"]: tool["inputSchema"] for tool in tool_list["tools"]}
        old = {"inspect", "set-text", "story", "capabilities", "create", "open", "validate", "words",
               "history", "render", "preview", "apply", "restore", "start", "status", "cancel", "resume", "review"}
        self.assertTrue(old <= schemas.keys())
        self.assertEqual(set(schemas["subtitles-edit"]["required"]), {"project", "revision", "target"})
        self.assertEqual(schemas["subtitles-edit"]["properties"]["start"]["type"], "number")
        self.assertFalse(schemas["subtitles-edit"]["additionalProperties"])
        self.assertNotIn("cues", schemas["subtitles-generate"]["properties"])
        self.assertEqual([self.payload(r)["revision"] for r in [generated, corrected, styled, hidden]], [1, 2, 3, 4])
        original = self.payload(first)
        self.assertEqual((original["items"][0]["text"], original["next_offset"]), ("Début", 1))
        second_page = self.payload(second)
        self.assertEqual((second_page["items"][0]["text"], second_page["next_offset"]), ("Suite", None))
        saved = self.local.list_subtitles()
        self.assertFalse(saved["style"]["enabled"])
        self.assertEqual((saved["items"][0]["text"], saved["items"][0]["end"]), ("Début corrigé", 0.75))
        self.assertEqual(saved["style"]["position"], "center")
        self.assertEqual(saved["style"]["animation"], "fade")
        self.assertEqual(saved, self.cli("subtitles", "list", self.project))

        shown, title, restored, plan = self.rpc(
            self.edit("subtitles-show", revision=4),
            self.edit("update-title", revision=5, target="title", text="Enregistré", duration=1),
            self.edit("subtitles-restore", revision=6, version=1),
            self.edit("set-text", revision=7, target="title", text="Simulation", dry_run=True),
        )
        self.assertEqual([self.payload(r)["revision"] for r in [shown, title, restored]], [5, 6, 7])
        self.assertEqual(self.payload(plan)["state"], "planned")
        current = self.local.open().to_document()
        self.assertEqual(current["tracks"][0], initial["tracks"][0])
        self.assertEqual(current["tracks"][1]["items"][0]["text"], "Enregistré")
        self.assertEqual(current["tracks"][1]["items"][0]["duration"], 1)
        self.assertEqual(self.local.list_subtitles(limit=1)["items"], original["items"])
        self.assertEqual(self.local.list_subtitles()["style"], original["style"])
        self.assertEqual(self.cli("history", self.project)["versions"], list(range(7)))

    def test_malformed_and_stale_requests_are_side_effect_free(self):
        self.local.generate_subtitles(revision=0)
        path = self.local.path
        history = path.with_name("clip.history")
        before = path.read_bytes()
        snapshots = {entry.name: entry.read_bytes() for entry in history.iterdir()}
        responses = self.rpc(
            self.edit("subtitles-edit", revision=0, target="sub-1", text="Stale"),
            self.edit("subtitles-edit", revision=1, target="sub-1", end="0.75"),
            self.edit("subtitles-style", revision=1, size=True),
            self.edit("subtitles-show", revision=1, cues="replacement.json"),
            self.edit("subtitles-list", offset=-1),
            self.edit("subtitles-restore", revision=1, version=True),
            self.edit("update-title", revision=1, target="title"),
            self.edit("update-title", revision=True, target="title", text="Wrong revision type"),
            ("tools/call", {"name": "subtitles-list", "arguments": ["clip.json"]}),
            self.edit("update-title", revision=1, target="title", duration=float("nan")),
            self.edit("update-title", revision=1, target="title", duration=float("inf")),
            self.edit("subtitles-edit", revision=1, target="sub-1", end=float("-inf")),
        )
        errors = [self.payload(response, failed=True)["error"] for response in responses]
        self.assertIn("REVISION_CONFLICT", errors[0])
        self.assertIn("end must be of type number", errors[1])
        self.assertIn("size must be of type integer", errors[2])
        self.assertIn("Unknown arguments: cues", errors[3])
        self.assertIn("Invalid subtitle offset", errors[4])
        self.assertIn("version must be of type integer", errors[5])
        self.assertIn("Specify at least one title field", errors[6])
        self.assertIn("revision must be of type integer", errors[7])
        self.assertIn("Expected an arguments object", errors[8])
        self.assertEqual(errors[9:], ["duration must be finite", "duration must be finite", "end must be finite"])
        self.assertEqual(self.local.update_title("title", revision=1).revision, 1)
        self.assertEqual(path.read_bytes(), before)
        self.assertEqual({entry.name: entry.read_bytes() for entry in history.iterdir()}, snapshots)
