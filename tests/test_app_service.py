"""The service of the desktop application: what it shows comes from the engine, and a bad request does not stop it."""
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
import wave
from concurrent.futures import ThreadPoolExecutor
from importlib import import_module
from pathlib import Path
from threading import Event
from unittest.mock import patch

from PIL import Image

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
        with patch.object(app_service, "HOME", Path(folder)), patch.object(app_service, "_asked", {}), \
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
            self.assertEqual([self.shown(folder, asked) for asked in (app_service.outputs, app_service.sources, app_service.scenes, app_service.music)],
                             [[], [], [], []])

    def test_the_library_is_the_one_of_the_engine(self):
        """A sound, a window, a look or a font added to Shorty appears by itself."""
        from tools.engine.capabilities.image_color import LOOKS
        from tools.engine.library import sounds
        from tools.engine.windows import WINDOWS

        with patch.object(app_service, "_workers"), patch.object(app_service, "_asked", {}):
            self.assertEqual([sound["name"] for sound in app_service.sounds()], list(sounds()))
            with patch.dict(WINDOWS, {"window_new": WINDOWS["window_1x1"]}), patch.dict(LOOKS, {"new": {"contrast": 1.2}}):
                self.assertEqual([frame["name"] for frame in app_service.frames()], [*WINDOWS])
                self.assertIn({"look": "new"}, [look["color"] for look in app_service.colours()["looks"]])
        shown = [style["file"].split("/")[-1] for family in app_service.fonts() for style in family["styles"]]
        self.assertEqual(len(shown), len(set(shown)))
        self.assertTrue(all((drawing.FONTS / file).is_file() for file in shown))
        families = {app_service._files()[name] for name in app_service._files()}
        self.assertGreaterEqual(len(shown), len(families) - 1)  # Belgiano Serif has the same style in two files.

    def test_previews_are_painted_by_the_engine_on_the_videos_of_the_user(self):
        with tempfile.TemporaryDirectory() as folder:
            tables = Path(folder) / "input" / "luts"
            tables.mkdir(parents=True)
            film(Path(folder) / "input" / "wide.mp4", 320, 180)
            corners = [f"{red} 0 0" for _ in (0, 1) for _ in (0, 1) for red in (0, 1)]  # Only red stays.
            (tables / "red.cube").write_text("\n".join(["LUT_3D_SIZE 2", *corners]) + "\n", encoding="utf-8")
            (tables / "broken.cube").write_text("LUT_3D_SIZE 2\n0 0 0\n", encoding="utf-8")

            self.assertEqual([scene["file"] for scene in self.shown(folder, app_service.scenes)], ["input/wide.mp4"])
            looks = {look["name"]: look for look in self.shown(folder, app_service.colours)["looks"]}

            self.assertEqual(looks["red"]["color"], {"lut": "input/luts/red.cube"})
            self.assertTrue(looks["broken"]["problem"])
            self.assertIsNone(looks["broken"]["pictures"])
            self.assertTrue(looks["warm"]["pictures"])
            with Image.open(Path(folder) / f"{looks['red']['pictures'][0]}.webp") as painted:
                red, green, blue = painted.convert("RGB").getpixel((640, 360))
            self.assertGreater(red, 90)
            self.assertLess(max(green, blue), 40)

    def test_the_page_that_is_open_is_prepared_first(self):
        done, one = [], ThreadPoolExecutor(1)
        with patch.object(app_service, "_asked", {}), patch.object(app_service, "_workers", one), patch.object(app_service, "_turn", [1]), one:
            held = Event()
            one.submit(held.wait)
            for turn, keys in ((1, ("music 1", "music 2")), (2, ("frame 1", "frame 2")), (3, ("music 2",)), (4, ("frame 1", "frame 2"))):
                app_service._turn[0] = turn
                for key in keys:
                    app_service._later(key, done.append)
            held.set()
        self.assertEqual(done, ["frame 1", "frame 2", "music 2", "music 1"])

    def test_music_has_its_uses_and_its_shape(self):
        with tempfile.TemporaryDirectory() as folder:
            place = Path(folder) / "assets" / "music"
            (place / "references").mkdir(parents=True)
            for name in ("One.wav", "Two.wav", "references/Kept_out.wav"):
                with wave.open(str(place / name), "wb") as sound:
                    sound.setnchannels(1), sound.setsampwidth(2), sound.setframerate(8000)
                    sound.writeframes(b"\x00\x00" * 8000 + b"\xff\x3f" * 8000)
            (place / "Catalogue.csv").write_text("Fichier;Usage\nOne.wav;Emotion / Vlog\n", encoding="utf-8-sig")
            heard = {track["name"]: track for track in self.shown(folder, app_service.music)}
            self.assertEqual({name: track["uses"] for name, track in heard.items()}, {"One": ["Emotion", "Vlog"], "Two": []})
            self.assertEqual((heard["One"]["duration"], heard["One"]["wave"][0], heard["One"]["wave"][-1]), (2.0, 0, 99))

    def test_captions_stay_off_the_person_of_the_scene(self):
        """The face stands where the style usually writes."""
        style = import_module("tools.caption_styles.net")
        face = (0.2, style.POSITION - 0.1, 0.8, style.POSITION + 0.1)
        scene = {"id": "one", "subject": [(0.0, face, (), ("5" * 9,) * 16, (0.0, 1.0))]}
        with tempfile.TemporaryDirectory() as folder, patch.object(app_service, "HOME", Path(folder)):
            app_service._keep("scenes", {"among": 1, "scenes": [scene]})
            alone, beside = (app_service.captions("net", "Personne ne savait", scene=name)["ass"] for name in (None, "one"))
        self.assertNotEqual(alone, beside)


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
