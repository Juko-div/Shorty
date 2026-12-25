"""The service of the desktop application: what it shows comes from the engine, and a bad request does not stop it."""
import json
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools import app_service, caption_styles as drawing
from tools.engine import caption_styles

ROOT = Path(__file__).resolve().parents[1]


class AppServiceTests(unittest.TestCase):
    def test_a_style_file_is_enough_to_appear(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(caption_styles, "FOLDER", Path(folder)):
            (Path(folder) / "essai.py").write_text('"""Un style d\'essai."""\n', encoding="utf-8")
            self.assertEqual(app_service.styles(), [{"name": "essai", "description": "Un style d'essai."}])

    def test_every_style_gives_its_file_and_its_fonts(self):
        for style in caption_styles.names():
            with self.subTest(style=style):
                shown = app_service.captions(style, "Personne ne savait qu'il allait tout perdre", [6])
                self.assertIn("Dialogue: ", shown["ass"])
                self.assertTrue(shown["fonts"])
                self.assertTrue(all((drawing.FONTS / font).is_file() for font in shown["fonts"]))

    def test_the_service_answers_after_a_bad_request(self):
        requests = ["not json", '{"demande":"unknown"}', '{"demande":"captions","style":"../x","text":"a"}', '{"demande":"styles"}']
        done = subprocess.run([sys.executable, "-B", "-m", "tools.app_service"], cwd=ROOT, input="\n".join(requests) + "\n",
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        answers = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([sorted(answer) for answer in answers], [["erreur"]] * 3 + [["resultat"]])


if __name__ == "__main__":
    unittest.main()
