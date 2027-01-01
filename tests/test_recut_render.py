"""Real clips: when the cut moves, every effect stays on its word, within one picture."""
import json
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import av
import numpy as np

from tools import cutter
from tools.ffmpeg import get_ffmpeg_exe
from tools.render import render

FPS, RATE = 30, 48000
RUDE, MONEY, LATER = 3.0, 4.5, 6.0
SWITCH = 5.0  # The shots change here: the left of the source, then its right.
WORDS = (("Honestly", 0.3, 0.7), ("shit", RUDE, 3.4), ("$5000", MONEY, 4.9), ("later", LATER, 6.4), ("bye", 9.2, 9.6))
PLAN = {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": 1.0, "intervals": [
    dict(start=0.0, end=4.0, frame="focus", x=0.2), dict(start=4.0, end=8.0, frame="focus", x=0.8)]}


def make_source(folder):
    """Dark red on the left, dark blue on the right, and a silent voice."""
    subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", f"color=c=0x500000:s=640x360:r={FPS}:d=10",
                    "-f", "lavfi", "-i", f"anullsrc=r={RATE}:cl=stereo", "-vf", "drawbox=x=320:w=320:h=360:color=0x000050:t=fill",
                    "-t", "10", "-c:v", "libx264", "-preset", "ultrafast", "-c:a", "aac", str(folder / "source.mp4")],
                   check=True, stdin=subprocess.DEVNULL)
    (folder / "words.json").write_text(json.dumps({"language": "en", "segments": [
        {"words": [{"word": word, "start": start, "end": end}]} for word, start, end in WORDS]}), encoding="utf-8")


def measure(path):
    """Read in the video when its shots, captions and sounds begin, in seconds of the clip."""
    blue, captions, letters = [], [], np.zeros((480, 270), bool)
    with av.open(str(path)) as clip:
        for frame in clip.decode(video=0):
            picture = frame.to_ndarray(format="rgb24")
            corner = picture[40:80, 40:80].reshape(-1, 3).mean(0)
            blue.append(corner[2] > corner[0])
            before, letters = letters, picture[::4, ::4].min(axis=2) > 200
            if letters.any() and (letters != before).sum() > 0.3 * letters.sum():  # One caption gives way to the next.
                captions.append((len(blue) - 1) / FPS)
    with av.open(str(path)) as clip:
        sound = np.concatenate([frame.to_ndarray().mean(0) for frame in clip.decode(audio=0)])
    step = RATE // 100
    level = np.abs(sound[:len(sound) // step * step].reshape(-1, step)).max(1) > 0.02

    def begins(values, rate):
        return [index / rate for index in range(1, len(values)) if values[index] and not values[index - 1]]

    # A sound can waver: only a start after a real silence counts.
    starts = [time for time in begins(level, 100) if not level[max(0, round(time * 100) - 30):round(time * 100)].any()]
    return {"shot": begins(blue, FPS), "captions": captions, "sounds": starts}


class RecutOnRealClips(unittest.TestCase):
    def test_every_effect_stays_on_its_word(self):
        made = []
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name).resolve()
            make_source(folder)
            with patch.object(cutter, "render", lambda montage, *_: made.append(montage)):
                cutter.cut_and_reframe(folder / "source.mp4", 1.0, 9.0, mode="full", edit_plan=PLAN, snap_boundaries=False,
                                       transcript_path=folder / "words.json", output_path=folder / "clip.mp4", encoder="cpu",
                                       sub_template="duo", bleep=True, bleep_sound="beep", money_sfx=True, loudnorm=False)
            first = made[0].recut(2.0, 5.0).montage
            for start in (2.0, 1.0, 2.8):  # A middle cut, one second earlier, then later.
                with self.subTest(start=start):
                    cut, lost = first.recut(start, 5.5)
                    self.assertEqual(lost, ())
                    render(cut, folder / "cut.mp4", folder)
                    found = {key: [time + start for time in times] for key, times in measure(folder / "cut.mp4").items()}
                    self.assertEqual({key: len(times) for key, times in found.items()}, {"shot": 1, "captions": 3, "sounds": 2},
                                     found)
                    expected = {"shot": [SWITCH], "captions": [RUDE, MONEY, LATER], "sounds": [RUDE - 0.08, MONEY]}
                    for key, times in expected.items():
                        for real, wanted in zip(found[key], times):
                            self.assertAlmostEqual(real, wanted, delta=1 / FPS + 0.002, msg=f"{key} {found}")
            self.assertEqual([item["text"] for item in first.recut(3.6, 3.0).lost], ["shit"])
            self._pieces(made[0], folder)

    def _pieces(self, clip, folder):
        """Without the middle, then opening on a passage that comes back: everything is where its word is heard."""
        for pieces, expected in (
                (((2.0, 3.6), (4.2, 7.5)), {"shot": [2.4], "captions": [1.0, 1.9, 3.4], "sounds": [0.92, 1.9]}),
                (((4.2, 5.5), (1.0, 7.5)), {"shot": [0.8, 5.3], "captions": [0.3, 3.3, 4.8, 6.3], "sounds": [0.3, 3.22, 4.8]})):
            with self.subTest(pieces=pieces):
                cut = clip.in_pieces(pieces).montage
                render(cut, folder / "pieces.mp4", folder)
                with av.open(str(folder / "pieces.mp4")) as made:
                    self.assertAlmostEqual(made.streams.video[0].frames / FPS, cut.duration, delta=1.1 / FPS)
                found = measure(folder / "pieces.mp4")
                self.assertEqual({key: len(times) for key, times in found.items()}, {key: len(times) for key, times in expected.items()}, found)
                for key, times in expected.items():
                    for real, wanted in zip(found[key], times):
                        self.assertAlmostEqual(real, wanted, delta=1 / FPS + 0.012, msg=f"{key} {found}")


if __name__ == "__main__":
    unittest.main()
