"""The service of the desktop application: what it shows comes from the engine, and a bad request does not stop it."""
import json
import os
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

    def test_the_service_answers_after_a_bad_request(self):
        requests = ["not json", '{"demande":"unknown"}', '{"demande":"captions","style":"../x","text":"a"}', '{"demande":"styles"}']
        done = subprocess.run([sys.executable, "-B", "-m", "tools.app_service"], cwd=ROOT, input="\n".join(requests) + "\n",
                              capture_output=True, text=True, encoding="utf-8", timeout=120)
        answers = [json.loads(line) for line in done.stdout.splitlines()]
        self.assertEqual([sorted(answer) for answer in answers], [["erreur"]] * 3 + [["resultat"]])

    def outputs(self, folder):
        """The outputs of a folder, once their pictures are ready."""
        with patch.object(app_service, "HOME", Path(folder)), patch.object(app_service, "_asked", set()), \
                patch.object(app_service, "_workers", ThreadPoolExecutor(1)) as workers:
            app_service.outputs()
            workers.shutdown(wait=True)
            return app_service.outputs()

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

            shown = {clip["versions"][-1]["file"].split("/")[-1]: clip for clip in self.outputs(folder)}

            self.assertEqual({name: (clip["campaign"], clip["trial"]) for name, clip in shown.items()}, {
                "a.mp4": ("One", False), "b.mp4": ("One", False), "essai_titre.mp4": ("Essais", True), "writing.mp4": ("Essais", True)})
            self.assertEqual([version["number"] for version in shown["a.mp4"]["versions"]], [10, 2, 1])
            self.assertEqual({(version["title"], version["caption"]) for version in shown["a.mp4"]["versions"]}, {("The title", "The caption")})
            self.assertEqual(shown["essai_titre.mp4"]["versions"][0]["title"], "essai titre")
            self.assertIsNone(shown["writing.mp4"]["versions"][0]["picture"])
            picture = shown["a.mp4"]["versions"][0]
            self.assertTrue((Path(folder) / picture["picture"]).is_file())
            self.assertAlmostEqual(picture["duration"], 1.0, delta=0.1)

    def test_without_a_folder_of_outputs_there_is_nothing(self):
        with tempfile.TemporaryDirectory() as folder:
            self.assertEqual(self.outputs(folder), [])


def film(file):
    """One second of a grey vertical video."""
    import av
    import numpy

    with av.open(str(file), "w") as video:
        track = video.add_stream("mpeg4", rate=10)
        track.width, track.height, track.pix_fmt = 90, 160, "yuv420p"
        for _ in range(10):
            video.mux(track.encode(av.VideoFrame.from_ndarray(numpy.full((160, 90, 3), 120, "uint8"), format="rgb24")))
        video.mux(track.encode())


if __name__ == "__main__":
    unittest.main()
