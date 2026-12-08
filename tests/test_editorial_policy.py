import io
import json
import tempfile
import unittest
from argparse import Namespace
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from tools.commands.curate import _apply_curation_constraints, _prepare_agent_curation, cmd_analyze
from tools.editorial_policy import editorial_guidance


class EditorialPolicyTests(unittest.TestCase):
    def test_unconstrained_campaign_can_use_the_whole_source(self):
        for genre in ("podcast", "trailer", "comedy", "auto"):
            with self.subTest(genre=genre):
                args = Namespace(genre=genre)
                _apply_curation_constraints(args, {}, 88.63)
                self.assertEqual((args.min_duration, args.max_duration), (0, 88.63))

    def test_brief_and_cli_intersect(self):
        args = Namespace(genre="auto", min_duration=5, max_duration=40)
        _apply_curation_constraints(args, {"genre": "trailer", "min_duration": 10, "max_duration": 50}, 55)
        self.assertEqual((args.genre, args.min_duration, args.max_duration), ("trailer", 10, 40))

    def test_impossible_campaign_bounds(self):
        with self.assertRaises(ValueError):
            _apply_curation_constraints(Namespace(), {"min_duration": 30}, 12)

    def test_guidance_matches_format(self):
        self.assertIn("20 s", editorial_guidance("podcast"))
        self.assertIn("question volontairement ouverte", editorial_guidance("trailer"))
        self.assertIn("plusieurs gags", editorial_guidance("comedy"))

    def test_campaign_preferences_are_used_in_the_generated_pack(self):
        preferences = {
            "angle": "Suivre la transformation d’un ingrédient en plat.",
            "hook": "Ouvrir sur un geste visuel.",
            "retention": "Garder les étapes qui changent visiblement l’état du plat.",
            "ending": "Aller jusqu’au plat dressé.",
            "duration_hint": "Environ 40 secondes.",
        }
        profile = {
            "name": "Campagne cuisine",
            "genre": "entertainment",
            "min_duration": 12,
            "max_duration": 70,
            "editorial_preferences": preferences,
            "rules": {"produits": "Valoriser les produits de saison."},
        }
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            video = folder / "source.mp4"
            video.write_bytes(b"source fixture")
            profile_path = folder / "cuisine.json"
            profile_path.write_text(json.dumps(profile, ensure_ascii=False), encoding="utf-8")
            args = Namespace(
                campaign=str(profile_path),
                count=2,
                min_duration=8,
                max_duration=65,
                curation_directory=folder / "pack",
                json=True,
            )
            _apply_curation_constraints(args, profile, source_duration=90)
            with redirect_stdout(io.StringIO()) as stdout:
                _prepare_agent_curation(args, video, {"duration": 90, "segments": []})

            result = json.loads(stdout.getvalue())
            request = json.loads(Path(result["request_path"]).read_text(encoding="utf-8"))
            self.assertEqual(request["campaign"]["editorial_preferences"], preferences)
            self.assertEqual((request["min_duration"], request["max_duration"]), (12, 65))
            for name in ("curation_view_path", "curator_prompt_path"):
                with self.subTest(document=name):
                    handoff = Path(result[name]).read_text(encoding="utf-8")
                    for preference in preferences.values():
                        self.assertIn(preference, handoff)
                    self.assertIn("Repère de durée indicatif", handoff)
                    self.assertNotIn("15 à 60 s", handoff)
                    self.assertIn("Valoriser les produits de saison.", handoff)

    def test_partial_campaign_preferences_keep_the_default_duration(self):
        guidance = editorial_guidance(
            "podcast",
            {"editorial_preferences": {"retention": "Garder la relance."}},
        )
        self.assertIn("Garder la relance.", guidance)
        self.assertIn("20 s", guidance)
        self.assertNotIn("Accroche à privilégier", guidance)

    def test_invalid_campaign_preferences_report_the_field_and_allowed_keys(self):
        for preferences, expected in (
            (None, "editorial_preferences doit être un objet JSON"),
            (["Ouvrir sur un geste"], "editorial_preferences doit être un objet JSON"),
            ({"duraton_hint": "40 secondes"}, "editorial_preferences.duraton_hint"),
            ({"duration_hint": 40}, "editorial_preferences.duration_hint"),
            ({"hook": " "}, "editorial_preferences.hook"),
        ):
            with self.subTest(preferences=preferences):
                with self.assertRaises(ValueError) as raised:
                    editorial_guidance("auto", {"editorial_preferences": preferences})
                message = str(raised.exception)
                self.assertIn(expected, message)
                self.assertIn("angle, hook, retention, ending, duration_hint", message)

    def test_analyze_rejects_invalid_campaign_preferences_before_transcription(self):
        args = Namespace(video="source.mp4", campaign="cuisine")
        campaign = {"editorial_preferences": {"retension": "Garder les étapes."}}
        with (
            patch("tools.commands.curate.load_campaign_profile", return_value=campaign),
            patch("tools.cli.resolve_video_path", return_value=Path(args.video)),
            patch("tools.cli.get_video_metadata", return_value={"duration": 90}),
            patch("tools.cli.process_video_to_transcript") as transcribe,
        ):
            with self.assertRaisesRegex(ValueError, r"editorial_preferences\.retension"):
                cmd_analyze(args)
            transcribe.assert_not_called()
