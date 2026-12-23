"""A montage is complete, immutable and written as JSON. An effect is one file."""
import dataclasses
import json
import sys
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts import render_commands as commands
from tools import clip_fx, ffmpeg, render
from tools.engine import capabilities
from tools.engine.capabilities import node
from tools.engine.montage import Montage

CASES = ("full_hybrid", "card_title_two_shots", "stream_split", "square", "shots_broll", "shots_special_card", "flash",
         "logo_top_right", "bleep_beep", "bleep_coin", "text_sfx_title", "captions_source_difference", "colour",
         "kinetic_excluded", "editorial_plan", "motion")
EFFECT = '''from . import capability


@capability("image.trial")
class Trial:
    angle: float = 0.5

    def compile(self, graph):
        graph.image(f"vignette={self.angle}")
'''


class MontageContract(unittest.TestCase):
    def montage(self, *nodes, **settings):
        return Montage("source.mp4", 1.0, 2.0, (node("frame.blur"), *nodes), **settings)

    def test_json_is_enough_to_render_the_same_clip(self):
        real = render.render

        def reread(montage, *arguments):
            copy = Montage.from_json(montage.to_json())
            self.assertEqual(copy, montage)
            real(copy, *arguments)

        reference = json.loads(commands.REFERENCE.read_text(encoding="utf-8"))
        with tempfile.TemporaryDirectory() as folder, patch("tools.cutter.render", reread):
            commands.make_inputs(Path(folder).resolve())
            for case in CASES:
                with self.subTest(case=case):
                    self.assertEqual(commands.trace(case, Path(folder).resolve()), reference[case])

    def test_nothing_can_be_changed_afterwards(self):
        words = [[0.1, 0.4]]
        montage = self.montage(node("audio.bleep", intervals=words))
        before = montage.graph().text
        words.append([0.5, 0.6])
        self.assertEqual(montage.graph().text, before)
        with self.assertRaises(dataclasses.FrozenInstanceError):
            montage.duration = 3.0
        with self.assertRaises(dataclasses.FrozenInstanceError):
            montage.nodes[1].sound = "coin"

    def test_unknown_effects_and_settings_are_refused(self):
        for name, settings in (("image.missing", {}), ("image.sharpen", {"strength": 1}), ("image.exposure", {})):
            with self.subTest(name=name), self.assertRaises(ValueError):
                node(name, **settings)
        with self.assertRaises(ValueError):
            Montage("source.mp4", 0.0, 0.0, ())

    def test_the_same_effect_can_be_used_twice(self):
        text = self.montage(node("overlay.logo", file="a.png"), node("overlay.logo", file="b.png")).graph().text
        self.assertIn("[logo_2]", text)
        self.assertIn("[2:v]", text)

    def test_one_new_file_is_enough_for_an_effect(self):
        capabilities.known()  # Load the others first: the patch below puts the list back as it was.
        with tempfile.TemporaryDirectory() as folder:
            Path(folder, "image_trial.py").write_text(EFFECT, encoding="utf-8")
            with (patch.object(capabilities, "__path__", [*capabilities.__path__, folder]),
                  patch.dict(capabilities._TYPES)):
                montage = self.montage(node("image.sharpen"), node("image.trial", angle=0.7))
                self.assertIn("unsharp=5:5:0.80:5:5:0.0,vignette=0.7", montage.graph().text)
                self.assertEqual(Montage.from_json(montage.to_json()), montage)

    def test_a_failed_drawing_never_blocks_the_render(self):
        def pictures():
            yield b"first"
            raise OSError("unreadable picture")

        def run():
            try:
                ffmpeg._run_with_pictures(["-c", "import sys; sys.stdin.buffer.read()"], pictures())
            except Exception as error:
                found.append(str(error))

        found = []
        with patch.object(ffmpeg, "get_ffmpeg_exe", return_value=sys.executable):
            thread = threading.Thread(target=run, daemon=True)
            thread.start()
            thread.join(timeout=10)
        self.assertEqual(found, ["unreadable picture"])

    def test_an_unused_transcript_is_not_read(self):
        with tempfile.TemporaryDirectory() as folder:
            inputs = Path(folder).resolve()
            commands.make_inputs(inputs)
            (inputs / "transcript.json").write_text("not json", encoding="utf-8")
            with patch.dict(commands.CASES, {"unused": dict(mode="blur", enable_subtitles=False)}):
                self.assertEqual(commands.trace("unused", inputs)["result"], "<work>/clip.mp4")

    def test_an_unknown_text_sound_is_refused_even_without_captions(self):
        with self.assertRaisesRegex(Exception, "Son inconnu"):
            clip_fx.cues("none", True, "missing", [], 5)


if __name__ == "__main__":
    unittest.main()
