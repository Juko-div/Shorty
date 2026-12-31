"""Who the framer shows, on shots described by hand. No video and no detector, except in the last test."""
import subprocess
import tempfile
import unittest
from pathlib import Path

from tools.decide.footage import Face, Footage
from tools.decide.framer import Framer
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
        return shot

    def test_a_person_in_the_middle_keeps_the_frame_of_the_camera(self):
        self.assertEqual((self.only(face(960))["frame"], self.only(face(1010))["x"]), ("focus", 0.5))

    def test_a_person_on_a_side_is_centred(self):
        self.assertAlmostEqual(self.only(face(1500))["x"], 1500 / 1920, places=4)

    def test_two_people_are_shown_one_above_the_other(self):
        shot = self.only(face(500), face(1400))
        self.assertEqual(shot["frame"], "areas")
        for area, x in ((shot["top"], 500), (shot["bottom"], 1400)):
            self.assertTrue(area[0] < x - 94 and x + 94 < area[0] + area[2])
            self.assertAlmostEqual(area[2] / area[3], 1.125, delta=0.01)
        self.assertLessEqual(shot["top"][0] + shot["top"][2], shot["bottom"][0] + 2)

    def test_a_person_and_a_group(self):
        shot = self.only(face(400), face(1300, 240), face(1600, 235))
        self.assertEqual(shot["frame"], "areas")
        self.assertTrue(shot["bottom"][0] < 1300 < shot["bottom"][0] + shot["bottom"][2])

    def test_somebody_from_behind_or_cut_never_takes_a_half(self):
        for hidden in (face(500, 320, eyes=SIDE), face(60, 320, edge=0.05)):
            shot = self.only(hidden, face(1400))
            self.assertEqual((shot["frame"], round(shot["x"] * 1920)), ("focus", 1400))

    def test_two_profiles_who_look_at_each_other_are_both_shown(self):
        self.assertEqual(self.only(face(500, eyes=SIDE), face(1400, eyes=SIDE))["frame"], "areas")

    def test_without_a_face_or_too_close_the_whole_picture_is_shown(self):
        self.assertEqual(self.only()["frame"], "wide")
        self.assertEqual(self.only(face(960, 900))["frame"], "wide")

    def test_a_square_is_never_split(self):
        self.assertAlmostEqual(self.only(face(500, 300), face(1400), ratio=1)["x"], 500 / 1920, places=4)
        both = self.only(face(700), face(1200), ratio=4 / 3)
        self.assertEqual((both["frame"], both["x"]), ("focus", 0.5))
        self.assertEqual(self.only(face(500, 300), face(1400), split=False)["frame"], "focus")


class Moves(unittest.TestCase):
    def test_small_moves_do_not_move_the_frame(self):
        self.assertNotIn("track", Framer(footage((3, lambda time: [face(1400 + 40 * (int(time * 4) % 2))]))).shots()[0])

    def test_the_frame_follows_without_a_jump(self):
        shot, = Framer(footage((6, lambda time: [face(500 + 150 * time)]))).shots()
        points = shot["track"]
        self.assertLess(len(points), 20)
        for (before, x), (after, further) in zip(points, points[1:]):
            self.assertTrue(0 <= further - x <= 0.1 * (after - before))  # The person moves by 0.078 of the width each second.
        for time, x in points[1:-1]:
            self.assertLess(abs(x * 1920 - 500 - 150 * time), 200)

    def test_a_sweeping_camera_never_gives_two_halves(self):
        seen = footage((1, [face(960)]), (3, [face(500, 300), face(1400, 290)]), moving=(1,))
        self.assertNotIn("areas", [shot["frame"] for shot in Framer(seen).shots()])

    def test_a_long_shot_follows_the_best_subject(self):
        def seen(time):
            return [face(500, 260), face(1500, 150)] if time < 5 else [face(1500, 270)]
        shots = Framer(footage((10, seen))).shots()
        self.assertEqual([round(shot["x"], 2) for shot in shots], [0.26, 0.78])
        self.assertAlmostEqual(shots[0]["end"], 5, delta=0.3)


class Cuts(unittest.TestCase):
    def test_shots_follow_each_other_up_to_the_end(self):
        shots = Framer(footage((2, [face(500)]), (2, [face(1500)]), (1, []))).shots()
        self.assertEqual([shot["frame"] for shot in shots], ["focus", "focus", "wide"])
        self.assertEqual((shots[0]["start"], shots[-1]["end"]), (0, 5))
        self.assertTrue(all(before["end"] == after["start"] for before, after in zip(shots, shots[1:])))

    def test_two_shots_framed_alike_are_one(self):
        self.assertEqual(len(Framer(footage((2, [face(960)]), (2, [face(950)]))).shots()), 1)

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
