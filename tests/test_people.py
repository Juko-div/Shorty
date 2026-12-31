"""Who comes first in the frame, on invented faces. The model itself is not needed here."""
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from tests.test_framer import SIDE, face, footage
from tools.commands import campaign_run
from tools.decide import people
from tools.decide.framer import Framer
from tools.decide.speaking import Listener


def views(person, count, spread=0.05):
    """Signatures of one person, all a little different."""
    middle = np.random.default_rng(person).normal(size=128)
    found = middle / np.linalg.norm(middle) + np.random.default_rng(100 + person).normal(scale=spread, size=(count, 128))
    return found / np.linalg.norm(found, axis=1)[:, None]


class WhoIsWho(unittest.TestCase):
    def test_the_faces_of_each_person_are_put_together(self):
        groups = people.together(np.vstack([views(1, 6), views(2, 9), views(3, 2)]))
        self.assertEqual([sorted(group) for group in groups], [list(range(6, 15)), list(range(6))])  # Seen twice only: left out.
        self.assertEqual(people.together(np.zeros((0, 128))), [])

    def test_a_face_is_ranked_and_a_doubt_stays_a_doubt(self):
        one, other, stranger = (views(number, 4) for number in (1, 2, 3))
        known = people.Gallery(np.array([one[0], other[0]]), ("mads", "rebecca"), frozenset({"mads"}))
        self.assertEqual([known.rank(seen) for seen in (one, other, stranger, [])], [1.0, 0.0, people.DOUBT, people.DOUBT])

    def test_a_small_group_without_a_name_can_be_anybody(self):
        known = {"first": ["mads"], "people": [{"number": number, "views": seen, "name": name, "face": views(number, 1)[0].tolist()}
                                               for number, seen, name in ((1, 300, None), (2, 5, "Mads"), (3, 5, None))]}
        with tempfile.NamedTemporaryFile() as source, patch.object(people, "load", return_value=known), patch.object(people, "KEPT", Path(tempfile.gettempdir())):
            self.assertEqual(people.gallery(source.name).persons, ("1", "mads", None))

    def test_a_short_source_is_read_more_closely(self):
        for duration, keys, expected in ((60, 6, [None, 2.0]), (2700, 1100, [None]), (2700, 30, [None, 0.5]), (400, 50, [None, 1.0])):
            rates = []

            def pictures(source, rate=None):
                rates.append(rate)
                return [np.zeros((8, 8, 3), np.uint8)] * keys
            with patch.object(people, "_pictures", pictures), patch.object(people, "get_video_metadata", return_value={"duration": duration}), \
                    patch.object(people, "face_detector") as detector:
                detector.return_value.detect.return_value = (0, None)
                people._faces("video.mp4")
            self.assertEqual(rates, expected)

    def test_names_and_choices_are_kept_for_the_source(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(people, "KEPT", Path(folder, "people")):
            source = Path(folder, "episode.mp4")
            source.write_bytes(b"video")
            self.assertEqual((people.load(source), people.gallery(source), people.fingerprint(source)), (None, None, None))
            people._save(source, {"board": "board.jpg", "first": [], "people": [
                {"number": number, "views": 5, "name": None, "face": views(number, 1)[0].tolist()} for number in (1, 2, 3)]})
            self.assertIsNone(people.gallery(source))
            self.assertEqual(people.missing(source, ["Mads", "3"]), ["Mads"])
            people.tell(source, {"1": "Mads", "2": "Mads"}, ["mads"])  # The same person, from the front and from the side.
            self.assertEqual((people.gallery(source).first, people.missing(source, ["Mads"])), ({"mads"}, []))
            before = people.fingerprint(source)
            people.tell(source, first=["Mads", "3"])
            self.assertNotEqual(people.fingerprint(source), before)
            for wrong in ({"names": {"9": "Ellie"}}, {"first": ["Ellie"]}):
                with self.assertRaises(ValueError):
                    people.tell(source, **wrong)
            people.tell(source, first=[])
            self.assertIsNone(people.gallery(source))


class WhoComesFirst(unittest.TestCase):
    def only(self, *seen):
        shot, = Framer(footage((3, seen))).shots()
        return round(shot["x"] * 1920)

    def test_silent_they_win_over_somebody_else_who_speaks(self):
        self.assertEqual(self.only(face(500)._replace(voice=3.0), face(1500, 230)._replace(first=1.0)), 1500)

    def test_the_one_who_speaks_wins_among_them(self):
        self.assertEqual(self.only(face(500)._replace(first=1.0), face(1500)._replace(first=1.0, voice=3.0)), 1500)

    def test_the_closest_does_not_win_over_the_one_who_speaks_among_them(self):
        self.assertEqual(self.only(face(400, 300, eyes=SIDE)._replace(first=1.0), face(1500, 220)._replace(first=1.0, voice=2.3)), 1500)

    def test_the_middle_does_not_stay_on_somebody_else(self):
        self.assertEqual(self.only(face(960, 260), face(1600, 250)._replace(first=1.0)), 1600)

    def test_alone_somebody_else_is_shown(self):
        self.assertEqual(self.only(face(1500)), 1500)

    def test_tiny_in_the_background_they_do_not_take_the_frame(self):
        self.assertEqual(self.only(face(500, 280), face(1500, 85)._replace(first=1.0)), 500)

    def test_somebody_who_speaks_and_cannot_be_named_is_not_set_aside(self):
        unknown, silent = face(1500, eyes=SIDE)._replace(first=people.DOUBT), face(500, 230)._replace(first=1.0)
        self.assertEqual(self.only(silent, unknown._replace(voice=4.0)), 1500)
        self.assertEqual((self.only(silent, unknown), self.only(silent._replace(voice=4.0), unknown._replace(voice=4.0))), (500, 500))

    def test_each_followed_face_is_looked_at_from_time_to_time(self):
        listener, looks = Listener(24), 0
        for number in range(48):
            listener.see(number, np.zeros((540, 960, 3), np.uint8), 0)
            if number % 6 == 0:
                listener.look(number, 540, [(400, 200, 60), (700, 200, 60)])
                looks += len(list(listener.views(number, 12)))
        self.assertEqual(looks, 8)


class CampaignStep(unittest.TestCase):
    def advance(self, folder, profile, missing=(), planned=False):
        pack = Path(folder, "curation")
        pack.mkdir(exist_ok=True)
        Path(folder, "video.mp4").write_bytes(b"video")
        (pack / "request.json").write_text('{"source_sha256": "another"}', encoding="utf-8")
        if planned:
            (pack / "plan.json").write_text("{}", encoding="utf-8")
        job = {"source": "video", "video": str(Path(folder, "video.mp4"))}
        with patch.object(campaign_run, "people") as step:
            step.missing.return_value, step.load.return_value = list(missing), {"board": "board.jpg"}
            return campaign_run._advance(job, Path(folder), {"_file_path": "profile.json", **profile}, 1, lambda: None), step

    def test_the_step_runs_only_for_a_campaign_that_names_people(self):
        with tempfile.TemporaryDirectory() as folder:
            answer, step = self.advance(folder, {})
            self.assertEqual((answer["status"], "people" in answer, step.mock_calls), ("curation_requested", False, []))

    def test_people_are_named_before_the_clips_are_made(self):
        with tempfile.TemporaryDirectory() as folder:
            answer, _ = self.advance(folder, {"people_first": ["Mads"]}, missing=["Mads"])
            self.assertEqual((answer["status"], answer["people"]["to_name"]), ("curation_requested", ["Mads"]))
            answer, step = self.advance(folder, {"people_first": ["Mads"]}, missing=["Mads"], planned=True)
            self.assertEqual((answer["status"], step.tell.called), ("people_requested", False))
            with self.assertRaisesRegex(ValueError, "source a changé"):  # Everybody is named: the lot goes on.
                self.advance(folder, {"people_first": ["Mads"]}, planned=True)


if __name__ == "__main__":
    unittest.main()
