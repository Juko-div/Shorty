from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock, patch

from tools.probe_cache import measure
from tools.qa import audit_export_clip


class ProbeCacheTests(TestCase):
    def test_recompute_corrupt_changed_and_failed(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "video"
            path.write_bytes(b"abc")
            tool = root / "ffmpeg"
            tool.write_bytes(b"tool")
            probe = Mock(return_value={"probed": True, "error": None})

            def run():
                return measure(path, root, tool, probe, 30)

            run()
            run()
            self.assertEqual(probe.call_count, 1)
            next(root.glob("*.json")).write_text("{}")
            run()
            path.write_bytes(b"def")
            probe.return_value = {"probed": False, "error": "timeout"}
            run()
            run()
            self.assertEqual(probe.call_count, 4)

    def test_policy_rechecked_on_hit(self):
        with TemporaryDirectory() as folder:
            root = Path(folder)
            path = root / "clip.mp4"
            path.write_bytes(bytes(2048))
            values = dict(probed=True, error=None, mean_volume_db=-17, max_volume_db=-2,
                          black_segments=[], freeze_starts=[])
            with patch("tools.qa.get_video_metadata", return_value=dict(
                    width=1080, height=1920, duration=10, has_audio=True)), patch(
                    "tools.qa.get_ffmpeg_exe", return_value=str(path)), patch(
                    "tools.qa.probe_audio_and_black_frames", return_value=values) as probe:
                a = audit_export_clip(path, probe_cache=root)
                b = audit_export_clip(path, {"min_duration": 20}, probe_cache=root)
                self.assertNotEqual(a["errors"], b["errors"])
                probe.assert_called_once()
