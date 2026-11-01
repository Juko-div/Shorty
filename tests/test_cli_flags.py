"""
Tests unitaires pour les nouveaux drapeaux CLI et l'auto-détection 9:16 de Shorty AI.
"""

import unittest
from pathlib import Path
from config import SUBTITLE_TEMPLATES
from tools.reframer import get_smart_reframing_filter
from tools.cli import cmd_bleep

class TestCliFlagsAndDetection(unittest.TestCase):
    def test_subtitle_template_none_exists(self):
        """Vérifie que le template 'none' est bien enregistré."""
        self.assertIn("none", SUBTITLE_TEMPLATES)
        self.assertEqual(SUBTITLE_TEMPLATES["none"]["style_mode"], "none")

    def test_vertical_9_16_passthrough_1080x1920(self):
        """Vérifie que le format 1080x1920 active le passthrough direct sans rognage."""
        filt, strategy = get_smart_reframing_filter(
            video_path="dummy.mp4",
            start_time=0.0,
            end_time=10.0,
            width=1080,
            height=1920,
            mode="smart"
        )
        self.assertEqual(strategy, "native_vertical_passthrough")
        self.assertEqual(filt, "[0:v]null[v]")

    def test_vertical_9_16_scale_720x1280(self):
        """Vérifie qu'un format vertical inférieur est mis à l'échelle en 1080x1920 sans rognage carré."""
        filt, strategy = get_smart_reframing_filter(
            video_path="dummy.mp4",
            start_time=0.0,
            end_time=10.0,
            width=720,
            height=1280,
            mode="smart"
        )
        self.assertEqual(strategy, "native_vertical_passthrough")
        self.assertEqual(filt, "[0:v]scale=1080:1920:flags=bicubic[v]")

    def test_horizontal_16_9_still_uses_smart(self):
        """Vérifie qu'une vidéo horizontale standard 16:9 utilise bien le cadrage intelligent."""
        filt, strategy = get_smart_reframing_filter(
            video_path="dummy.mp4",
            start_time=0.0,
            end_time=10.0,
            width=1920,
            height=1080,
            mode="smart"
        )
        self.assertNotEqual(strategy, "native_vertical_passthrough")

    def test_cmd_bleep_registered(self):
        """Vérifie que le handler pour la commande bleep est bien callable."""
        self.assertTrue(callable(cmd_bleep))

    def test_cli_parser_exposure_and_sharpen_flags(self):
        """Vérifie le parsing des nouveaux drapeaux --exposure, --sharpen et --video-filter."""
        from tools.cli import build_parser
        parser = build_parser()
        args = parser.parse_args(["render", "dummy.mp4", "-s", "0", "-e", "10", "--exposure", "-0.6", "--sharpen", "--video-filter", "eq=contrast=1.1"])
        self.assertEqual(args.exposure, -0.6)
        self.assertTrue(args.sharpen)
        self.assertEqual(args.video_filter, "eq=contrast=1.1")

if __name__ == "__main__":
    unittest.main()
