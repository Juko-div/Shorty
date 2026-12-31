"""The limits of a passage never cut a word, nor let in a piece of the sentence beside it."""
import unittest
from unittest.mock import patch

from tools import clip_boundaries

WORDS = [("really", 159.22, 159.42), ("comfortable.", 159.46, 159.92), ("I", 160.24, 160.28), ("get", 160.34, 160.58), ("it.", 160.7, 161.1),
         ("Like", 161.3, 161.6)]


def transcript(source):
    return {"source": source, "language": "en", "segments": [{"words": [dict(word=word, start=start, end=end) for word, start, end in WORDS]}]}


class Limits(unittest.TestCase):
    def resolve(self, start, end, source="elevenlabs", heard=()):
        with patch.object(clip_boundaries, "_read_window", return_value=list(heard)) as listened:
            found = clip_boundaries.resolve_clip_boundaries("x.mp4", start, end, transcript(source), 200.0)
        return found, listened.called

    def test_a_sure_transcript_is_believed_without_listening_again(self):
        self.assertEqual(self.resolve(160.10, 161.2), ((160.1, 161.2, {"start": "transcript", "end": "transcript"}), False))

    def test_a_word_cut_in_two_is_made_whole(self):
        (start, end, _), _ = self.resolve(160.25, 160.95)
        self.assertEqual((start, end), (160.2, 161.16))

    def test_the_neighbours_stay_outside(self):
        (start, end, _), _ = self.resolve(159.85, 161.4)
        self.assertEqual((start, end), (159.94, 161.28))

    def test_a_mistake_of_the_local_model_cannot_let_a_word_in(self):
        heard = [("I", 159.5, 159.6, 0.9), ("get", 160.3, 160.5, 0.9), ("it.", 160.7, 161.1, 0.9)]
        (start, _, notes), listened = self.resolve(160.10, 161.2, "youtube_captions", heard)
        self.assertEqual((listened, notes["start"]), (True, "aligned"))
        self.assertEqual(start, 159.94)
        self.assertEqual(self.resolve(160.10, 161.2, "youtube_captions")[0][:2], (160.1, 161.2))


if __name__ == "__main__":
    unittest.main()
