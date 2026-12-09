import unittest

from tools.podcast import plan_shot_intervals


def turns(*entries):
    return [{"speaker": who, "start": start, "end": end, "words": words} for who, start, end, words in entries]


class PodcastFraming(unittest.TestCase):
    def test_single_word_does_not_open_split_even_when_lengthened(self):
        shots = [{"start": 0, "end": 7, "faces": [0.25, 0.75]}]
        dialogue = turns(("A", 0, 2, 5), ("B", 2, 3.3, 1), ("A", 3.3, 6, 5))
        plan = plan_shot_intervals(shots, dialogue, [])
        self.assertEqual([span["frame"] for span in plan], ["wide"])

    def test_dialogue_stays_in_one_split(self):
        shots = [{"start": 0, "end": 10, "faces": [0.25, 0.75]}]
        dialogue = turns(("A", 0, 1.4, 4), ("B", 1.4, 2.8, 4), ("A", 2.8, 4.2, 4),
                         ("B", 4.2, 5.6, 4), ("A", 5.6, 7, 4), ("B", 7, 8.4, 4))
        splits = [span for span in plan_shot_intervals(shots, dialogue, []) if span["frame"] == "split"]
        self.assertEqual(len(splits), 1)
        self.assertEqual(splits[0]["reason"], "Échange rapide")
        self.assertGreater(splits[0]["end"], 7.0)

    def test_dialogue_across_source_cut_is_one_zone(self):
        shots = [{"start": 0, "end": 2.5, "faces": [0.25, 0.75]},
                 {"start": 2.5, "end": 7, "faces": [0.25, 0.75]}]
        dialogue = turns(("A", 0, 2, 5), ("B", 2.8, 4.2, 4), ("A", 4.5, 6.7, 5))
        splits = [span for span in plan_shot_intervals(shots, dialogue, []) if span["frame"] == "split"]
        self.assertEqual(len(splits), 1)
        self.assertLess(splits[0]["start"], 2.5)
        self.assertGreater(splits[0]["end"], 4.5)

    def test_keeps_speaker_above_graphic_on_either_side(self):
        for x in (0.23, 0.77):
            with self.subTest(x=x):
                shot = {"start": 0, "end": 3, "faces": [x], "illustration_seam": 0.5}
                default = plan_shot_intervals([shot], [], [])
                self.assertEqual(default[0]["frame"], "focus")
                self.assertEqual(default[0]["x"], x)
                plan = plan_shot_intervals([shot], [], [], preserve_illustrations=True)
                self.assertEqual(plan[0]["frame"], "panels")
                self.assertEqual(plan[0]["x"], x)

    def test_overlap_does_not_keep_split_until_end_of_monologue(self):
        shots = [{"start": 0, "end": 21, "faces": [0.25, 0.75]}]
        dialogue = turns(("A", 0, 20, 42), ("B", 4, 5, 3))
        splits = [span for span in plan_shot_intervals(shots, dialogue, []) if span["frame"] == "split"]
        self.assertEqual(len(splits), 1)
        self.assertLess(splits[0]["end"], 6)

    def test_long_solo_gets_one_brief_reaction_only_when_listener_visible(self):
        dialogue = turns(("A", 0, 15, 24))
        two_faces = [{"start": 0, "end": 16, "faces": [0.25, 0.75]}]
        solo = [{"start": 0, "end": 16, "faces": [0.25]}]
        plan = plan_shot_intervals(two_faces, dialogue, [])
        self.assertEqual([span["frame"] for span in plan], ["wide", "split", "wide"])
        self.assertAlmostEqual(plan[1]["end"] - plan[1]["start"], 2.4)
        self.assertEqual([span["frame"] for span in plan_shot_intervals(solo, dialogue, [])], ["focus"])


class AutomaticFaceFraming(unittest.TestCase):
    def test_solo_group_and_object_are_mapped_without_audio(self):
        from tools.podcast import plan_face_intervals

        track = [[0.4, 0.23], [1.4, 0.4]]
        shots = [
            {"start": 0, "end": 2, "faces": [0.23], "track": track},
            {"start": 2, "end": 4, "faces": [0.23, 0.75]},
            {"start": 4, "end": 6, "faces": []},
        ]
        plan = plan_face_intervals(shots)
        self.assertEqual([interval["frame"] for interval in plan], ["focus", "wide"])
        self.assertEqual(plan[0]["track"], track)
        self.assertEqual((plan[1]["start"], plan[1]["end"]), (2, 6))
