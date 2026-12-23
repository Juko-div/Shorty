"""What the production render asks FFmpeg must stay the same, for many combinations of options.

No video is rendered. A difference that is intended is explained to the user, then recorded with
« render_commands.py update ».
"""
import json
import tempfile
import unittest
from pathlib import Path

from scripts import render_commands as commands


class RenderCommands(unittest.TestCase):
    maxDiff = 3000

    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.inputs = Path(folder.name).resolve()
        commands.make_inputs(cls.inputs)
        cls.reference = json.loads(commands.REFERENCE.read_text(encoding="utf-8"))

    def check(self, drawn):
        for case, options in commands.CASES.items():
            if drawn == ("_clip" in options or "_whole" in options):
                with self.subTest(case=case):
                    self.assertEqual(commands.trace(case, self.inputs), self.reference[case])

    def test_commands(self):
        self.check(drawn=False)

    def test_commands_with_drawn_captions(self):
        self.check(drawn=True)

    def test_every_combination_is_recorded(self):
        self.assertEqual(list(commands.CASES), list(self.reference))


if __name__ == "__main__":
    unittest.main()
