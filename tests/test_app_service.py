"""The service of the desktop application: what it shows comes from the engine, and a bad request does not stop it."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

from tools import app_service, caption_styles as drawing
from tools.engine import caption_styles

ROOT = Path(__file__).resolve().parents[1]


class AppServiceTests(unittest.TestCase):
    def test_a_style_file_is_enough_to_appear(self):
        with tempfile.TemporaryDirectory() as folder, patch.object(caption_styles, "FOLDER", Path(folder)):
            (Path(folder) / "essai.py").write_text('"""Un style d\'essai."""\n', encoding="utf-8")
            self.assertEqual(app_service.styles(), [{"name": "essai", "description": "Un style d'essai."}])

    def test_every_style_gives_its_file_and_its_fonts(self):
        for style in caption_styles.names():
            with self.subTest(style=style):
                shown = app_service.captions(style, "Personne ne savait qu'il allait tout perdre", [6])
                self.assertIn("Dialogue: ", shown["ass"])
                self.assertTrue(shown["fonts"])
                self.assertTrue(all((drawing.FONTS / font).is_file() for font in shown["fonts"]))

    def test_a_preview_shows_every_word(self):
        """Some styles write the letters that invert the picture in a second file."""
        said = "He never saw it coming and then everything changed for him in one single night"
        for style in caption_styles.names():
            with self.subTest(style=style):
                ass = app_service.captions(style, said, [8])["ass"]
                shown = " ".join(re.sub(r"\{[^}]*\}", "", line.split(",", 9)[-1]) for line in ass.splitlines() if line.startswith("Dialogue: "))
                self.assertEqual([word for word in said.lower().split() if word not in shown.lower()], [])

    def test_the_service_answers_after_a_bad_request(self):
        requests = ["not json", '{"demande":"unknown"}', '{"demande":"captions","style":"../x","text":"a"}', '{"demande":"styles"}']
        done = subprocess.run([sys.executable, "-B", "-m", "tools.app_service"], cwd=ROOT, input="\n".join(requests) + "\n",
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        answers = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([sorted(answer) for answer in answers], [["erreur"]] * 3 + [["resultat"]])

    def shown(self, folder, asked=app_service.outputs):
        """What a folder shows, once its pictures are ready."""
        with patch.object(app_service, "HOME", Path(folder)), patch.object(app_service, "_asked", set()), \
                patch.object(app_service, "_workers", ThreadPoolExecutor(1)) as workers:
            asked()
            workers.shutdown(wait=True)
            return asked()

    def test_every_clip_of_the_folder_is_shown_once(self):
        with tempfile.TemporaryDirectory() as folder:
            clips = Path(folder) / "output" / "lot" / "source_01" / "clips"
            for place in (clips / "corrections", clips / ".manifests", Path(folder) / "output" / "delivery", Path(folder) / "output" / "trial"):
                place.mkdir(parents=True)
            (clips.parents[1] / ".campaign-profile.json").write_text('{"id": "one", "name": "One"}', encoding="utf-8")
            (clips / ".manifests" / "captions_ready_to_post.json").write_text(
                json.dumps([{"slug": "a", "title": "The title", "caption": "The caption"}]), encoding="utf-8")
            film(clips / "a.mp4")
            for copy in (clips / "b.mp4", clips / "corrections" / "a_v2.mp4", clips / "corrections" / "a_v10.mp4",
                         clips.parents[1] / "source.mp4", Path(folder) / "output" / "trial" / "essai_titre.mp4"):
                copy.write_bytes((clips / "a.mp4").read_bytes())
            os.link(clips / "a.mp4", Path(folder) / "output" / "delivery" / "01_The_title.mp4")
            (Path(folder) / "output" / "trial" / "writing.mp4").write_bytes(b"unfinished")
            (clips / "corrections" / ".a_v11.0f3c.part.mp4").write_bytes(b"a render in progress")

            shown = {clip["versions"][-1]["file"].split("/")[-1]: clip for clip in self.shown(folder)}

            self.assertEqual({name: (clip["campaign"], clip["trial"]) for name, clip in shown.items()}, {
                "a.mp4": ("One", False), "b.mp4": ("One", False), "essai_titre.mp4": ("Essais", True), "writing.mp4": ("Essais", True)})
            self.assertEqual([version["number"] for version in shown["a.mp4"]["versions"]], [10, 2, 1])
            self.assertEqual({(version["title"], version["caption"]) for version in shown["a.mp4"]["versions"]}, {("The title", "The caption")})
            self.assertEqual(shown["essai_titre.mp4"]["versions"][0]["title"], "essai titre")
            self.assertIsNone(shown["writing.mp4"]["versions"][0]["picture"])
            picture = shown["a.mp4"]["versions"][0]
            self.assertTrue((Path(folder) / picture["picture"]).is_file())
            self.assertAlmostEqual(picture["duration"], 1.0, delta=0.1)

    def test_a_clip_says_if_its_montage_was_kept(self):
        from tools.engine.capabilities import node
        from tools.engine.montage import Montage

        kept = Montage("s.mp4", 0.0, 1.0, (node("frame.crop", width=606, height=1080, x=0),)).to_json()
        with tempfile.TemporaryDirectory() as folder:
            trial = Path(folder) / "output" / "trial"
            (trial / ".manifests").mkdir(parents=True)
            for name in ("kept.mp4", "lost.mp4", "old.mp4"):
                film(trial / name)
            (trial / ".manifests" / "kept.mp4.montage.json").write_text(f'{{"montage": {kept}}}', encoding="utf-8")
            (trial / ".manifests" / "old.mp4.montage.json").write_text('{"montage": {"nodes": "gone"}}', encoding="utf-8")
            self.assertEqual({clip["versions"][0]["title"]: clip["versions"][0]["montage"] for clip in self.shown(folder)},
                             {"kept": True, "lost": False, "old": False})

    def test_every_source_is_shown_with_its_folder_and_its_shape(self):
        with tempfile.TemporaryDirectory() as folder:
            wide, trials = Path(folder) / "input" / "My_series", Path(folder) / "experiments" / "inputs"
            campaign = Path(folder) / "campaigns" / "one"
            for place in (wide, trials, campaign / "input"):
                place.mkdir(parents=True)
            (campaign / "profile.json").write_text('{"name": "One"}', encoding="utf-8")
            film(campaign / "input" / "kept_here.mp4")
            film(wide / "Episode_1.mp4", 160, 90)
            film(trials / "reel.mp4")
            for ignored in ("Episode_2.f137.mp4", "Episode_2.mp4.part", "Episode_1.en.json3"):
                (wide / ignored).write_bytes(b"not a video to edit")
            found = {source["file"]: source for source in self.shown(folder, app_service.sources)}
            self.assertEqual({file: (source["title"], source["folder"], source["trial"], source["size"]) for file, source in found.items()},
                             {"input/My_series/Episode_1.mp4": ("Episode 1", "My_series", False, [160, 90]),
                              "campaigns/one/input/kept_here.mp4": ("kept here", "One", False, [90, 160]),
                              "experiments/inputs/reel.mp4": ("reel", "", True, [90, 160])})
            self.assertTrue(all((Path(folder) / source["picture"]).is_file() for source in found.values()))

    def test_without_a_folder_there_is_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual((self.shown(folder), self.shown(folder, app_service.sources)), ([], []))


def film(file, width=90, height=160):
    """One second of a grey video."""
    import av
    import numpy

    with av.open(str(file), "w") as video:
        track = video.add_stream("mpeg4", rate=10)
        track.width, track.height, track.pix_fmt = width, height, "yuv420p"
        for _ in range(10):
            video.mux(track.encode(av.VideoFrame.from_ndarray(numpy.full((height, width, 3), 120, "uint8"), format="rgb24")))
        video.mux(track.encode())


if __name__ == "__main__":
    unittest.main()
