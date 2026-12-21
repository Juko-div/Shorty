"""Offline contracts for agent-authored films and review."""

import json
import tempfile
import unittest
from pathlib import Path

from tools import shorty3
from tools.shorty3_mcp import call
from tools.shorty3_review import review


class StoryTests(unittest.TestCase):
    def test_story_revisions_and_local_review(self):
        with tempfile.TemporaryDirectory() as root:
            src = Path(root) / "scenes.json"
            plan = Path(root) / "film.json"
            shorty3.save(
                src,
                {
                    "voice": "none",
                    "scenes": [{"title": "Un regard."}, {"title": "La suite."}],
                },
            )
            result = call("story", {"project": str(plan), "script": str(src)})
            self.assertFalse(result["isError"], result)
            data = json.loads(result["content"][0]["text"])
            self.assertEqual(data["scenes"], 2)
            obj = shorty3.load(plan)
            self.assertEqual(shorty3.validate(obj, plan)[0], [])
            self.assertTrue(
                call("story", {"project": str(plan), "script": str(src)})["isError"]
            )
            with self.assertRaises(ValueError):
                review(plan, 0, 31)
            first = review(plan, 0, 0.5)
            self.assertFalse(first["cached"])
            obj["tracks"][1]["items"][-1]["text"] = "Nouvelle fin."
            shorty3.apply(plan, obj, 0, "Fin")
            self.assertTrue(review(plan, 0, 0.5)["cached"])
            obj["tracks"][1]["items"][0]["text"] = "Autre début."
            shorty3.apply(plan, obj, 1, "Début")
            self.assertFalse(review(plan, 0, 0.5)["cached"])
            obj["brief"] = {"max_duration": 1}
            self.assertTrue(shorty3.validate(obj, plan)[0])

    def test_failed_story_does_not_overwrite_project(self):
        with tempfile.TemporaryDirectory() as root:
            src = Path(root) / "scenes.json"
            plan = Path(root) / "film.json"
            shorty3.save(
                src,
                {
                    "voice": "none",
                    "scenes": [{"title": "Un.", "image": "no-license.jpg"}],
                },
            )
            result = call("story", {"project": str(plan), "script": str(src)})
            self.assertTrue(result["isError"])
            self.assertFalse(plan.exists())
