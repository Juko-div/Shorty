"""Regression tests exercise the actual production code, not copied algorithms."""

import unittest
from unittest.mock import patch, MagicMock
import numpy as np

from tools.editorial_subtitles import EditorialPlanner, EditorialSubtitleRenderer, FONT_DUBELLAY
from tools.editorial_plan import validate_editorial_plan
from tools.detector import find_punchy_start_point, detect_viral_segments, generate_hook_title
from tools.reframer import classify_speaker_pitch, calibrate_speakers_audio, track_active_speaker_two_shot, get_smart_reframing_filter


class TestQualityRegressions(unittest.TestCase):
    def test_podcast_titles_do_not_invent_entertainment(self):
        for text in (
            "Cannibalism took place. There's famine. It was horrible. And Hobbes saw the worst of humanity.",
            "If you cannot control something, don't let it worry you. Cheating is outside your control.",
            "What happens to marriage when cheating occurs?",
        ):
            words = [{"word": word, "start": i * 0.2} for i, word in enumerate(text.split())]
            title = generate_hook_title(words, genre="podcast")
            for invention in ("TASTE TEST", "RED-HANDED", "LIVE TV", "FIRST MILLION"):
                self.assertNotIn(invention, title)

    def test_business_keyword_does_not_invent_amount(self):
        for text in ("We bought a house.", "Our company faced a lawsuit.",
                     "The party was expensive.", "I dropped out of college.",
                     "Target charges for shelf placement."):
            words = [{"word": word, "start": i * 0.2} for i, word in enumerate(text.split())]
            title = generate_hook_title(words, genre="podcast")
            self.assertNotIn("$", title)
            self.assertNotIn("100M", title)

    def test_no_api_does_not_load_credentials(self):
        with patch.dict("os.environ", {"GEMINI_API_KEY": "not-a-real-key"}):
            self.assertIsNone(EditorialPlanner(use_api=False).api_key)

    def test_subjects_are_not_filler(self):
        for sentence in ("I lost everything.", "You need help.", "En France tout change."):
            words = [{"word": w, "start": i * 0.2, "end": (i + 1) * 0.2} for i, w in enumerate(sentence.split())]
            self.assertEqual(find_punchy_start_point(words), 0.0)

    def test_continuous_speech_does_not_force_flicker(self):
        text = "The entire modern world changes today. Money matters. Failure hurts. Truth wins."
        words = [{"word": w, "start": i * 0.3, "end": (i + 1) * 0.3} for i, w in enumerate(text.split())]
        plan = EditorialPlanner(use_api=False).plan_from_words_deterministic(words)
        effects = [w.get("animation") for s in plan["scenes"] for w in s.get("words", [])]
        self.assertNotIn("neon_flicker", effects)
        validate_editorial_plan(plan)

    def test_overloaded_zigzag_is_rejected(self):
        plan = {"scenes": [{"type": "zigzag", "start": 0, "end": 2,
                "amorce": [{"text": "We are a", "start": 0, "end": 0.5}],
                "hero": {"text": "GENERATION", "start": 0.5, "end": 2}}]}
        with self.assertRaisesRegex(ValueError, "two words"):
            validate_editorial_plan(plan)

    def test_scene_boundary_uses_next_scene(self):
        plan = {"scenes": [{"type": "narrative_flow", "start": i, "end": i + 1,
                "words": [{"text": str(i), "start": i, "end": i + 1}]} for i in range(2)]}
        self.assertEqual(EditorialSubtitleRenderer().get_frame_elements(plan, 1)[0][2], "1")

    def test_dubellay_and_no_zoom(self):
        plan = {"scenes": [{"type": "zigzag", "start": 0, "end": 2,
                "hero": {"text": "FAILURE", "start": 0, "end": 2},
                "resolution": {"font": "dubellay", "animation": "none",
                               "words": [{"text": "hurts", "start": 0.5, "end": 2}]}}]}
        element = EditorialSubtitleRenderer().get_frame_elements(plan, 0.5)[-1]
        self.assertEqual(element[3], FONT_DUBELLAY)
        self.assertEqual(element[9], 1.0)
        self.assertEqual(element[5][3], 255)
        self.assertFalse(element[7])

    def test_relationship_side_slide_is_not_bottom_rise(self):
        plan = {"scenes": [{"type": "narrative_flow", "start": 0, "end": 2,
                "words": [{"text": "Truth", "start": 0, "end": 2, "font": "relationship",
                           "animation": "side_slide", "blend_mode": "difference"}]}]}
        renderer = EditorialSubtitleRenderer()
        early = renderer.get_frame_elements(plan, 0)[0]
        late = renderer.get_frame_elements(plan, 1)[0]
        self.assertLess(early[0], late[0])
        self.assertEqual(early[1], late[1])

    def test_pitch_abstains_when_ambiguous(self):
        self.assertIsNone(classify_speaker_pitch(220, 0.9, 0, 0))
        self.assertIsNone(classify_speaker_pitch(220, 0.9, 215, 225))
        self.assertIsNone(classify_speaker_pitch(160, 0.9, 230, 110))
        self.assertEqual(classify_speaker_pitch(110, 0.9, 230, 110), "right")
        self.assertEqual(calibrate_speakers_audio("missing", 0, 1, [], audio=np.zeros(16000)), (0, 0))

    def test_real_tracker_starts_on_right_speaker(self):
        cap, detector = MagicMock(), MagicMock()
        cap.read.return_value = (True, np.zeros((36, 64, 3), dtype=np.uint8))
        detector.detect.return_value = (None, None)
        with patch("tools.reframer.extract_pitch_at_time", return_value=(110, 0.9)):
            segments = track_active_speaker_two_shot(cap, detector, 0, 3, 64, 36, 64, 36,
                         10, 16, 48, audio=np.ones(48000), left_pitch=230, right_pitch=110)
        self.assertEqual(segments, [(0.0, 3, 48)])

    def test_card_podcast_tracks_camera_cuts(self):
        with patch("tools.reframer.detect_camera_cuts_and_crops", return_value=[(0, 1, 0), (1, 2, 800)]) as tracker:
            graph, strategy = get_smart_reframing_filter("dummy", 0, 2, mode="card", is_podcast=True)
        tracker.assert_called_once()
        self.assertIn("multishot", strategy)
        self.assertIn("800", graph)

    def test_invalid_duration_is_rejected(self):
        transcript = {"words": [{"word": "money", "start": i, "end": i + 0.5} for i in range(30)]}
        with self.assertRaises(ValueError):
            detect_viral_segments(transcript, min_duration=40, max_duration=30)

    def test_resolution_anchor_does_not_move(self):
        plan = {"scenes": [{"type": "zigzag", "start": 0, "end": 2,
                "hero": {"text": "FAILURE", "start": 0, "end": 2},
                "resolution": {"font": "stix", "animation": "none", "words": [
                    {"text": "is", "start": 0.2, "end": 0.5},
                    {"text": "painful", "start": 0.5, "end": 2}]}}]}
        renderer = EditorialSubtitleRenderer()
        self.assertEqual(renderer.get_frame_elements(plan, 0.3)[-1][:2], renderer.get_frame_elements(plan, 0.8)[-1][:2])

    def test_no_caption_pixels_in_card_borders(self):
        from tools.editorial_subtitles import FONT_INTER_BOLD, COLOR_WHITE
        renderer = EditorialSubtitleRenderer()
        image, mask = renderer.render_elements([(0, 450, "TEST", FONT_INTER_BOLD, 85, COLOR_WHITE, -2, True)])
        self.assertIsNone(image.getchannel("A").crop((0, 0, 1080, 460)).getbbox())
        self.assertIsNone(image.getchannel("A").crop((0, 1460, 1080, 1920)).getbbox())

    def test_api_failure_requires_human_review(self):
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory, patch("config.DEFAULT_TEMP_DIR", Path(directory)):
            with self.assertRaisesRegex(RuntimeError, "Plan éditorial requis"):
                EditorialPlanner(use_api=False).plan_from_words([{"word": "Truth", "start": 0, "end": 1}])
            self.assertEqual(len(list(Path(directory).glob("editorial_review_*.json"))), 1)


if __name__ == "__main__":
    unittest.main()
