"""Real clips: a sound falls on its word within one picture, and colours do what they say."""
import contextlib
import io
import subprocess
import tempfile
import unittest
from pathlib import Path

import av
import numpy as np

from tests.test_recut_render import FPS, LATER, MONEY, RATE, make_source
from tests.test_sfx_color import cube, small_library
from tools import cutter
from tools.clip_files import prepare
from tools.engine.capabilities import node
from tools.engine.library import sounds
from tools.engine.montage import Montage
from tools.ffmpeg import get_ffmpeg_exe
from tools.manifest import load_montage
from tools.render import render


def heard(path):
    with av.open(str(path)) as clip:
        assert clip.streams.audio[0].rate == RATE and clip.streams.audio[0].channels == 2
        return np.concatenate([frame.to_ndarray() for frame in clip.decode(audio=0)], axis=1)


def colours(*nodes):
    """Colours that come out for a grey scale, from black to white."""
    with tempfile.TemporaryDirectory() as name:
        source = Path(name, "grey.mp4")
        subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "gradients=s=1080x1920:c0=black:c1=white:x0=0:y0=0:x1=1079:y1=0:d=0.2:speed=0.00001",
                        "-f", "lavfi", "-i", "anullsrc", "-t", "0.2", "-c:v", "libx264", "-qp", "0", "-pix_fmt", "yuv420p", str(source)],
                       check=True, stdin=subprocess.DEVNULL)
        graph = Montage(str(source), 0, 0.2, (node("frame.vertical", ready=True), *nodes)).graph()
        graph.picture(f"{graph.video}format=rgb24", "v")
        raw = subprocess.run([get_ffmpeg_exe(), "-v", "error", *graph.inputs, "-filter_complex", graph.text, "-map", graph.video, "-frames:v", "1",
                              "-f", "rawvideo", "-", "-map", graph.audio, "-f", "null", "-"], capture_output=True, check=True, stdin=subprocess.DEVNULL)
    return np.frombuffer(raw.stdout, np.uint8).reshape(1920, 1080, 3)[900:1000].mean(0)


class SoundsAndColours(unittest.TestCase):
    @small_library()
    def test_a_sound_falls_on_its_word_and_stays_there(self):
        with tempfile.TemporaryDirectory() as name, contextlib.redirect_stdout(io.StringIO()):
            folder = Path(name).resolve()
            make_source(folder)
            cutter.cut_and_reframe(
                folder / "source.mp4", 1.0, 9.0, mode="blur", snap_boundaries=False, transcript_path=folder / "words.json", encoder="cpu",
                output_path=folder / "clip.mp4", enable_subtitles=False, loudnorm=False, color={"look": "cinema"},
                sfx=[{"sound": "bell_ding", "at": MONEY, "word": "$5000"}, {"sound": "riser_2", "at": 6.1, "word": "later"}])
            clip = load_montage(folder / "clip.mp4")[0]
            render(clip.recut(2.7, 5.0).montage, folder / "cut.mp4", folder)
            for path, start in (("clip.mp4", 1.0), ("cut.mp4", 2.7)):
                both = heard(folder / path)
                self.assertLess(np.abs(both).max(), 0.95)
                level = (both ** 2).mean(0)
                level = np.sqrt(level[:len(level) // 240 * 240].reshape(-1, 240).mean(1))  # Every 5 ms.
                ding = np.flatnonzero(level > 0.35 * level[:round((MONEY - start + 0.3) * 200)].max())[0] / 200
                peak = level[round((LATER - start - 0.4) * 200):].argmax() / 200 + LATER - start - 0.4
                with self.subTest(path=path):
                    self.assertAlmostEqual(ding + start, MONEY, delta=1 / FPS)
                    self.assertAlmostEqual(peak + start, LATER, delta=1 / FPS)
        self.assertGreater(sounds()["bell_ding"]["hit"], 0.5)

    def test_colours(self):
        plain = colours()
        for effect in ({"look": "natural"}, {"look": "warm"}, {"look": "cinema"}, {"warmth": 1}, {"contrast": 1.8}):
            seen = colours(node("image.color", **effect))
            with self.subTest(effect=effect):
                self.assertLess(np.abs(seen[[2, -3]] - plain[[2, -3]]).max(), 6)  # Black and white stay so.
        for effect in ({"look": "natural"}, {"saturation": 1.5}, {"contrast": 1.3}):  # A grey never takes a colour.
            seen = colours(node("image.color", **effect))
            self.assertLess((seen.max(axis=1) - seen.min(axis=1)).max(), 1.5, effect)
        red, _, blue = colours(node("image.color", warmth=1))[540]
        self.assertGreater(red - blue, 15)
        cinema = colours(node("image.color", look="cinema"))
        self.assertTrue(cinema[270][2] > cinema[270][0] and cinema[810][0] > cinema[810][2])

    def test_the_colours_of_the_source_are_understood(self):
        """A table that changes nothing changes nothing, whatever the matrix of the source."""
        with tempfile.TemporaryDirectory() as name:
            folder = Path(name)
            table = node("image.lut", file=str(cube(folder / "same.cube")))
            for matrix, written in (("smpte170m", "bt601"), ("bt709", "bt709"), ("bt2020nc", "bt2020")):
                source = str(folder / f"{matrix}.mp4")
                subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "color=c=0xC03C28:s=1080x1920:d=0.2", "-f", "lavfi", "-i", "anullsrc",
                                "-t", "0.2", "-vf", f"scale=out_color_matrix={matrix},format=yuv420p", "-colorspace", matrix, "-c:v", "libx264", "-qp", "0", source],
                               check=True, stdin=subprocess.DEVNULL)
                seen = []
                for nodes in ((), (table,)):
                    clip, _ = prepare(Montage(source, 0, 0.2, (node("frame.vertical", ready=True), *nodes)), folder, "x")
                    self.assertTrue(not nodes or clip.nodes[1].matrix == written)
                    graph = clip.graph()
                    raw = subprocess.run([get_ffmpeg_exe(), "-v", "error", *graph.inputs, "-filter_complex", graph.text, "-map", graph.video, "-frames:v", "1",
                                          "-pix_fmt", "yuv420p", "-f", "rawvideo", "-", "-map", graph.audio, "-f", "null", "-"], capture_output=True, check=True,
                                         stdin=subprocess.DEVNULL).stdout
                    picture = np.frombuffer(raw, np.uint8).astype(int)
                    seen.append([picture[0], picture[1080 * 1920], picture[-1]])
                with self.subTest(matrix=matrix):
                    self.assertLess(np.abs(np.subtract(*seen)).max(), 3, seen)

    def test_a_table(self):
        with tempfile.TemporaryDirectory() as name:
            plain, file = colours(), str(cube(Path(name, "it's a, [b];table.cube")))
            self.assertLess(np.abs(colours(node("image.lut", file=file)) - plain).max(), 3)
            cube(Path(file), "{r} 0 0")
            red = colours(node("image.lut", file=file))[540]
            half = colours(node("image.lut", file=file, strength=0.5))[540]
        self.assertTrue(red[0] > 100 and red[1:].max() < 12, red)
        self.assertTrue(abs(half[1] - plain[540][1] / 2) < 12, half)


if __name__ == "__main__":
    unittest.main()
