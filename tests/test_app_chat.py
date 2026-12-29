"""What the desktop app lets an assistant run without asking."""
import argparse
import json
import re
import shutil
import subprocess
import unittest
from pathlib import Path

from tools.cli import build_parser

ROOT = Path(__file__).resolve().parent.parent
SHELL = r'"C:\Program Files\PowerShell\7\pwsh.exe" -Command '
ALLOWED = [
    "./.venv/Scripts/python.exe -B shorty.py list --json",
    r"& '.\.venv\Scripts\python.exe' -B shorty.py clip show output/a/clips/a_001.mp4",
    r"C:\Shorty\.venv\Scripts\python.exe -B shorty.py campaign run plan.json",
    SHELL + "'./.venv/Scripts/python.exe -B shorty.py list --json'",
    # Codex doubles the backslashes of the shell path.
    SHELL.replace("\\", "\\\\") + "'./.venv/Scripts/python.exe -B shorty.py list --json'",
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
    # A harmless ending must not hide what comes before it, nor who runs it.
    "Remove-Item output; pwsh -Command './.venv/Scripts/python.exe -B shorty.py list'",
    "curl x.test && bash -c './.venv/Scripts/python.exe -B shorty.py list'",
    r"C:\Shorty\temp\pwsh.exe -Command './.venv/Scripts/python.exe -B shorty.py list'",
    "pwsh -Command './.venv/Scripts/python.exe -B shorty.py list'",
    SHELL + "'Remove-Item output' './.venv/Scripts/python.exe -B shorty.py list'",
    "./.venv/Scripts/python.exe\n-B shorty.py list",
]
# These always need the person's agreement: they delete files, publish posts, or open the Content Rewards account.
AGREED = {"clean", "publish", "rewards"}
# Other ways to write « clean », and the same ones for « publish ».
CLEANS = ["clean", " clean", "clean --all", '"clean"', "'clean'", "cl''ean", 'cl""ean', "\u2018clean\u2019", "-- clean", "--version clean", "CLEAN", "clean-all"]
PUBLISHES = [c.replace("clean", "publish").replace("CLEAN", "PUBLISH").replace("cl", "pub").replace("ean", "lish") for c in CLEANS] + ["publish check plan.json", "publish send plan.json", "rewards", "rewards try"]


@unittest.skipUnless(shutil.which("node"), "Node.js is not installed")
class ChatRightsTests(unittest.TestCase):
    def decide(self, cases, call="commandeShorty(c, d)"):
        code = (
            "globalThis.window = globalThis; globalThis.SHORTY = { maison: 'C:\\\\Shorty' };"
            "globalThis.__TAURI__ = { event: { listen() {} }, core: {} };"
            f"for (const f of ['langue.js', 'ia.js']) require('vm').runInThisContext(require('fs').readFileSync({json.dumps(str(ROOT / 'app/ui') + '/')} + f, 'utf8'));"
            f"console.log(JSON.stringify({json.dumps(cases)}.map(([c, d]) => {call})));"
        )
        done = subprocess.run(["node", "-e", code], capture_output=True, text=True, encoding="utf-8", check=True)
        return json.loads(done.stdout)

    def test_only_a_plain_shorty_command_runs_without_asking(self):
        home = r"C:\Shorty"
        self.assertEqual(self.decide([[c, home] for c in ALLOWED]), [True] * len(ALLOWED))
        self.assertEqual(self.decide([[c, home] for c in ASKED]), [False] * len(ASKED))

    def test_deleting_and_publishing_are_asked_however_they_are_written(self):
        cases = [[f"./.venv/Scripts/python.exe -B shorty.py {c}", r"C:\Shorty"] for c in CLEANS + PUBLISHES]
        cases += [[f"{SHELL}'./.venv/Scripts/python.exe -B shorty.py {c}'", r"C:\Shorty"] for c in CLEANS + PUBLISHES if "'" not in c]
        self.assertEqual([c for (c, _), alone in zip(cases, self.decide(cases)) if alone], [])

    def test_every_other_command_of_shorty_runs_without_asking(self):
        commands = next(a for a in build_parser()._actions if isinstance(a, argparse._SubParsersAction)).choices
        cases = [[f"./.venv/Scripts/python.exe -B shorty.py {c}{end}", r"C:\Shorty"] for c in commands if c not in AGREED for end in ("", " x")]
        self.assertEqual([c for (c, _), alone in zip(cases, self.decide(cases)) if not alone], [])

    def test_claude_asks_too_in_each_way_it_can_run_shorty(self):
        rights = json.loads((ROOT / "app/src-tauri/src/droits.json").read_text(encoding="utf-8"))["permissions"]
        ways = [rule.removesuffix("*)") for rule in rights["allow"] if rule.endswith("shorty.py *)")]
        self.assertEqual(len(ways), 3)
        self.assertEqual(set(rights["ask"]), {f"{way}{command}*)" for way in ways for command in AGREED})

    def test_a_request_shows_the_whole_command(self):
        hidden = "Remove-Item output; pwsh -Command './.venv/Scripts/python.exe -B shorty.py list'"
        self.assertEqual(self.decide([[hidden, None]], "sansShell(c)"), [hidden])
        self.assertEqual(self.decide([[hidden, None]], "direCommande(c)"), ["Runs a command"])

    def test_no_file_of_the_app_takes_a_name_of_another(self):
        """They share their names: a `const` declared twice stops the whole second file from loading."""
        start = (ROOT / "app/ui/depart.js").read_text(encoding="utf-8")
        files = ["langue.js", "depart.js", *re.findall(r"script\('([^']+)'\)", start)]
        self.assertIn("posts.js", files)
        code = "\n;\n".join((ROOT / "app/ui" / file).read_text(encoding="utf-8") for file in files)
        done = subprocess.run(["node", "-e", "new (require('vm').Script)(require('fs').readFileSync(0, 'utf8'))"], input=code, capture_output=True, text=True, encoding="utf-8")
        self.assertEqual(done.returncode, 0, done.stderr[-600:])

    def test_every_text_of_the_app_has_its_french(self):
        found = set()
        for file in sorted((ROOT / "app/ui").glob("*.js")):
            code = "" if file.name == "langue.js" else file.read_text(encoding="utf-8")
            for call in re.findall(r"\bT\(((?:'[^']*'|[^'()]|\([^()]*\))*)\)", code):
                # A choice between two texts has both of them, before the values that fill the holes.
                found.update(re.findall(r"(?:^|[?:] )'([^']+)'", call.split(", {")[0]))
        page = (ROOT / "app/ui/index.html").read_text(encoding="utf-8")
        found.update(re.findall(r'(?:aria-label|title|placeholder|alt)="([^"]+)"', page))
        found.update(text.strip() for text in re.findall(r">([^<>]+)<", page))
        same = {"", "100", "Claude", "ChatGPT", "Shorty", "Ctrl N", "English", "Français"}
        french = self.decide([["", None]], "Object.keys(FRANCAIS)")[0]
        self.assertGreater(len(found), 150)
        self.assertEqual(sorted(found - set(french) - same), [])

    def test_a_problem_is_told_in_the_language_of_the_app(self):
        problem = "The Python engine does not start: access denied"
        self.assertEqual(self.decide([[problem, None]], "enClair(c)"), [problem])
        self.assertEqual(self.decide([[problem, None]], "(LANGUE = 'fr', enClair(c))"), ["Le moteur Python ne démarre pas : access denied"])

    def test_the_assistant_receives_the_path_of_each_piece(self):
        pieces = [{"nom": "A", "video": "output/a/clips/corrections/a_v2.mp4", "montage": True}, {"nom": "B", "video": "output/b.mp4", "montage": False},
                  {"nom": "S", "video": "input/s.mp4", "source": True}, {"nom": "brief.pdf", "chemin": "D:/brief.pdf"}, {"nom": "Pop", "ref": "son « pop »"}]
        self.assertEqual(self.decide([["Change le titre", pieces]], "rediger(c, d)"), ["\n\n".join((
            "Change le titre", "Clips de Shorty à reprendre :\n- output/a/clips/corrections/a_v2.mp4 (montage gardé)\n- output/b.mp4 (sans montage gardé)",
            "Vidéos sources :\n- input/s.mp4", "Fichiers joints :\n- D:/brief.pdf", "Choisi dans la bibliothèque de Shorty : son « pop »"))])
        self.assertEqual(self.decide([["Bonjour", []]], "rediger(c, d)"), ["Bonjour"])

    def test_the_assistant_knows_the_campaign_on_the_screen(self):
        post = {"state": "scheduled", "held": False, "private": False, "platform": "instagram", "account": "one", "account_id": "1", "at": "2026-12-30T10:00:00Z"}
        campaign = {"id": "demo", "name": "Demo", "paused": None, "paused_accounts": {}, "clips": [
            {"file": "output/demo/01.mp4", "title": "One", "gone": False, "posts": [post, {**post, "held": True, "account": "two"}]},
            {"file": "output/demo/02.mp4", "title": "Two", "gone": False, "posts": []},
            {"file": "output/demo/03.mp4", "title": "Three", "gone": False, "posts": [{**post, "state": "cancelled"}]}]}
        self.assertEqual(self.decide([["Programme la suite", campaign]], "rediger(c, [], d)"), ["\n\n".join((
            "Programme la suite", "Campagne ouverte dans l'application : « Demo », identifiant demo.\nSes clips :\n"
            "- output/demo/01.mp4 « One » : programmé sur instagram one (2026-12-30T10:00:00Z) ; en attente, sans heure sur instagram two\n"
            "- output/demo/02.mp4 « Two » : pas programmé\n"
            "- output/demo/03.mp4 « Three » : pas programmé ; retiré de Schedchie sur instagram one (2026-12-30T10:00:00Z)"))])
        stopped = {**campaign, "id": None, "paused_accounts": {"1": {}}, "clips": []}
        self.assertIn("sans profil de campagne. En pause : 1.", self.decide([["", stopped]], "rediger(c, [], d)")[0])

    def test_the_person_reads_what_a_publishing_command_does(self):
        start = "./.venv/Scripts/python.exe -B shorty.py "
        said = lambda *commands: self.decide([[command, None] for command in commands], "direCommande(c)")
        self.assertEqual(said(start + "publish check plan.json", "& " + start + "publish send plan.json --approved a1"), ["Checks the calendar", "Schedules the posts of this calendar"])
        # Only the first words after the real shorty.py count: a sending command never reads as a mere check.
        self.assertEqual(said(start + 'publish send plan.json --approved "shorty.py publish check"', start + "publish send shorty.py publish check"), ["Schedules the posts of this calendar"] * 2)
        self.assertEqual(said(start + "publish checkout plan.json", start + "--x publish check"), ["Uses Shorty"] * 2)
        others = ("./.venv/Scripts/python.exe -B other.py shorty.py publish check", "python other.py shorty.py publish check", "D:/x/.venv/Scripts/python.exe -B shorty.py publish check",
                  start + "publish check plan.json; python other.py", start + "publish check $(other)", start + "publish check a\nother")
        self.assertEqual(said(*others), ["Runs a command"] * len(others))

    def test_a_shorty_from_elsewhere_is_neither_run_nor_named(self):
        home, end = "C:\\Shorty", "venv/Scripts/python.exe -B shorty.py list"
        away = ["/." + end, "\\." + end, "\\\\." + end, ".." + end, "C:/Shorty." + end, "../." + end]
        self.assertEqual(self.decide([[command, home] for command in away]), [False] * len(away))
        self.assertEqual(self.decide([[command, home] for command in away], "direCommande(c, d)"), ["Runs a command"] * len(away))
        near = ["." + end, "./." + end, ".\\." + end, "C:/Shorty/." + end, "c:\\shorty\\." + end]
        self.assertEqual(self.decide([[command, home] for command in near]), [True] * len(near))
        self.assertEqual(self.decide([[near[1], "C:\\Autre"], [near[1], ""]], "direCommande(c, d)"), ["Runs a command"] * 2)
        self.assertEqual(self.decide([[near[0], ""]], "(SHORTY.maison = '', commandeShorty(c, d))"), [False])

    def test_the_assistant_sends_nothing_before_a_yes_to_the_calendar(self):
        rules = (ROOT / "app/src-tauri/src/consigne.md").read_text(encoding="utf-8")
        for words in ("Campagne ouverte dans l'application", "docs/agents/shorty-publisher.md", "calendrier complet", "Ne lance `publish send` qu'après un oui écrit"):
            self.assertIn(words, rules)

    def test_the_same_command_from_another_folder_is_asked(self):
        self.assertEqual(self.decide([[ALLOWED[0], r"C:\Autre"], [ALLOWED[0], None]]), [False, False])


if __name__ == "__main__":
    unittest.main()
