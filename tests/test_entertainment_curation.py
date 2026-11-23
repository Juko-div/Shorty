"""
Tests unitaires pour la curation IA des formats Divertissement, Talk-Shows & Jeux TV (Chantier 08).
Vérifie la classification de genre, le scoring d'interactions (joutes, dégustations, gaffes),
et la formule de titre 'Contexte + Suspense'.
"""

import unittest
from tools.detector import (
    detect_video_genre,
    score_entertainment_dynamics,
    generate_hook_title,
    detect_viral_segments
)
from tools.captions import generate_social_caption


class TestEntertainmentCuration(unittest.TestCase):

    def test_detect_video_genre_by_title(self):
        """Vérifie la classification de genre à partir du titre de la vidéo."""
        # Divertissement & Émissions
        self.assertEqual(
            detect_video_genre({}, video_name="John Cena & Jessica Biel Go Head to Head in Snack Wars"),
            "entertainment"
        )
        self.assertEqual(
            detect_video_genre({}, video_name="Gordon Ramsay Tries The Hot Ones Challenge"),
            "entertainment"
        )
        self.assertEqual(
            detect_video_genre({}, video_name="Late Night Show With Jimmy Fallon"),
            "entertainment"
        )
        # Podcast / Monologue
        self.assertEqual(
            detect_video_genre({}, video_name="The Diary Of A CEO Episode 250"),
            "podcast"
        )
        self.assertEqual(
            detect_video_genre({}, video_name="Andrew Huberman Masterclass on Sleep"),
            "podcast"
        )

    def test_detect_video_genre_by_transcript_vocabulary(self):
        """Vérifie la classification de genre à partir du vocabulaire du transcript."""
        ent_transcript = {
            "duration": 60.0,
            "segments": [{
                "start": 0.0, "end": 10.0,
                "text": "Taste this spicy snack and tell me if you can survive the round.",
                "words": [
                    {"word": "Taste", "start": 0.0, "end": 0.5},
                    {"word": "this", "start": 0.6, "end": 0.8},
                    {"word": "spicy", "start": 0.9, "end": 1.4},
                    {"word": "snack", "start": 1.5, "end": 2.0},
                    {"word": "and", "start": 2.1, "end": 2.3},
                    {"word": "tell", "start": 2.4, "end": 2.7},
                    {"word": "me", "start": 2.8, "end": 3.0},
                    {"word": "if", "start": 3.1, "end": 3.3},
                    {"word": "you", "start": 3.4, "end": 3.6},
                    {"word": "can", "start": 3.7, "end": 3.9},
                    {"word": "win", "start": 4.0, "end": 4.4},
                    {"word": "the", "start": 4.5, "end": 4.7},
                    {"word": "game.", "start": 4.8, "end": 5.2},
                ]
            }]
        }
        self.assertEqual(detect_video_genre(ent_transcript, video_name="untitled_show"), "entertainment")

        pod_transcript = {
            "duration": 60.0,
            "segments": [{
                "start": 0.0, "end": 10.0,
                "text": "Our company raised 50 million dollars in equity from venture investors.",
                "words": [
                    {"word": "Our", "start": 0.0, "end": 0.3},
                    {"word": "company", "start": 0.4, "end": 0.8},
                    {"word": "raised", "start": 0.9, "end": 1.3},
                    {"word": "50", "start": 1.4, "end": 1.8},
                    {"word": "million", "start": 1.9, "end": 2.4},
                    {"word": "dollars", "start": 2.5, "end": 3.0},
                    {"word": "in", "start": 3.1, "end": 3.3},
                    {"word": "equity", "start": 3.4, "end": 3.9},
                    {"word": "from", "start": 4.0, "end": 4.3},
                    {"word": "venture", "start": 4.4, "end": 4.9},
                    {"word": "investors.", "start": 5.0, "end": 5.8},
                ]
            }]
        }
        self.assertEqual(detect_video_genre(pod_transcript, video_name="founder_interview"), "podcast")

    def test_score_entertainment_dynamics_pillars(self):
        """Vérifie le scoring des 5 piliers de divertissement."""
        # Pilier 1 : Joutes verbales
        clash_words = [
            {"word": "Are"}, {"word": "you"}, {"word": "kidding"}, {"word": "me?"},
            {"word": "Who"}, {"word": "do"}, {"word": "you"}, {"word": "think"}, {"word": "you"}, {"word": "are?"}
        ]
        score_c, det_c = score_entertainment_dynamics(clash_words)
        self.assertGreater(score_c, 15.0)
        self.assertIn("clash", det_c)

        # Pilier 2 : Défi, goût & compétition
        tasting_words = [
            {"word": "This"}, {"word": "hot"}, {"word": "sauce"}, {"word": "burns"},
            {"word": "my"}, {"word": "tongue!"}, {"word": "Who"}, {"word": "won"}, {"word": "the"}, {"word": "round?"}
        ]
        score_t, det_t = score_entertainment_dynamics(tasting_words)
        self.assertGreater(score_t, 18.0)
        self.assertIn("game_tasting", det_t)

        # Pilier 3 : Gaffes & Malaise direct
        cringe_words = [
            {"word": "Wait,"}, {"word": "we're"}, {"word": "on"}, {"word": "live"}, {"word": "tv?"},
            {"word": "My"}, {"word": "publicist"}, {"word": "is"}, {"word": "gonna"}, {"word": "kill"}, {"word": "me!"}
        ]
        score_cr, det_cr = score_entertainment_dynamics(cringe_words)
        self.assertGreaterEqual(score_cr, 18.0)
        self.assertIn("live_tv_cringe", det_cr)

    def test_generate_hook_title_contextual_entertainment(self):
        """Vérifie la formule 'Contexte + Suspense' pour les titres divertissement."""
        # 1. Sujet Salty Liquorice
        words_liq = [
            {"word": "I", "start": 0.0}, {"word": "am", "start": 0.2},
            {"word": "tasting", "start": 0.4}, {"word": "salty", "start": 0.6},
            {"word": "liquorice", "start": 0.9}, {"word": "right", "start": 1.2},
            {"word": "now.", "start": 1.5}
        ]
        title_liq = generate_hook_title(words_liq, genre="entertainment")
        self.assertIn("LIQUORICE", title_liq)
        self.assertLessEqual(len(title_liq), 42)
        self.assertLessEqual(len(title_liq.split()), 6)

        # 2. Sujet Braveheart Quote
        words_bh = [
            {"word": "What", "start": 0.0}, {"word": "movie", "start": 0.3},
            {"word": "is", "start": 0.5}, {"word": "freedom", "start": 0.7},
            {"word": "from?", "start": 1.0}, {"word": "Braveheart?", "start": 1.4}
        ]
        title_bh = generate_hook_title(words_bh, genre="entertainment")
        self.assertIn("BRAVEHEART", title_bh)
        self.assertLessEqual(len(title_bh), 42)

        # 3. Sujet Question avec Contexte
        words_q = [
            {"word": "Can", "start": 0.0}, {"word": "he", "start": 0.2},
            {"word": "survive", "start": 0.5}, {"word": "the", "start": 0.8},
            {"word": "hot", "start": 1.1}, {"word": "sauce", "start": 1.4},
            {"word": "wings?", "start": 1.8}
        ]
        title_q = generate_hook_title(words_q, genre="entertainment")
        self.assertTrue("HOT SAUCE" in title_q or "SPICY" in title_q)
        self.assertLessEqual(len(title_q), 42)

    def test_social_caption_entertainment(self):
        """Vérifie la génération de légendes adaptées au divertissement."""
        caption = generate_social_caption(
            title="NOT READY FOR SALTY LIQUORICE",
            text="She begged him not to try it.",
            topic="Snack Wars",
            genre="entertainment"
        )
        self.assertIn("#entertainment", caption)
        self.assertIn("#reaction", caption)
        self.assertIn("reaction", caption.lower())

    def test_cli_parser_genre_flag(self):
        """Vérifie le parsing du drapeau --genre sur auto, analyze et batch."""
        from tools.cli import build_parser
        parser = build_parser()

        args_auto = parser.parse_args(["auto", "dummy.mp4", "--genre", "entertainment"])
        self.assertEqual(args_auto.genre, "entertainment")

        args_analyze = parser.parse_args(["analyze", "dummy.mp4", "--genre", "talk_show"])
        self.assertEqual(args_analyze.genre, "talk_show")

        args_batch = parser.parse_args(["batch", "dummy.mp4", "--clips", "plan.json", "--genre", "podcast"])
        self.assertEqual(args_batch.genre, "podcast")

    def test_campaign_profile_inherits_genre(self):
        """Vérifie qu'un profil de campagne peut définir un genre par défaut."""
        from tools.campaign import load_campaign_profile
        profile = load_campaign_profile("ladbible_snack_wars")
        self.assertIsNotNone(profile)
        self.assertEqual(profile.get("genre"), "entertainment")


if __name__ == "__main__":
    unittest.main()
