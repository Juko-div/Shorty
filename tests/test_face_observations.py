import sys
import unittest
from fractions import Fraction
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from tools import face_tracks, podcast, reframer
from tools.engine.face_observations import Face, FaceObservation
from tools.engine.framing import plan_from_observations


def sample(time, *faces):
    return FaceObservation(time, tuple(Face(*face) for face in faces))


def detection(x, y=.4, area=12000):
    return {"cx": x * 1920, "cy": y * 1080, "area": area}


class FaceObservationTests(unittest.TestCase):
    def test_same_observations_reproduce_old_solo_and_duo_trajectories(self):
        samples = (
            sample(0),
            sample(.25, (.25, .4, 100), (.5, .4, 120), (.75, .6, 200)),
            sample(.5, (.26, .41, 220), (.74, .59, 100)),
            sample(.75, (.31, .45, 250), (.69, .55, 110)),
            sample(1, (.5, .5, 600)),
            sample(1.25, (.4, .5, 90), (.95, .9, 300)),
            sample(1.5, (.39, .49, 125), (.63, .56, 230)),
        )
        expected_solo = {
            "version": 1,
            "tracks": {"solo": [
                [0, .75, .6], [.51, .75, .6], [.75, .717, .5725],
                [1, .59765, .53263], [1.25, .48894, .51468], [1.5, .43452, .50111],
            ]},
            "layouts": [[0, "solo"]], "overrides": {}, "samples": 7,
            "missed": {"solo": 1},
        }
        expected_duo = {
            "version": 1,
            "tracks": {
                "left": [
                    [0, .25, .4], [.51, .25, .4], [.75, .283, .4275],
                    [1.01, .283, .4275], [1.25, .34735, .46737], [1.5, .37081, .47982],
                ],
                "right": [
                    [0, .75, .6], [.51, .75, .6], [.75, .717, .5725],
                    [1.26, .717, .5725], [1.5, .66915, .56563],
                ],
            },
            "layouts": [[0, "duo"]], "overrides": {}, "samples": 7,
            "missed": {"left": 2, "right": 3},
        }
        self.assertEqual(plan_from_observations(samples, duo=False), expected_solo)
        self.assertEqual(plan_from_observations(samples, duo=True), expected_duo)
        self.assertEqual(plan_from_observations(samples, duo=False), expected_solo)
        with patch("tools.face_tracks.collect_observations", return_value=samples) as collect:
            self.assertEqual(face_tracks.observe(Path("source.mp4"), 10, 2, True), expected_duo)
        collect.assert_called_once_with(Path("source.mp4"), 10, 2)

    def test_empty_and_ambiguous_observations(self):
        with self.assertRaisesRegex(ValueError, "Visage non"):
            plan_from_observations((sample(0), sample(.24)), duo=False)
        for samples in (
            (),
            (sample(0, (.45, .4, 100), (.55, .4, 200)),),
            (sample(0, (.25, .4, 100), (.5, .4, 120), (.75, .4, 200)),),
        ):
            with self.subTest(samples=samples), self.assertRaisesRegex(ValueError, "distincts"):
                plan_from_observations(samples, duo=True)

    def test_collect_once_then_resolve_both_layouts(self):
        container = Mock()
        stream = SimpleNamespace(start_time=100, time_base=Fraction(1, 100))
        container.streams = SimpleNamespace(video=[stream])
        container.decode.return_value = [
            Mock(pts=pts, width=960, height=540) for pts in (None, 199, 200, 223, 224, 248, 250)
        ]
        av = Mock()
        av.open.return_value.__enter__ = Mock(return_value=container)
        av.open.return_value.__exit__ = Mock(return_value=False)
        detector = Mock()
        detector.detect.return_value = (None, "raw")
        source = Path("source.mp4")
        with patch.dict(sys.modules, {"av": av}), patch(
            "config.DEFAULT_YUNET_MODEL",
        ) as model, patch("tools.face_tracks.get_video_metadata", return_value={}), patch.object(
            reframer, "_get_yunet_detector", return_value=detector,
        ) as load_detector, patch.object(
            reframer, "filter_valid_human_faces",
            return_value=[detection(.75, .6, 20000), detection(1.05), detection(.25, .4)],
        ) as valid:
            model.is_file.return_value = True
            observations = face_tracks.collect_observations(source, 1, .5)
        av.open.assert_called_once_with(str(source))
        container.seek.assert_called_once_with(200, stream=stream)
        container.decode.assert_called_once_with(video=0)
        self.assertEqual(detector.detect.call_count, 3)
        valid.assert_called_with("raw", 640, 360, 1920, 1080)
        self.assertEqual(load_detector.call_count, 3)
        self.assertEqual([row.time for row in observations], [0, .24, .48])
        self.assertEqual(observations[0].faces, (Face(.25, .4, 12000), Face(.75, .6, 20000)))
        self.assertEqual(plan_from_observations(observations, duo=False)["tracks"],
                         {"solo": [[0, .75, .6]]})
        self.assertEqual(plan_from_observations(observations, duo=True)["tracks"],
                         {"left": [[0, .25, .4]], "right": [[0, .75, .6]]})

    def test_podcast_preserves_sample_quorum_tracks_and_illustration(self):
        cv2 = Mock(CAP_PROP_POS_MSEC=0)
        cap = cv2.VideoCapture.return_value
        cap.read.return_value = (True, SimpleNamespace(shape=(540, 960, 3)))
        detector = Mock()
        detector.detect.return_value = (None, "raw")
        faces = [
            [detection(.2)], [detection(.4)], [detection(.27), detection(.71)], [detection(1.05)],
            [detection(.7), detection(.2)], [detection(.22), detection(.72)],
            [detection(.6)], [detection(.74), detection(.24)],
        ]
        with patch.dict(sys.modules, {"cv2": cv2}), patch(
            "config.DEFAULT_YUNET_MODEL",
        ) as model, patch.object(reframer, "_get_yunet_detector", return_value=detector), patch.object(
            reframer, "filter_valid_human_faces", side_effect=faces,
        ) as valid, patch("tools.podcast._source_layout", return_value=("side_by_side", .52)):
            model.is_file.return_value = True
            shots = podcast.observe_shots("source.mp4", 10, 18, [0, 4, 8],
                                          preserve_illustrations=True)
        valid.assert_has_calls([call("raw", 640, 360, 1920, 1080)] * 8)
        cap.release.assert_called_once_with()
        self.assertEqual(shots, [
            {"start": 0, "end": 4, "faces": [.4], "illustration_seam": .52,
             "track": [[.286, .2], [1.429, .4], [3.714, 1.05]]},
            {"start": 4, "end": 8, "faces": [.22, .72], "track": []},
        ])
