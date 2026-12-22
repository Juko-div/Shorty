import contextlib
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from tools import manifest, shorty3, shorty3_mcp
from tools.engine.clipping import MediaAsset
from tools.engine.project import Project
from tools.shorty_sdk import LocalProject


class ProjectEditTests(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        path = Path(root.name)
        self.source = path / "original.mp4"
        self.source.write_bytes(b"Fixed source used to test the real SHA check")
        self.path = path / "project.json"
        self.history = path / "project.history"
        self.local = LocalProject(self.path)
        asset = MediaAsset(str(self.source), shorty3.sha256(self.source), False)
        project = Project.from_clip(asset.extract(0, 5))
        project = project.with_title("title", "Avant").with_subtitles([
            {"id": "cue", "start": 0, "end": 2, "text": "Avant"}
        ])
        project = project.with_framing("cut", {
            "version": 1, "layouts": [[0, "duo"]], "overrides": {},
            "tracks": {"left": [[0, 0.2, 0.3]], "right": [[0, 0.8, 0.3]]},
        })
        self.before = project.to_document()
        shorty3.save(self.path, self.before)
        container = SimpleNamespace(duration=6_000_000, streams=[SimpleNamespace(type="video")])
        self.probe = MagicMock()
        self.probe.return_value.__enter__.return_value = container
        module = patch.dict(sys.modules, {"av": SimpleNamespace(open=self.probe, time_base=1_000_000)})
        module.start()
        self.addCleanup(module.stop)
        self.edits = [
            {"op": "update-title", "target": "title", "text": "Après", "duration": 2},
            {"op": "subtitles-edit", "target": "cue", "text": "Corrigé"},
            {"op": "subtitles-style", "position": "top"},
            {"op": "framing-layout", "mode": "left", "start": 1, "end": 2},
            {"op": "framing-lock", "subject": "right", "x": 0.7, "y": 0.4},
        ]

    def test_one_media_validation_and_restore(self):
        with patch.object(manifest, "get_cached_file_digest", wraps=manifest.get_cached_file_digest) as digest:
            result = self.local.edit(self.edits, revision=0)
        digest.assert_called_once_with(self.source.resolve())
        self.probe.assert_called_once()
        self.assertEqual((result["revision"], result["changed"], result["edit_count"]), (1, True, 5))
        self.assertEqual(result["diff"], {
            "changed": True, "video": [0, 5], "audio": False,
            "analysis": False, "full_encode_on_export": True,
        })
        self.assertEqual([p.name for p in self.history.iterdir()], ["00000000.json"])
        self.assertEqual(shorty3.load(self.history / "00000000.json"), self.before)
        self.assertEqual(self.local.inspect(0, 3)["items"][1]["text"], "Après")
        self.assertEqual(self.local.list_subtitles()["items"][0]["text"], "Corrigé")
        self.assertEqual(self.local.list_subtitles()["style"]["position"], "top")
        framing = self.local.framing()["framing"]
        self.assertEqual(framing["points"], {"left": 1, "right": 1})
        self.assertEqual(framing["layouts"], [[0, "duo"], [1, "left"], [2, "duo"]])
        self.assertEqual(framing["overrides"]["right"], [[0, 5, 0.7, 0.4]])
        restored = self.local.restore(0, revision=1).to_document()
        self.assertEqual(restored["revision"], 2)
        self.assertEqual(restored["tracks"], self.before["tracks"])
        self.assertEqual(restored["media"], self.before["media"])

    def test_dry_run_noop_and_invalid_batches_leave_files_untouched(self):
        original = self.path.read_bytes()
        expected = self.local.edit(self.edits, revision=0, dry_run=True)
        self.assertEqual((expected["state"], expected["changed"], expected["revision"]), ("planned", True, 0))
        no_op = self.local.edit([
            {"op": "set-text", "target": "title", "text": "Intermédiaire"},
            {"op": "set-text", "target": "title", "text": "Avant"},
        ], revision=0)
        self.assertFalse(no_op["changed"])
        self.assertEqual(no_op["diff"]["video"], [])
        self.assertFalse(no_op["diff"]["full_encode_on_export"])
        self.assertFalse(self.local.edit([{"op": "subtitles-generate"}], revision=0)["changed"])
        for invalid in (
            {"op": "framing-lock", "subject": "right", "x": 1.5, "y": 0},
            {"op": "subtitles-edit", "target": "cue", "start": 3},
            {"op": "update-title", "target": "title", "duration": True},
            {"op": "framing-track", "target": "cut"},
            {"op": "set-text", "target": "title", "text": "x", "path": "/tracks/0"},
        ):
            with self.subTest(invalid=invalid), self.assertRaisesRegex(ValueError, "Edit 6:"):
                self.local.edit([*self.edits, invalid], revision=0)
        for invalid in ([], self.edits * 7, {"ops": self.edits}):
            with self.assertRaises(ValueError):
                self.local.edit(invalid, revision=0)
        with self.assertRaisesRegex(ValueError, "REVISION_CONFLICT"):
            self.local.edit(self.edits, revision=1)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertFalse(self.history.exists())
        self.probe.assert_not_called()

    def test_dry_run_attention_range_covers_old_and_new_intervals(self):
        for edit, expected in (
            ({"op": "update-title", "target": "title", "duration": 1}, [0, 3]),
            ({"op": "subtitles-edit", "target": "cue", "start": 3, "end": 4}, [0, 4]),
            ({"op": "subtitles-style", "position": "top"}, [0, 2]),
            ({"op": "framing-layout", "mode": "right", "start": 3, "end": 4}, [0, 5]),
        ):
            with self.subTest(edit=edit):
                result = self.local.edit([edit], revision=0, dry_run=True)
                self.assertEqual(result["diff"]["video"], expected)
                self.assertEqual(result["revision"], 0)
        self.assertFalse(self.history.exists())

    def test_dry_run_validates_candidate_structure_without_probing_media(self):
        malformed = self.local.load()
        malformed["output"]["width"] = 1
        shorty3.save(self.path, malformed)
        original = self.path.read_bytes()
        with self.assertRaises(ValueError):
            self.local.edit(self.edits, revision=0, dry_run=True)
        self.assertEqual(self.path.read_bytes(), original)
        self.assertFalse(self.history.exists())
        self.probe.assert_not_called()

    def test_revision_rechecked_inside_writer_and_media_failure_is_atomic(self):
        commit = self.local.commit

        def concurrent_commit(candidate, expected, summary):
            LocalProject(self.path).set_text("title", "Concurrent", revision=expected)
            return commit(candidate, expected, summary)

        with patch.object(self.local, "commit", side_effect=concurrent_commit):
            with self.assertRaisesRegex(ValueError, "Conflit"):
                self.local.edit(self.edits, revision=0)
        latest = self.path.read_bytes()
        self.source.write_bytes(b"Changed source")
        with self.assertRaisesRegex(ValueError, "Empreinte"):
            self.local.edit(self.edits, revision=1)
        self.assertEqual(self.path.read_bytes(), latest)
        self.assertEqual([p.name for p in self.history.iterdir()], ["00000000.json"])
        self.assertFalse(self.path.with_suffix(".json.lock").exists())

    def test_json_cli_sdk_mcp_agree_and_tools_discover_schema(self):
        edits_path = self.path.with_name("edits.json")
        shorty3.save(edits_path, self.edits)
        sdk = self.local.edit(shorty3.load(edits_path), revision=0, dry_run=True)
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = shorty3.main([
                "edit", str(self.path), "--edits", str(edits_path), "--revision", "0", "--dry-run",
            ])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue()), sdk)
        args = {"project": str(self.path), "revision": 0, "edits": self.edits, "dry_run": True}
        mcp = shorty3_mcp.call("edit", args)
        self.assertFalse(mcp["isError"])
        self.assertEqual(json.loads(mcp["content"][0]["text"]), sdk)
        schema = next(tool["inputSchema"] for tool in shorty3_mcp.tools_list() if tool["name"] == "edit")
        self.assertEqual(schema["properties"]["edits"]["maxItems"], 32)
        self.assertTrue(shorty3_mcp.call("edit", dict(args, dry_run="true"))["isError"])
