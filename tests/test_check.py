"""Each guard must refuse the drift it was written for."""
import contextlib
import importlib.util
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("shorty_check", ROOT / "scripts" / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

SHEET = "# C\n\nValidée par l'utilisateur le : 1er janvier 2026.\n\n" + "\n\n".join(f"## {title}\n\n- [x] ok, commande lancée et résultat obtenu, détaillé ici" for title in check.FICHE_SECTIONS) + "\n"


def long_function(name, lines):
    return f"def {name}():\n" + "    a = 1\n" * (lines - 1)


class ArchitectureGuards(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for folder in ("tools/engine", "scripts"):
            (self.root / folder).mkdir(parents=True)
        (self.root / "tools/ancien.py").write_text(long_function("ancienne", 260), encoding="utf-8")
        self.record()

    def record(self):
        self.debt = check.measure(self.root)[0]
        (self.root / check.DEBT).write_text(json.dumps(self.debt), encoding="utf-8")

    def refused(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")
        return "\n".join(check.check_architecture(self.root))

    def test_current_code_is_accepted(self):
        self.assertEqual(check.check_architecture(ROOT), [])
        self.assertEqual(check.check_architecture(self.root), [])

    def test_engine_cannot_import_the_rest_of_shorty(self):
        for line in ("from tools import cutter", "from tools.ffmpeg import run_ffmpeg", "import config",
                     "from ..manifest import VERSION", "def f():\n    import tools.cli"):
            with self.subTest(line=line):
                self.assertIn("lui-même", self.refused("tools/engine/essai.py", line + "\n"))

    def test_no_new_encoder_or_argument_parser(self):
        for option in ("['-c:v']", "['-codec:v:0']", "['-vcodec']", "'ffmpeg -i a -c:v libx264 b'"):
            with self.subTest(option=option):
                self.assertIn("encode une vidéo", self.refused("tools/essai.py", f"a = {option}\n"))
        for call in ("parse_args", "parse_known_args"):
            self.assertIn("lit des arguments", self.refused("tools/essai.py", f"p.{call}([])\n"))

    def test_long_functions_cannot_appear_or_grow(self):
        self.assertIn("plus de 250 lignes", self.refused("tools/essai.py", long_function("neuve", 251)))
        self.assertIn("260 -> 261", self.refused("tools/ancien.py", long_function("ancienne", 261)))

    def test_progress_is_recorded_and_limits_never_go_back_up(self):
        self.assertIn("check.py debt", self.refused("tools/ancien.py", long_function("ancienne", 255)))
        before = self.debt
        self.refused("tools/ancien.py", long_function("ancienne", 270))
        self.record()
        self.assertEqual(check.check_architecture(self.root), [])
        self.assertIn("Limite relevée", "\n".join(check.check_architecture(self.root, before)))

    def test_removed_tests_are_refused(self):
        (self.root / "tests").mkdir()
        self.refused("tests/test_a.py", "def test_a(): pass\ndef test_b(): pass\n")
        self.record()
        self.assertIn("Tests retirés : 2 -> 1", self.refused("tests/test_a.py", "def test_a(): pass\n"))

    def test_tests_leave_only_with_a_validated_sheet(self):
        before, name = {**self.debt, "tests": 5}, "docs/chantiers/09-x.md"
        record = {**self.debt, "tests": self.debt["tests"], check.AGREED: {name: 5 - self.debt["tests"]}}
        (self.root / check.DEBT).write_text(json.dumps(record), encoding="utf-8")
        self.assertIn("sans fiche validée", " ".join(check.check_architecture(self.root, before)))
        sheet = self.root / name
        sheet.parent.mkdir(parents=True)
        sheet.write_text("Validée par l'utilisateur le : 1 mai 2026.\nRetrait maximum convenu : 4 tests", encoding="utf-8")
        self.assertIn("sans fiche validée", " ".join(check.check_architecture(self.root, before)))
        sheet.write_text(sheet.read_text(encoding="utf-8").replace("4", "5"), encoding="utf-8")
        self.assertEqual(check.check_architecture(self.root, before), [])
        self.assertIn("Tests retirés", " ".join(check.check_architecture(self.root, {**before, "tests": 6})))


class RoadmapGuards(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        (self.root / "docs" / "chantiers").mkdir(parents=True)
        for name in ("AGENTS.md", "README.md"):
            (self.root / name).write_text("x\n", encoding="utf-8")
        self.write(["Terminé", "En cours", "À faire"])

    def write(self, states, extra=""):
        rows = [f"| {n} | [C{n}](chantiers/{n}.md) | preuve | {state} |" if state != "À faire"
                else f"| {n} | C{n} | preuve | {state} |" for n, state in enumerate(states)]
        (self.root / "docs" / "ROADMAP.md").write_text("\n".join(rows) + "\n" + extra, encoding="utf-8")
        for n, state in enumerate(states):
            if state != "À faire":
                (self.root / "docs" / "chantiers" / f"{n}.md").write_text(SHEET, encoding="utf-8")

    def errors(self):
        return "\n".join(check.check_roadmap(self.root))

    def test_valid_roadmap_is_accepted(self):
        self.assertEqual(self.errors(), "")

    def test_exactly_one_active_chantier(self):
        self.write(["En cours", "En cours"])
        self.assertIn("2 trouvé(s)", self.errors())
        self.write(["Terminé", "À faire"])
        self.assertIn("0 trouvé(s)", self.errors())
        for states in (["Terminé", "À valider"], ["Terminé", "Terminé"]):
            self.write(states)
            self.assertEqual(self.errors(), "")

    def test_work_starts_only_after_the_user_validates(self):
        sheet = self.root / "docs" / "chantiers" / "1.md"
        sheet.write_text(SHEET.replace("1er janvier 2026", "pas encore validée"), encoding="utf-8")
        self.assertIn("validation par l'utilisateur absente", self.errors())

    def test_length_status_and_links(self):
        self.write(["En cours", "Presque"], "x\n" * 60 + "[a](absent.md)\n")
        errors = self.errors()
        self.assertIn("une page", errors)
        self.assertIn("Statut inconnu", errors)
        self.assertIn("Lien cassé", errors)

    def test_sheet_must_exist_be_complete_and_proved(self):
        sheets = self.root / "docs" / "chantiers"
        (sheets / "0.md").write_text(SHEET.replace("[x]", "[ ]"), encoding="utf-8")
        (sheets / "1.md").write_text(SHEET.replace("## Périmètre", ""), encoding="utf-8")
        self.assertIn("preuves non cochées", self.errors())
        (sheets / "0.md").write_text(SHEET.split("## Résultats")[0] + "## Résultats\n\nEn cours.\n", encoding="utf-8")
        self.assertIn("résultats absents", self.errors())
        self.assertIn("« Périmètre » absente", self.errors())
        (sheets / "1.md").unlink()
        self.assertIn("Fiche absente", self.errors())


class TestRunnerGuards(unittest.TestCase):
    def test_failing_or_empty_test_modules_are_refused(self):
        cases = {"ok": "def test_a(self): pass", "ko": "def test_a(self): self.fail('non')", "vide": "pass",
                 "saute": "def test_a(self): self.skipTest('absent')"}
        with tempfile.TemporaryDirectory() as folder:
            (Path(folder) / "tests").mkdir()
            for name, body in cases.items():
                (Path(folder) / "tests" / f"test_{name}.py").write_text(
                    f"import unittest\nclass T(unittest.TestCase):\n    {body}\n", encoding="utf-8")
            with (patch.object(check, "ROOT", Path(folder)), patch.object(check, "RENDER_TESTS", ()),
                  contextlib.redirect_stdout(io.StringIO())):
                errors = "\n".join(check.run_tests("quick"))
        self.assertIn("test_ko", errors)
        self.assertIn("test_vide", errors)
        self.assertIn("test_saute", errors)
        self.assertNotIn("test_ok", errors)
