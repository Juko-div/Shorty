"""Adding a file of the person: it comes in whole, once, under a free name, and nothing unreadable comes in."""
import json
import shutil
import tempfile
import time
import unittest
import wave
from contextlib import contextmanager
from pathlib import Path
from unittest.mock import patch

from tests.test_app_service import film
from tools import app_service, library_files
from tools.engine import library


def tone(file, seconds=1.0, sample=b"\xff\x3f"):
    with wave.open(str(file), "wb") as sound:
        sound.setnchannels(1), sound.setsampwidth(2), sound.setframerate(8000)
        sound.writeframes(sample * round(8000 * seconds))
    return file


@contextmanager
def shorty():
    """An empty Shorty, and the folder where the person keeps the files."""
    with tempfile.TemporaryDirectory() as name:
        home, desk = Path(name) / "shorty", Path(name) / "desk"
        audio = home / "assets" / "audio"
        audio.mkdir(parents=True), desk.mkdir()
        with patch.object(app_service, "HOME", home), patch.object(library, "AUDIO", audio):
            library.sounds.cache_clear()
            try:
                yield home, desk
            finally:
                library.sounds.cache_clear()


def add(kind, *files):
    number = app_service.add(kind, [str(file) for file in files])
    for _ in range(600):
        batch = app_service.added(number)
        if batch["over"]:
            return batch
        time.sleep(0.05)
    raise AssertionError("The files are still being added")


class LibraryFilesTests(unittest.TestCase):
    def test_a_video_is_copied_and_the_original_stays(self):
        with shorty() as (home, desk):
            film(desk / "My video.MP4")
            batch = add("video", desk / "My video.MP4")
            self.assertEqual((batch["added"], batch["refused"], batch["copied"]), (["input/My video.mp4"], [], batch["size"]))
            self.assertEqual((home / "input" / "My video.mp4").read_bytes(), (desk / "My video.MP4").read_bytes())
            self.assertEqual([source["title"] for source in app_service.sources()], ["My video"])

    def test_the_same_file_comes_once_and_another_one_gets_a_number(self):
        with shorty() as (home, desk):
            (desk / "other").mkdir()
            first, second = tone(desk / "Song.wav", 1), tone(desk / "other" / "Song.wav", 2)
            self.assertEqual(add("music", first)["added"], ["assets/music/Song.wav"])
            again = add("music", first, second, second)
            self.assertEqual((again["known"], again["added"]), (["assets/music/Song.wav", "assets/music/Song 2.wav"], ["assets/music/Song 2.wav"]))
            self.assertCountEqual([track["name"] for track in app_service.music()], ["Song", "Song 2"])

    def test_a_sound_can_be_placed_by_a_montage(self):
        with shorty() as (home, desk):
            kept = {"local/kept": {"file": "local/kept.wav", "duration": 1.0, "hit": 0.0, "level": -9.0, "peak": -1.0, "use": "joke"}}
            (home / "assets" / "audio" / "sounds.local.json").write_text(json.dumps(kept), encoding="utf-8")
            self.assertEqual(add("sound", tone(desk / "Vine Boom (HD) été.wav"))["added"], ["assets/audio/local/vine_boom_ete.wav"])
            self.assertEqual(library.Sound().read("local/vine_boom_ete"), "local/vine_boom_ete")
            sound, = app_service.sounds()
            self.assertEqual((sound["name"], sound["duration"]), ("local/vine_boom_ete", 1.0))
            self.assertIn("boom", sound["use"])
            self.assertEqual(library.sounds()["local/kept"], kept["local/kept"])

    def test_a_silent_sound_keeps_a_readable_list(self):
        with shorty() as (home, desk):
            add("sound", tone(desk / "無.wav", sample=b"\x00\x00"))
            listed = json.loads((home / "assets" / "audio" / "sounds.local.json").read_text(encoding="utf-8"))
            self.assertEqual((listed["local/sound"]["level"], listed["local/sound"]["peak"]), (-100.0, -100.0))

    def test_what_shorty_cannot_use_is_refused_and_the_others_come_in(self):
        with shorty() as (home, desk):
            (desk / "broken.mp4").write_bytes(b"not a video")
            (desk / "notes.txt").write_text("notes", encoding="utf-8")
            shutil.copy(tone(desk / "voice.wav"), desk / "voice.mp4")
            film(desk / "good.mp4")
            batch = add("video", desk / "broken.mp4", desk / "notes.txt", desk / "voice.mp4", desk / "gone.mp4", desk, desk / "good.mp4")
            self.assertEqual(batch["added"], ["input/good.mp4"])
            self.assertEqual({item["why"] for item in batch["refused"]}, {"format"})
            self.assertEqual(len(batch["refused"]), 5)
            self.assertEqual(add("sound", tone(desk / "song.wav", 31))["refused"], [{"name": "song.wav", "why": "long"}])
            self.assertEqual([file.name for file in (home / "input").iterdir()], ["good.mp4"])

    def test_nothing_is_left_when_the_copy_fails(self):
        with shorty() as (home, desk):
            tone(desk / "song.wav")
            with patch.object(library_files, "SPARE", 10 ** 18):
                self.assertEqual(add("music", desk / "song.wav")["refused"], [{"name": "song.wav", "why": "room"}])
            with patch.object(library_files.os, "replace", side_effect=OSError("disk")):
                self.assertEqual(add("music", desk / "song.wav")["refused"], [{"name": "song.wav", "why": "copy"}])
            with patch("tools.sound_catalogue.measure", side_effect=OSError("disk")):
                self.assertEqual(add("sound", desk / "song.wav")["refused"], [{"name": "song.wav", "why": "copy"}])
            previews = home / "temp" / "app"  # Another test can still be drawing one there, in the background.
            self.assertEqual([file for file in home.rglob("*") if file.is_file() and previews not in file.parents], [])


if __name__ == "__main__":
    unittest.main()
