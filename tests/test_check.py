"""Each guard must refuse the drift it was written for."""
import contextlib
import importlib.util
import io
import shutil
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("shorty_check", ROOT / "scripts" / "check.py")
check = importlib.util.module_from_spec(spec)
spec.loader.exec_module(check)

SHEET = "# C\n\n" + "\n\n".join(f"## {title}\n\n- [x] ok" for title in check.FICHE_SECTIONS) + "\n"


class ArchitectureGuards(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.root = Path(folder.name)
        for folder in ("tools/engine", "scripts"):
            (self.root / folder).mkdir(parents=True)
        shutil.copy(ROOT / "tools/cutter.py", self.root / "tools/cutter.py")
        shutil.copy(ROOT / check.DEBT, self.root / check.DEBT)

    def refused(self, name, text):
        (self.root / name).write_text(text, encoding="utf-8")
        return "\n".join(check.check_architecture(self.root)[0])

    def test_current_code_is_accepted(self):
        self.assertEqual(check.check_architecture(ROOT)[0], [])
        self.assertEqual(check.check_architecture(self.root)[0], [])

    def test_engine_cannot_import_the_rest_of_shorty(self):
        for line in ("from tools import cutter", "from tools.ffmpeg import run_ffmpeg", "import config",
                     "from ..manifest import VERSION", "def f():\n    import tools.cli"):
            with self.subTest(line=line):
                self.assertIn("lui-même", self.refused("tools/engine/essai.py", line + "\n"))

    def test_no_new_encoder_or_argument_parser(self):
        self.assertIn("encode une vidéo", self.refused("tools/essai.py", "a = ['-c:v', 'libx264']\n"))
        self.assertIn("analyse des arguments", self.refused("tools/essai.py", "p.parse_args([])\n"))

    def test_long_functions_cannot_appear_or_grow(self):
        body = "\ndef longue():\n" + "    a = 1\n" * 251
        self.assertIn("plus de 250 lignes", self.refused("tools/essai.py", body))
        path = self.root / "tools/cutter.py"
        source = path.read_text(encoding="utf-8-sig")
        marker = "    v_path = Path(video_path)\n"
        self.assertEqual(source.count(marker), 1)
        path.write_text(source.replace(marker, marker + "    v_path = v_path\n"), encoding="utf-8")
        self.assertIn("626 -> 627", "\n".join(check.check_architecture(self.root)[0]))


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
        self.assertIn("« Périmètre » absente", self.errors())
        (sheets / "1.md").unlink()
        self.assertIn("Fiche absente", self.errors())


class TestRunnerGuards(unittest.TestCase):
    def test_failing_or_empty_test_modules_are_refused(self):
        cases = {"ok": "def test_a(self): pass", "ko": "def test_a(self): self.fail('non')", "vide": "pass"}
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
        self.assertNotIn("test_ok", errors)
