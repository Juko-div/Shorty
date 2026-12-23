import sys
import unittest
from types import SimpleNamespace
from unittest.mock import Mock, call, patch

from tools import podcast, reframer


def detection(x, y=.4, area=12000):
    return {"cx": x * 1920, "cy": y * 1080, "area": area}


class FaceObservationTests(unittest.TestCase):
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
