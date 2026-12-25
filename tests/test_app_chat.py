"""What the desktop app lets an assistant run without asking."""
import json
import shutil
import subprocess
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SHELL = r'"C:\Program Files\PowerShell\7\pwsh.exe" -Command '
ALLOWED = [
    "./.venv/Scripts/python.exe -B shorty.py list --json",
    r"& '.\.venv\Scripts\python.exe' -B shorty.py clip show output/a/clips/a_001.mp4",
    r"C:\Shorty\.venv\Scripts\python.exe -B shorty.py campaign run plan.json",
    SHELL + "'./.venv/Scripts/python.exe -B shorty.py list --json'",
]
ASKED = [
    "./.venv/Scripts/python.exe -B shorty.py clean",
    "./.venv/Scripts/python.exe -B shorty.py list; Remove-Item output",
    "./.venv/Scripts/python.exe -B shorty.py list && del input",
    "./.venv/Scripts/python.exe -B shorty.py list $(whoami)",
    "./.venv/Scripts/python.exe -B shorty.py list\nRemove-Item output",
    "./.venv/Scripts/python.exe -c print(1)",
    r"C:\Autre\.venv\Scripts\python.exe -B shorty.py list",
    SHELL + "'./.venv/Scripts/python.exe -B shorty.py list | Set-Content C:/a.txt'",
    "Remove-Item output/a.mp4",
]


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class ChatRightsTests(unittest.TestCase):
    def decide(self, cases):
        code = (
            "globalThis.window = globalThis; globalThis.SHORTY = { maison: 'C:\\\\Shorty' };"
            "globalThis.__TAURI__ = { event: { listen() {} }, core: {} };"
            f"require('vm').runInThisContext(require('fs').readFileSync({json.dumps(str(ROOT / 'app/ui/ia.js'))}, 'utf8'));"
            f"console.log(JSON.stringify({json.dumps(cases)}.map(([c, d]) => commandeShorty(c, d))));"
        )
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(done.stdout)

    def test_only_a_plain_shorty_command_runs_without_asking(self):
        home = r"C:\Shorty"
        self.assertEqual(self.decide([[c, home] for c in ALLOWED]), [True] * len(ALLOWED))
        self.assertEqual(self.decide([[c, home] for c in ASKED]), [False] * len(ASKED))

    def test_the_same_command_from_another_folder_is_asked(self):
        self.assertEqual(self.decide([[ALLOWED[0], r"C:\Autre"], [ALLOWED[0], None]]), [False, False])


if __name__ == "__main__":
    unittest.main()
