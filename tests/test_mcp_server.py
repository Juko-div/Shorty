"""The MCP server as a program talks to it, and the refusal to send words outside."""
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]


class Server(unittest.TestCase):
    def ask(self, *lines):
        """Start the server from another folder, as an assistant does."""
        text = "\n".join(line if isinstance(line, str) else json.dumps(line, ensure_ascii=False) for line in lines) + "\n"
        with tempfile.TemporaryDirectory() as folder:
            done = subprocess.run([sys.executable, "-B", str(ROOT / "scripts" / "shorty_mcp.py")], input=text.encode("utf-8"),
                                  capture_output=True, cwd=folder, timeout=60)
        self.assertEqual(done.returncode, 0, done.stderr[-1000:])
        return [json.loads(line) for line in done.stdout.decode("utf-8").splitlines()]

    def test_it_lists_its_tools_and_survives_wrong_requests(self):
        def request(number, method, **params):
            return {"jsonrpc": "2.0", "id": number, "method": method, "params": params}

        found = self.ask(request(1, "initialize"), "{", request(2, "nothing"), request(3, "tools/call", name="absent", arguments={}),
                         {"jsonrpc": "2.0", "method": "notifications/initialized"},
                         request(4, "tools/call", name="clip-show", arguments={"clip": "Été à Paris.mp4"}), request(5, "tools/list"))
        self.assertEqual([item["id"] for item in found], [1, None, 2, 3, 4, 5])
        self.assertEqual([("error" in item) for item in found], [False, True, True, True, False, False])
        answer = json.loads(found[4]["result"]["content"][0]["text"])["error"]
        self.assertEqual(answer["code"], "no_clip")
        self.assertIn("Été à Paris", answer["clip"])
        self.assertEqual({tool["name"] for tool in found[5]["result"]["tools"]},
                         {"effects", "sounds", "clip-show", "clip-preview", "clip-edit"})


class Cloud(unittest.TestCase):
    def test_a_key_alone_never_sends_a_transcript(self):
        from tools.transcriber import refine_transcript_with_gemini

        with (patch.dict(os.environ, {"GEMINI_API_KEY": "fake-key", "SHORTY_ALLOW_CLOUD": "0"}),
              self.assertRaisesRegex(RuntimeError, "désactivé")):
            refine_transcript_with_gemini({"segments": []})


if __name__ == "__main__":
    unittest.main()
