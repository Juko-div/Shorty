import argparse
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tools.clip_fx import add_options, cues, options
from tools.engine.capabilities import node
from tools.engine.capabilities.intro_pixel import pixel_filter
from tools.engine.graph import Graph
from tools.podcast_sfx import podcast_sfx_cues


def accents(intro, sound, text, starts, duration):
    """Inputs and filters written for the chosen sounds."""
    graph = Graph("source.mp4")
    found = cues(intro, sound, text, starts, duration)
    if found:
        node("audio.accents", cues=found).compile(graph)
    return graph.inputs[2:], graph.text, graph.audio


class ClipEffects(unittest.TestCase):
    def test_default_and_override(self):
        parser = argparse.ArgumentParser()
        add_options(parser)
        self.assertEqual(
            options(parser.parse_args([])),
            {"intro": "none", "intro_sound": True, "text_sfx": "none"},
        )
        args = parser.parse_args(["--intro", "flash", "--no-intro-sound"])
        self.assertEqual(options(args, {"intro": "pixel"})["intro"], "pixel")
        self.assertFalse(options(args)["intro_sound"])
        with self.assertRaises(argparse.ArgumentTypeError):
            options(args, {"text_sfx": "kenney/../../other"})

    def test_no_unprompted_sound(self):
        for intro in ("none", "flash", "pixel"):
            self.assertEqual(
                accents(intro, False, "keyboard", [], 5),
                ([], "", "[0:a]"),
            )

    def test_timing_and_assets(self):
        for text in ("keyboard", "pop", "click", "tick", "kenney/pluck_001"):
            inputs, graph, _ = accents(
                "pixel", True, text, [0, 1, 2, 5, 10], 12
            )
            self.assertEqual(inputs.count("-i"), 2)
            self.assertEqual(graph.count("adelay="), 3)
            self.assertIn("adelay=1000:", graph)
            self.assertIn("adelay=5000:", graph)
            self.assertIn("duration=first", graph)
        self.assertEqual(pixel_filter().count("pixelize="), 9)
        self.assertIn("lt(t,0.72)", pixel_filter())

    def test_flash_flicker_and_aspect(self):
        from tools.clip_fx import flash_geometry, flash_strength

        self.assertEqual(flash_geometry(1080, 1920, 30), (360, 640, 30))
        self.assertEqual(flash_geometry(1080, 1080, 24), (640, 640, 24))
        self.assertGreater(flash_strength(0.032), flash_strength(0.092))
        self.assertGreater(flash_strength(0.128), flash_strength(0.092))
        self.assertGreater(min(flash_strength(i / 60) for i in range(25)), 0.30)
        self.assertEqual(flash_strength(0.60), 0)

    def test_glow_is_local_and_repeatable(self):
        import numpy as np

        from tools.clip_fx import luminous_mask

        matte = np.zeros((320, 180), np.float32)
        matte[80:240, 50:130] = 1
        glow = luminous_mask(matte, 0.10)
        self.assertGreater(glow[160, 47], 0.1)
        self.assertLess(glow[0, 0], 0.01)
        self.assertTrue(np.array_equal(glow, luminous_mask(matte, 0.10)))
        self.assertFalse(luminous_mask(matte, 0.60).any())

    def test_essentials_pack(self):
        with tempfile.TemporaryDirectory() as folder, patch("tools.clip_fx.ASSET_DIR", Path(folder)), patch("tools.podcast_sfx.ASSET_DIR", Path(folder)):
            Path(folder, "essentials").mkdir()
            for name, extension in (("mac_typing", ".wav"), ("camera_burst", ".mp3")):
                Path(folder, "essentials", name + extension).touch()
                inputs, _, _ = accents(
                    "none", True, "essentials/" + name, [0], 3
                )
                self.assertTrue(inputs[-1].endswith(name + extension))
        with self.assertRaises(argparse.ArgumentTypeError):
            accents("none", True, "essentials/../other", [0], 3)

    def test_opening_audio(self):
        for intro, name, length in (
            ("pixel", "pixel_resolve.wav", 0.72),
            ("flash", "Glitch.MP3", 0.6),
        ):
            inputs, graph, _ = accents(intro, True, "none", [], 3)
            self.assertTrue(inputs[-1].endswith(name))
            self.assertIn("adelay=0:", graph)
            self.assertIn(f"atrim=duration={length}", graph)

    def test_title_and_legacy_podcast(self):
        self.assertIn(
            "adelay=0:", accents("none", True, "keyboard", [0], 3)[1]
        )
        self.assertEqual(
            podcast_sfx_cues([1, 2, 4, 7, 10], 12), (0.06, [1, 4, 7])
        )
