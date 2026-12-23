"""The local planners must keep writing the plans frozen with the render references."""
import json
import unittest

from scripts import render_references as references


class CaptionPlans(unittest.TestCase):
    def test_planners_are_stable(self):
        for name in filter(None, {references.plan_name(case) for case in references.CASES}):
            with self.subTest(plan=name):
                frozen = json.loads(references.plan_file(name).read_text(encoding="utf-8"))
                self.assertEqual(references.author_plan(name), frozen)

    def test_every_scene_type_has_a_reference(self):
        from tools.motion_subtitles import VALID_SCENE_TYPES

        used = {scene["type"] for case in references.CASES if references.plan_name(case)
                for scene in json.loads(references.plan_file(references.plan_name(case)).read_text(encoding="utf-8"))["scenes"]}
        expected = {*VALID_SCENE_TYPES, "kinetic_stack", "kinetic_pulse", "zigzag", "narrative_flow"}
        self.assertEqual(expected - used, set())


if __name__ == "__main__":
    unittest.main()
