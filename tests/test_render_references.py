"""Any unintended change of picture or sound must fail here.

Watch the clips with « render_references.py clips FOLDER ». References change only with the user's agreement.
"""
import tempfile
import unittest
from pathlib import Path

from scripts import render_references as references


class RenderReferences(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        folder = tempfile.TemporaryDirectory()
        cls.addClassCleanup(folder.cleanup)
        cls.folder = Path(folder.name)
        references.make_inputs(cls.folder)

    def check(self, case):
        clip = self.folder / f"{case}.mp4"
        references.render(case, self.folder, clip)
        self.assertEqual(references.changes(references.measure(clip), references.load(case)), {})

    def test_full_simple(self):
        self.check("full_simple")

    def test_full_kinetic(self):
        self.check("full_kinetic")

    def test_split_simple(self):
        self.check("split_simple")

    def test_card_editorial(self):
        self.check("card_editorial")

    def test_square_motion(self):
        self.check("square_motion")

    def test_blur_karaoke(self):
        self.check("blur_karaoke")

    def test_full_motion_scenes(self):
        self.check("full_motion_scenes")

    def test_card_kinetic_scenes(self):
        self.check("card_kinetic_scenes")

    def test_every_case_is_tested(self):
        self.assertEqual({f"test_{case}" for case in references.CASES} - set(dir(self)), set())


if __name__ == "__main__":
    unittest.main()
