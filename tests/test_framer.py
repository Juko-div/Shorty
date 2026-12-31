"""Who the framer shows, on shots described by hand. No video and no detector, except in the last test."""
import subprocess
import tempfile
import unittest
from pathlib import Path

import numpy as np

from tools.decide.footage import Face, Footage
from tools.decide.framer import Framer
from tools.decide.speaking import Listener, features, scores
from tools.ffmpeg import get_ffmpeg_exe

FPS = 24
AHEAD, SIDE = 0.45, 0.1  # Distance between the eyes, of a face seen from the front and from the side.


def face(x, height=250, eyes=AHEAD, edge=2.0, y=400):
    return Face(x, y, height * 0.75, height, eyes, edge)


def footage(*shots, moving=()):
    """Each shot is (seconds, faces), where faces is a list, or a function of the time."""
    changes, faces, divided = [], {}, {}
    for index, (seconds, seen) in enumerate(shots):
        first = len(changes)
        for number in range(round(seconds * FPS)):
            changes.append(60.0 if index and not number else 12.0 if index in moving else 0.5)
            if number % 6 == 0:
                faces[first + number] = seen(number / FPS) if callable(seen) else list(seen)
                divided[first + number] = False
    return Footage(1920, 1080, FPS, changes, faces, divided)


class WhoIsShown(unittest.TestCase):
    def only(self, *seen, seconds=2, **options):
        shot, = Framer(footage((seconds, seen)), **options).shots()
        self.assertEqual(shot["frame"], "focus")
        return round(shot["x"] * 1920)

    def test_somebody_in_the_middle_keeps_the_frame_there(self):
        self.assertEqual((self.only(face(960)), self.only(face(1050)), self.only(face(860))), (960, 960, 960))

    def test_the_middle_stays_for_somebody_as_close_as_the_others(self):
        self.assertEqual(self.only(face(980, 240), face(1600, 270)), 960)
        self.assertEqual(self.only(face(980, 260, eyes=SIDE), face(1600, 250)), 960)

    def test_the_middle_never_cuts_the_subject_in_two(self):
        self.assertEqual(self.only(face(690, 300), face(1100, 230)), 690)

    def test_an_empty_middle_sends_the_frame_to_the_person(self):
        self.assertEqual((self.only(face(1500)), self.only(face(400))), (1500, 400))

    def test_somebody_much_closer_on_a_side_wins_over_the_middle(self):
        self.assertEqual(self.only(face(960, 100), face(1500, 280)), 1500)

    def test_with_nobody_anywhere_the_frame_stays_in_the_middle(self):
        self.assertEqual(self.only(), 960)

    def test_two_people_are_never_split(self):
        self.assertEqual(self.only(face(500, 280), face(1400, 250)), 500)
        self.assertEqual(self.only(face(500, 280, eyes=SIDE), face(1400, 250)), 1400)

    def test_two_people_share_the_picture_when_asked(self):
        seen = footage((2, [face(500, 280), face(1400, 250)]), (2, [face(900, 280), face(1100, 250)]), (2, [face(500, 280, eyes=SIDE), face(1400, 250)]))
        both, close, hidden = Framer(seen, split=True).shots()
        self.assertEqual((both["frame"], close["frame"], hidden["frame"]), ("areas", "focus", "focus"))
        for area, x in ((both["top"], 500), (both["bottom"], 1400)):
            self.assertTrue(area[0] < x - 94 and x + 94 < area[0] + area[2])
            self.assertAlmostEqual(area[2] / area[3], 1.125, delta=0.01)

    def test_somebody_who_speaks_is_followed_even_from_far_away(self):
        crowd = [face(x, 60) for x in (200, 700, 950, 1700)]
        self.assertEqual(self.only(*crowd), 960)
        self.assertEqual(self.only(*crowd[:3], crowd[3]._replace(voice=2.5)), 1616)

    def test_the_one_who_speaks_is_shown(self):
        self.assertEqual(self.only(face(500, 260), face(1400, 250)._replace(voice=3.0)), 1400)

    def test_a_face_cut_by_the_edge_is_left_for_another(self):
        self.assertEqual(self.only(face(60, 320, edge=0.05)._replace(voice=3.0), face(1400, 200)), 1400)

    def test_many_people_from_far_away(self):
        crowd = [face(x, 60) for x in (200, 400, 1100, 1700)]
        self.assertEqual(self.only(*crowd), 960)
        self.assertEqual(self.only(*[face(x, 60) for x in (100, 200, 300, 1500)]), 1500)
        self.assertEqual(self.only(*[face(x, 60) for x in (100, 200, 700)], face(1300, 70)), 1300)  # The middle holds only a table.

    def test_two_pictures_side_by_side_are_not_crossed(self):
        seen = footage((2, [face(700, 280), face(1500, 250)]))
        seen.divided = dict.fromkeys(seen.divided, True)
        shot, = Framer(seen).shots()
        self.assertLessEqual(shot["x"] * 1920 + 1080 * 9 / 16 / 2, 960.1)

    def test_the_frame_moves_a_little_rather_than_cut_a_neighbour(self):
        place = self.only(face(1300, 250)._replace(voice=3.0), face(1000, 230))
        self.assertGreater(abs(abs(1000 - place) - 1080 * 9 / 16 / 2), 230 * 0.75 * 0.45 - 1)  # Whole, or outside.
        self.assertLess(abs(place - 1300), 160)

    def test_the_last_one_who_spoke_keeps_the_frame(self):
        def seen(time):
            return [face(500)._replace(voice=3.0 * (time < 3)), face(1400, 290)]
        self.assertEqual(len(Framer(footage((7, seen))).shots()), 1)

    def test_a_square_follows_the_same_person(self):
        self.assertEqual(self.only(face(500, 300), face(1500, 200), ratio=1), 540)


class Moves(unittest.TestCase):
    def test_small_moves_do_not_move_the_frame(self):
        self.assertNotIn("track", Framer(footage((3, lambda time: [face(1400 + 40 * (int(time * 4) % 2))]))).shots()[0])

    def test_the_frame_leaves_the_middle_only_when_the_person_does(self):
        shot, = Framer(footage((6, lambda time: [face(960 + 130 * time)]))).shots()
        points = shot["track"]
        self.assertAlmostEqual(points[0][1], 0.5, delta=0.02)
        for (before, x), (after, further) in zip(points, points[1:]):
            self.assertTrue(0 <= further - x <= 0.1 * (after - before))
        for time, x in points:
            self.assertLess(abs(x * 1920 - 960 - 130 * time), 260)

    def test_a_camera_that_turns_fast_does_not_lose_the_person(self):
        shot, = Framer(footage((4, lambda time: [face(500 + 900 * min(1, max(0, time - 1.5)))]))).shots()
        points = shot["track"]
        for time in np.arange(0, 3.9, 0.125):
            x = np.interp(time, [point[0] for point in points], [point[1] for point in points]) * 1920
            self.assertLess(abs(x - (500 + 900 * min(1, max(0, time - 1.5)))), 240)

    def test_a_long_shot_follows_the_best_subject(self):
        def seen(time):
            return [face(500, 260), face(1500, 150)] if time < 5 else [face(1500, 270)]
        shots = Framer(footage((10, seen))).shots()
        self.assertEqual([round(shot["x"], 2) for shot in shots], [0.26, 0.78])
        self.assertAlmostEqual(shots[0]["end"], 5, delta=0.3)

    def test_nobody_is_changed_for_a_moment(self):
        shots = Framer(footage((8, lambda time: [face(500, 260), face(1500, 250)._replace(voice=3.0 * (3 < time < 3.6))]))).shots()
        self.assertEqual(len(shots), 1)


class Voices(unittest.TestCase):
    def test_the_one_who_speaks_wins_over_somebody_silent_in_the_middle(self):
        shot, = Framer(footage((3, [face(960, 270), face(1600, 200)._replace(voice=3.0)]))).shots()
        self.assertEqual(round(shot["x"] * 1920), 1600)

    def test_the_frame_goes_from_one_voice_to_the_other(self):
        def seen(time):
            return [face(500)._replace(voice=3.0 * (time < 3)), face(1400)._replace(voice=3.0 * (time >= 3))]
        shots = Framer(footage((7, seen))).shots()
        self.assertEqual([round(shot["x"] * 1920) for shot in shots], [500, 1400])
        self.assertAlmostEqual(shots[0]["end"], 3, delta=0.3)

    def test_a_face_alone_is_not_listened_to(self):
        listener = Listener(25)
        for number in range(50):
            listener.see(number, np.zeros((540, 960, 3), np.uint8), 0)
            if number % 6 == 0:
                listener.look(number, 540, [(400, 200, 60)])
        self.assertEqual((listener.speaking("absent.mp4", 0, 2), len(listener.done[0]["crops"])), ({}, 49))

    def test_the_model_reads_faces_and_sound(self):
        sound = np.random.default_rng(1).normal(0, 3000, 32000)
        self.assertEqual(features(sound).shape, (199, 13))
        self.assertEqual(len(scores(sound, np.zeros((50, 112, 112), np.uint8), 0)), 49)


class Cuts(unittest.TestCase):
    def test_shots_follow_each_other_up_to_the_end(self):
        shots = Framer(footage((2, [face(500)]), (2, [face(1500)]), (1, []))).shots()
        self.assertEqual([shot["frame"] for shot in shots], ["focus"] * 3)
        self.assertEqual((shots[0]["start"], shots[-1]["end"]), (0, 5))
        self.assertTrue(all(before["end"] == after["start"] for before, after in zip(shots, shots[1:])))

    def test_each_shot_of_the_camera_can_be_changed_alone(self):
        self.assertEqual(len(Framer(footage((2, [face(960)]), (2, [face(950)]))).shots()), 2)

    def test_a_cut_on_the_first_pictures_is_seen(self):
        for count in range(1, 7):
            with self.subTest(count=count):
                shots = Framer(footage((count / FPS, [face(500)]), (2, [face(1500)]))).shots()
                self.assertEqual([round(shot["end"] * FPS + 0.5) for shot in shots[:-1]], [count])
                self.assertEqual(shots[-1]["x"], round(1500 / 1920, 5))

    def test_the_frame_changes_with_the_camera_wherever_the_clip_starts(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "cut.mp4")
            subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=640x360:r=25:d=2", "-f", "lavfi", "-i",
                            "color=c=blue:s=640x360:r=25:d=2", "-filter_complex", "[0][1]concat=n=2", "-c:v", "libx264", str(path)],
                           check=True, stdin=subprocess.DEVNULL)
            for part in (0, 0.2, 0.45, 0.6, 0.9):  # The clip starts between two pictures of the source.
                start = 0.8 + part / 25
                shots = Framer(Footage.read(path, start, start + 2)).shots()
                with self.subTest(part=part):
                    self.assertEqual(len(shots), 2)
                    first = (50 - np.ceil(start * 25 - 1e-6)) / 25  # First blue picture, on the clock of the clip.
                    self.assertTrue(first - 0.04 < shots[1]["start"] <= first, (shots[1]["start"], first))

    def test_the_first_picture_of_a_shot_is_never_left_to_the_one_before(self):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "cut.mp4")
            subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=red:s=640x360:r=30:d=1.5", "-f", "lavfi", "-i",
                            "color=c=blue:s=640x360:r=30:d=1.5", "-filter_complex", "[0][1]concat=n=2", "-c:v", "libx264", str(path)],
                           check=True, stdin=subprocess.DEVNULL)
            seen = Footage.read(path, 0.5, 2.5)
        self.assertEqual((seen.count, seen.shots()), (60, [(0, 30), (30, 60)]))
        shots = Framer(Footage(1920, 1080, 30, seen.changes, {number: [face(500 if number < 30 else 1500)] for number in seen.faces}, seen.divided)).shots()
        self.assertTrue(29 / 30 < shots[1]["start"] < 1)


if __name__ == "__main__":
    unittest.main()
