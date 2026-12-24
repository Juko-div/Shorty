"""Sounds placed on a word and colours of a clip. The real renders are in test_sfx_color_render."""
import contextlib
import io
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np

from scripts import sounds as script
from tests.test_campaign_render import batch
from tests.test_corrections import Refusing, edit
from tests.test_recut import WORDS, montage
from tools import mcp_server
from tools.campaign_render import cutter_args, identity
from tools.decide import extras
from tools.engine.capabilities import node
from tools.engine.corrections import correct, named
from tools.engine import library
from tools.engine.capabilities import audio_sfx
from tools.engine.library import sounds

HEARD = [{"word": word["text"], "start": word["start"], "end": word["end"]} for word in WORDS]


def cube(path, line="{r} {g} {b}", size=2, rows=None):
    values = [line.format(r=r, g=g, b=b) for b in (0, 1) for g in (0, 1) for r in (0, 1)]
    path.write_text(f"# test\nTITLE \"x\"\nLUT_3D_SIZE {size}\n" + "\n".join(values[:rows]) + "\n", encoding="utf-8")
    return path


@contextlib.contextmanager
def small_library():
    """Sounds made for the tests, with a late attack or a rising end. The real library may then change freely."""
    def write(name, loudness):
        time = np.arange(len(loudness)) / script.RATE
        samples = (loudness * np.sin(2 * np.pi * 880 * time) * 32767).astype("<i2")
        with wave.open(str(folder / f"{name}.wav"), "wb") as file:
            file.setparams((1, 2, script.RATE, 0, "NONE", ""))
            file.writeframes(samples.tobytes())

    def struck(wait, seconds, strength=0.6):
        time = np.arange(round(script.RATE * seconds)) / script.RATE
        return np.concatenate([np.zeros(round(script.RATE * wait)), strength * np.exp(-6 * time)])

    with tempfile.TemporaryDirectory() as name:
        folder = Path(name).resolve()
        write("vine_boom", struck(0.09, 1.1, 0.9))
        write("pop", struck(0.045, 0.35))
        write("bell_ding", struck(0.765, 2.5, 0.4))
        write("metallic_riser", 0.8 * np.linspace(0, 1, round(script.RATE * 1.7)) ** 3)
        write("riser_2", 0.4 * np.linspace(0, 1, round(script.RATE * 0.4)) ** 3)
        with (patch.object(script, "FOLDER", folder), patch.object(library, "AUDIO", folder), patch.object(audio_sfx, "AUDIO", folder)):
            found = {script.identifier(path): script.measure(path) for path in script.files()}
            (folder / "sounds.json").write_text(json.dumps(found), encoding="utf-8")
            sounds.cache_clear()
            try:
                yield
            finally:
                sounds.cache_clear()


class Library(Refusing):
    def test_every_sound_is_listed_and_measured(self):
        self.assertEqual({item["file"] for item in sounds().values()},
                         {path.relative_to(script.FOLDER).as_posix() for path in script.files()})
        for name in ("cha_ching", "keyboard_typing", "kenney/pluck_001"):
            with self.subTest(sound=name):
                self.assertEqual(script.measure(script.FOLDER / sounds()[name]["file"]), sounds()[name])

    @small_library()
    def test_command_and_mcp_give_the_same_list(self):
        from tools.cli import build_parser

        output = io.StringIO()
        with contextlib.redirect_stdout(output):
            args = build_parser().parse_args(["sounds", "punchline", "--json"])
            args.func(args)
        found = json.loads(output.getvalue())
        self.assertIn("vine_boom", [item["sound"] for item in found["sounds"]])
        self.assertLess(len(found["sounds"]), 10)
        self.assertEqual(json.loads(mcp_server.call("sounds", {"search": "punchline"})["content"][0]["text"]), found)
        self.assertTrue(mcp_server.call("sounds", {"search": 3})["isError"])

    @small_library()
    def test_refusals(self):
        error = self.refused("unknown_sound", node, "audio.sfx", sound="boom", times=[1])
        self.assertIn("vine_boom", error.details["allowed"])
        self.refused("unknown_word", montage, node("audio.sfx", sound="pop", times=[{"word": "w99"}]))
        self.refused("invalid_setting", node, "audio.sfx", sound="pop", times=[])
        with tempfile.TemporaryDirectory() as folder:
            absent = Path(folder, "absent.cube")
            self.refused("missing_file", montage(node("image.lut", file=str(absent))).graph)
            for wrong in (cube(Path(folder, "a.cube"), rows=5), cube(Path(folder, "b.cube"), size=3), cube(Path(folder, "c.cube"), "{r} {g}"),
                          cube(Path(folder, "e.txt")), Path(folder)):
                with self.subTest(wrong=wrong.name):
                    self.refused("missing_file" if wrong.is_dir() else "unreadable_file", montage(node("image.lut", file=str(wrong))).graph)
            montage(node("image.lut", file=str(cube(Path(folder, "d.cube"))), strength=0.5)).graph()


class Effects(unittest.TestCase):
    @small_library()
    def test_a_sound_follows_its_word(self):
        clip = montage(node("audio.sfx", sound="metallic_riser", times=[{"word": "w9"}]))
        hit = sounds()["metallic_riser"]["hit"]
        self.assertIn(f"adelay={round((4.4 - 1.0 - hit) * 1000)}:all=1", clip.graph().text)
        cut = clip.recut(4.0, 2.0).montage.graph().text  # The clip now starts after the sound: its beginning is left out.
        self.assertIn(f"atrim=start={hit - 0.4:.3f},", cut)
        self.assertIn("adelay=0:all=1", cut)
        self.assertEqual([item["word"] for item in clip.recut(5.0, 1.0).lost], ["w9"])

    def test_loudness_is_comparable_and_limited(self):
        for name, item in sounds().items():
            text = montage(node("audio.sfx", sound=name, times=[2], volume=6)).graph().text
            gain = float(text.split("volume=")[-1].split("dB")[0])
            self.assertLessEqual(gain + item["peak"], -2.99, name)

    @small_library()
    def test_added_like_any_other_effect(self):
        found = correct(montage(node("audio.loudness"), node("audio.fades")), [
            edit("add-effect", effect={"type": "audio.sfx", "sound": "pop", "times": [{"word": "w3"}]}),
            edit("add-effect", effect={"type": "image.color", "look": "cinema"})])
        self.assertEqual(list(named(found.montage)), ["frame.blur", "image.color", "audio.loudness", "audio.fades", "audio.sfx"])
        self.assertEqual(found.moments, (1.2, 3.0))

    def test_a_look_can_be_changed(self):
        text = montage(node("image.color", look="cinema", saturation=1)).graph().text
        self.assertIn("curves=", text)
        self.assertNotIn("hue=", text)
        self.assertNotIn("curves", montage(node("image.color", saturation=0)).graph().text)


class Plans(unittest.TestCase):
    @small_library()
    def test_sounds_of_a_plan(self):
        asked = [{"sound": "pop", "at": 1.9, "word": "Fucking"}, {"sound": "pop", "at": 4.5, "word": "shit"},
                 {"sound": "vine_boom", "at": 5.0, "volume": -3}]
        self.assertEqual(extras.read_sfx(asked, 1.0, 7.0, HEARD), asked)
        first, second = extras.sfx(asked, WORDS, 1.0, 6.0)
        self.assertEqual((first.sound, first.times), ("pop", ({"word": "w2"}, {"word": "w9"})))
        self.assertEqual((second.volume, second.times), (-3, ({"word": "w10", "offset": 0.25},)))

    @small_library()
    def test_a_sound_is_never_lost_at_the_edge(self):
        late = [{"sound": "pop", "at": 4.2, "word": "shit"}]
        self.assertEqual(extras.read_sfx(late, 1.0, 4.5, HEARD), late)
        for call in (lambda: extras.read_sfx(late, 1.0, 4.3, HEARD), lambda: extras.sfx(late, WORDS, 1.0, 3.3)):
            with self.assertRaisesRegex(ValueError, "pas dit dans le clip"):
                call()

    @small_library()
    def test_null_means_absent(self):
        self.assertEqual(extras.read_sfx([{"sound": "pop", "at": 2, "word": None, "volume": None}], 1.0, 7.0, HEARD), [{"sound": "pop", "at": 2}])
        self.assertEqual(extras.read_color({"look": "warm", "lut": None}), {"look": "warm"})

    def test_the_check_of_a_plan_names_the_problem(self):
        from tools.curation_guard import diagnose_clip

        found = diagnose_clip({"start": 1.0, "end": 7.0, "sfx": [{"sound": "nope", "at": 2}], "color": {"look": "sepia"}}, 0, HEARD, 8.0)
        self.assertEqual([item["code"] for item in found if item["code"] in ("INVALID_SFX", "INVALID_COLOR")], ["INVALID_SFX", "INVALID_COLOR"])

    def test_the_table_of_a_campaign_is_found_from_its_run(self):
        from tools.commands import campaign_run

        with tempfile.TemporaryDirectory() as name:
            folder, run = Path(name).resolve(), Path(name, "run").resolve()
            table = cube(folder / "film.cube")
            (folder / "demo.json").write_text(json.dumps({"id": "demo", "name": "Demo", "color": {"lut": "film.cube"}}), encoding="utf-8")
            args = type("Args", (), dict(profile=str(folder / "demo.json"), run_id="x", source=["a.mp4"], count=1))
            with (patch.object(campaign_run, "_run_root", return_value=run), contextlib.redirect_stdout(io.StringIO()),
                  patch.object(campaign_run, "_advance", return_value={"status": "completed", "ready": 1})):
                campaign_run.run_campaign(args)
            self.assertEqual(json.loads((run / ".campaign-profile.json").read_text(encoding="utf-8"))["color"], {"lut": str(table)})

    @small_library()
    def test_wrong_plans_say_why(self):
        for wrong, reason in (({}, "liste"), ([{"sound": "pop"}], "« at »"), ([{"sound": "pop", "at": 9}], "entre"),
                              ([{"sound": "pop", "at": 2, "speed": 1}], "« at »"), ([{"sound": "bip", "at": 2}], "No sound"),
                              ([{"sound": "pop", "at": 2, "word": "dog"}], "fucking"), ([{"sound": "pop", "at": 2, "volume": 90}], "volume")):
            with self.subTest(wrong=wrong), self.assertRaisesRegex(ValueError, reason):
                extras.read_sfx(wrong, 1.0, 7.0, HEARD)
        for wrong in ([], {}, {"look": "sepia"}, {"lut": "absent.cube"}, {"glow": 1}):
            with self.subTest(wrong=wrong), self.assertRaises(ValueError):
                extras.read_color(wrong)

    @small_library()
    def test_colours_and_sounds_count_in_the_identity(self):
        def of(**fields):
            plan = lots.resolve(dict(start=1, end=7, **fields), "Title", directory=".", destination="x.mp4")
            return plan, identity(plan)["identity_hash"]

        with tempfile.TemporaryDirectory() as folder:
            lots, table = batch(), cube(Path(folder, "film.cube"))
            plain, first = of()
            self.assertFalse({"sfx", "color"} & set(plain.options))
            asked, second = of(sfx=[{"sound": "pop", "at": 2}])
            self.assertEqual(cutter_args(asked, "x")["sfx"], [{"sound": "pop", "at": 2}])
            color = extras.read_color({"lut": "film.cube", "look": "warm"}, folder)
            third = of(color=color)[1]
            cube(table, "{b} {g} {r}")
            self.assertEqual(len({first, second, third, of(color=color)[1]}), 4)
            lots.profile["color"] = {"look": "warm"}
            self.assertEqual(of()[0].options["color"], {"look": "warm"})
            self.assertEqual(of(color={"look": "natural"})[0].options["color"], {"look": "natural"})
            with self.assertRaisesRegex(ValueError, "révision duo"):
                of(duo_revision={})


if __name__ == "__main__":
    unittest.main()
