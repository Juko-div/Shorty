"""
Tests pour la génération de sous-titres ASS professionnels.
"""

import os
import sys
import unittest
from pathlib import Path

from tools.subtitles import generate_subtitles_ass, format_ass_time, get_available_templates

class TestSubtitles(unittest.TestCase):

    def tearDown(self):
        for p in [
            "temp/test_generated_google_sans.ass",
            "temp/test_generated_karaoke.ass",
            "temp/test_generated_simple.ass"
        ]:
            Path(p).unlink(missing_ok=True)

    def test_format_ass_time(self):
        self.assertEqual(format_ass_time(0.0), "0:00:00.00")
        self.assertEqual(format_ass_time(65.42), "0:01:05.42")
        self.assertEqual(format_ass_time(3665.2), "1:01:05.20")

    def test_available_templates(self):
        templates = get_available_templates()
        self.assertIn("karaoke", templates)
        self.assertIn("simple", templates)
        self.assertIn("literature", templates)
        self.assertIn("google_sans", templates)
        self.assertIn("montserrat_yellow", templates)
        self.assertIn("montserrat", templates)
        self.assertIn("inter_yellow", templates)
        self.assertIn("inter", templates)
        self.assertIn("almonade_pop", templates)
        self.assertIn("almonade_googlesans", templates)
        self.assertIn("advercase_pop", templates)
        self.assertIn("advercase_googlesans", templates)
        self.assertNotIn("karaoke_green", templates)
        self.assertNotIn("karaoke_cyan", templates)
        self.assertNotIn("bold_red", templates)
        self.assertNotIn("google_sans_karaoke", templates)

    def test_generate_ass_google_sans(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 2.0,
                    "text": "Cinematic content, here.",
                    "words": [
                        {"word": "Cinematic,", "start": 0.0, "end": 0.8},
                        {"word": "content,", "start": 0.9, "end": 1.5},
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_generated_google_sans.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=2.0,
            output_ass_path=out_ass,
            template="google_sans",
            layout_mode="full"
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        self.assertIn("Google Sans", content)
        self.assertIn("cinematic content", content)
        self.assertNotIn("Cinematic,", content)
        self.assertIn(",750,1", content)

    def test_generate_ass_karaoke(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 1.0,
                    "end": 4.0,
                    "text": "Hello world this is Shorty",
                    "words": [
                        {"word": "Hello", "start": 1.0, "end": 1.5},
                        {"word": "world", "start": 1.6, "end": 2.0},
                        {"word": "this", "start": 2.1, "end": 2.4},
                        {"word": "is", "start": 2.5, "end": 2.7},
                        {"word": "Shorty", "start": 2.8, "end": 3.5}
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_generated_karaoke.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=1.0,
            clip_end=4.0,
            output_ass_path=out_ass,
            template="karaoke"
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        self.assertIn("[Script Info]", content)
        self.assertIn("[V4+ Styles]", content)
        self.assertIn("Dialogue:", content)
        self.assertIn("{\\c&H", content)

    def test_karaoke_adaptive_chunking_silence(self):
        """Vérifie que le template karaoke avec adaptive chunking s'efface lors d'un silence."""
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 4.0,
                    "text": "Hello world. Big silence here.",
                    "words": [
                        {"word": "Hello", "start": 0.0, "end": 0.4},
                        {"word": "world.", "start": 0.5, "end": 0.9},
                        # Pause de 1.1s (0.9 -> 2.0)
                        {"word": "Big", "start": 2.0, "end": 2.3},
                        {"word": "silence", "start": 2.4, "end": 2.8},
                        {"word": "here.", "start": 2.9, "end": 3.3}
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_karaoke_silence.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=4.0,
            output_ass_path=out_ass,
            template="karaoke"
        )
        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        lines = [l for l in content.splitlines() if l.startswith("Dialogue:")]
        # Le premier chunk ne doit pas englober le silence jusqu'à 2.0s
        # End time du premier dialogue doit être vers 0:00:00.90 ou 1.0s max, et non 0:00:02.00
        self.assertTrue(len(lines) >= 2)
        first_line = lines[0]
        # Format Dialogue: 0,Start,End,...
        parts = first_line.split(",")
        end_time_str = parts[2]
        self.assertTrue(end_time_str < "0:00:01.50", f"End time trop tardif : {end_time_str}")
        Path(out_ass).unlink(missing_ok=True)

    def test_generate_ass_simple(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 2.0,
                    "text": "Clean bold static test",
                    "words": [
                        {"word": "Clean", "start": 0.0, "end": 0.5},
                        {"word": "bold", "start": 0.6, "end": 1.0},
                        {"word": "static", "start": 1.1, "end": 1.5},
                        {"word": "test", "start": 1.6, "end": 2.0}
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_generated_simple.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=2.0,
            output_ass_path=out_ass,
            template="simple"
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        self.assertIn("CLEAN BOLD STATIC TEST", content.upper())

    def test_generate_ass_montserrat_yellow(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 3.0,
                    "text": "Hello world this is great",
                    "words": [
                        {"word": "Hello", "start": 0.0, "end": 0.3},
                        {"word": "world", "start": 0.8, "end": 1.1},  # gap 0.5s -> isolated!
                        {"word": "this", "start": 1.2, "end": 1.4},
                        {"word": "is", "start": 1.45, "end": 1.6},
                        {"word": "great", "start": 1.65, "end": 1.9}
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_generated_montserrat.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=3.0,
            output_ass_path=out_ass,
            template="montserrat_yellow"
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        self.assertIn("Montserrat ExtraBold", content)
        self.assertIn("&H000DBCFF&", content)
        # Alignment should be 5
        self.assertIn(",5,", content)
        # First word should be isolated because gap to 'world' is 0.5s > 0.18s
        self.assertIn("HELLO", content)
        Path(out_ass).unlink(missing_ok=True)

    def test_generate_ass_inter_yellow(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 3.0,
                    "text": "Word one and two",
                    "words": [
                        {"word": "Word", "start": 0.0, "end": 0.3},
                        {"word": "one", "start": 0.35, "end": 0.6},
                        {"word": "and", "start": 1.2, "end": 1.4},
                        {"word": "two", "start": 1.45, "end": 1.7}
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_generated_inter.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=3.0,
            output_ass_path=out_ass,
            template="inter_yellow"
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        self.assertIn("Inter Bold", content)
        self.assertIn(",0,0,5,", content)  # outline=0, shadow=0, alignment=5
        self.assertIn("\\fsp-1", content)  # letter-spacing -1 (calibré aéré et naturel, zéro collision)
        Path(out_ass).unlink(missing_ok=True)

    def test_generate_ass_with_profanity_masking(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 2.0,
                    "text": "What the fuck",
                    "words": [
                        {"word": "What", "start": 0.0, "end": 0.3},
                        {"word": "the", "start": 0.35, "end": 0.5},
                        {"word": "fuck!", "start": 0.55, "end": 0.9}
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_profanity_masked.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=2.0,
            output_ass_path=out_ass,
            template="karaoke",
            mask_profanity=True
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        self.assertIn("F***!", content)
        self.assertNotIn("FUCK!", content)
        Path(out_ass).unlink(missing_ok=True)

    def test_generate_ass_almoneda_pop(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 2.5,
                    "text": "I had a strategy",
                    "words": [
                        {"word": "I", "start": 0.0, "end": 0.3},
                        {"word": "had", "start": 0.35, "end": 0.6},
                        {"word": "a", "start": 0.65, "end": 0.8},
                        {"word": "strategy", "start": 0.85, "end": 1.4}
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_almoneda_pop.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=2.5,
            output_ass_path=out_ass,
            template="almoneda_pop"
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        # Le mot-clé strategy doit être stylisé en Advercase Demo (\b0) avec la couleur jaune officiel &H000DBCFF& (#FFBC0D)
        self.assertIn("Advercase Demo", content)
        self.assertIn("strategy", content)
        self.assertIn("Google Sans Bold", content)
        self.assertIn(r"&H000DBCFF&", content)
        Path(out_ass).unlink(missing_ok=True)

    def test_select_rare_accent_words(self):
        from tools.subtitles import select_rare_accent_words

        words = [
            {"word": "I", "start": 0.0, "end": 0.2},
            {"word": "am", "start": 0.2, "end": 0.4},
            {"word": "pursuit.", "start": 1.0, "end": 1.5},
            {"word": "then", "start": 2.0, "end": 2.2},
            {"word": "a", "start": 2.2, "end": 2.4},
            {"word": "hundred", "start": 4.5, "end": 5.0},
            {"word": "million", "start": 5.0, "end": 5.5},
            {"word": "grind?", "start": 10.0, "end": 10.5},
            {"word": "sucks.", "start": 14.5, "end": 15.0},
        ]
        res = select_rare_accent_words(words, clip_duration=15.0, min_cooldown=3.0, max_rate_per_15s=3)
        # Doit contenir au maximum 3 mots pour 15s
        self.assertLessEqual(len(res), 3)
        self.assertGreaterEqual(len(res), 2)
        # Les mots retenus doivent être des mots marquants
        word_texts = [w_text for _, w_text in res]
        self.assertTrue(any(w in word_texts for w in ["grind?", "pursuit.", "hundred", "million", "sucks."]))

    def test_identify_accent_words_digits_and_punct(self):
        from tools.subtitles import identify_accent_words

        # Test sur chiffre
        chunk_num = [{"word": "she"}, {"word": "won"}, {"word": "1000$"}]
        self.assertEqual(identify_accent_words(chunk_num), {2})

        # Test sur ponctuation forte
        chunk_punct = [{"word": "why"}, {"word": "not?"}]
        self.assertEqual(identify_accent_words(chunk_punct), {1})

        # Test sur mot-clé de chute (hors stop-words)
        chunk_content = [{"word": "un"}, {"word": "grand"}, {"word": "secret"}]
        self.assertEqual(identify_accent_words(chunk_content), {2})

    def test_generate_ass_gadzhi_times(self):
        dummy_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 6.0,
                    "text": "The difference between success and failure is discipline.",
                    "words": [
                        {"word": "The", "start": 0.1, "end": 0.3},
                        {"word": "difference", "start": 0.35, "end": 0.9},
                        {"word": "between", "start": 0.95, "end": 1.4},
                        {"word": "success", "start": 1.8, "end": 2.2},
                        {"word": "and", "start": 2.25, "end": 2.5},
                        {"word": "failure!", "start": 3.2, "end": 3.8},
                        {"word": "is", "start": 4.2, "end": 4.4},
                        {"word": "discipline.", "start": 4.5, "end": 5.2},
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_generated_gadzhi_times.ass")
        path = generate_subtitles_ass(
            transcript_path=dummy_transcript,
            clip_start=0.0,
            clip_end=6.0,
            output_ass_path=out_ass,
            template="gadzhi_times",
            layout_mode="full"
        )

        self.assertTrue(Path(path).exists())
        content = Path(path).read_text(encoding="utf-8")
        
        # Style Header : Inter Bold avec taille 102
        self.assertIn("Inter Bold", content)
        self.assertIn(",102,", content)
        
        # Hook 3 mots compact en léger décalage ("The" droite fs85, "difference" gauche fs145 descente 30px, "between" droite fs85)
        self.assertIn(r"\pos(580,985)\fad(100,0)\fnTimes New Roman\fs85\b0}The", content)
        self.assertIn(r"\move(500,1025,500,1055,0,300)\fnInter Bold\fs145\b1}difference", content)
        self.assertIn(r"\pos(580,1125)\fad(100,0)\fnTimes New Roman\fs85\b0}between", content)
        
        # Mot accentué isolé en Times New Roman plus grand (190px) avec descente fluide 50px (320ms)
        self.assertIn("Times New Roman", content)
        self.assertIn(r"\fs190", content)
        self.assertIn(r"\move(540,1120,540,1170,0,320)", content)
        
        Path(out_ass).unlink(missing_ok=True)

    def test_gadzhi_times_does_not_force_narrative_opening(self):
        # Vérifie que les débuts narratifs ordinaires (ex: "In the mid-1990s") ne sont PAS forcés en hook 3 mots
        narrative_transcript = {
            "segments": [
                {
                    "start": 0.0,
                    "end": 4.0,
                    "text": "In the mid 1990s there was a student",
                    "words": [
                        {"word": "In", "start": 0.1, "end": 0.3},
                        {"word": "the", "start": 0.35, "end": 0.5},
                        {"word": "mid", "start": 0.55, "end": 0.8},
                        {"word": "1990s", "start": 0.85, "end": 1.4},
                        {"word": "there", "start": 1.5, "end": 1.7},
                        {"word": "was", "start": 1.75, "end": 1.9},
                        {"word": "a", "start": 1.95, "end": 2.1},
                        {"word": "student", "start": 2.2, "end": 2.8},
                    ]
                }
            ]
        }

        out_ass = Path("temp/test_narrative_gadzhi.ass")
        path = generate_subtitles_ass(
            transcript_path=narrative_transcript,
            clip_start=0.0,
            clip_end=4.0,
            output_ass_path=out_ass,
            template="gadzhi_times",
            layout_mode="full"
        )

        content = Path(path).read_text(encoding="utf-8")
        # Ne doit JAMAIS contenir "the" isolé en taille géante ou en hook
        self.assertNotIn(r"\move(500,1025,500,1055,0,300)", content)
        self.assertNotIn(r"\fs145\b1}the", content)
        Path(out_ass).unlink(missing_ok=True)

if __name__ == "__main__":
    unittest.main()
