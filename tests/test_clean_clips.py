"""Faults seen on real clips on 31 December 2026: each one stays corrected."""
import json
import os
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

import numpy as np
from PIL import Image

from tools import manifest, title
from tools.clip_files import prepare
from tools.decide import picture
from tools.engine.capabilities import node
from tools.engine.montage import Montage


def shown(*words, **options):
    """Texts of the captions, with when they show."""
    timed = [dict(id=f"w{i}", text=word, start=start, end=end) for i, (word, start, end) in enumerate(words)]
    with tempfile.TemporaryDirectory() as folder:
        clip = Montage("s.mp4", 0.0, 12.0, (node("frame.blur"), node("captions.animated", style="duo", background="none", **options)), words=timed)
        file, *_ = prepare(clip, Path(folder), "x")[1]
        lines = [line.split(",", 9) for line in file.read_text(encoding="utf-8").splitlines() if line.startswith("Dialogue")]
    found = {}
    for line in lines:  # A word is written several times: its shadow, then the letters.
        found.setdefault((line[1], line[2]), {})[line[9].split("}")[-1].lower()] = True
    return [(" ".join(texts), *times) for times, texts in found.items()]


class Captions(unittest.TestCase):
    def test_a_sentence_never_shares_its_line_with_the_next_one(self):
        found = shown(("when", 0.0, 0.2), ("tagged", 0.3, 0.6), ("in?", 0.7, 0.9), ("Yeah.", 1.0, 1.3), ("I'll", 1.4, 1.6), ("go", 1.7, 1.9))
        self.assertEqual([text for text, _, _ in found], ["when", "tagged in?", "yeah.", "i'll go"])

    def test_nothing_stays_on_the_picture_during_a_silence(self):
        found = shown(("the", 0.0, 0.2), ("weather", 0.3, 0.7), ("Sunny", 6.0, 6.4), ("today", 6.5, 6.9))
        self.assertEqual([text for text, _, _ in found], ["the", "weather", "sunny today"])
        self.assertLess(found[1][2], "0:00:01.10")

    def test_two_words_captions_keep_one_height_away_from_the_faces(self):
        from tools.caption_styles import Group, _steady
        from tools.caption_styles.duo import STEADY

        groups = [Group((), second, second + 0.8) for second in range(20)]
        far, close = (0.3, 0.1, 0.7, 0.4), (0.2, 0.15, 0.8, 0.57)
        self.assertEqual(_steady(STEADY, groups, [(second, far) for second in range(20)]), 0.54)
        self.assertEqual(_steady(STEADY, groups, [(second, close if 5 < second < 9 else far) for second in range(20)]), 0.62)
        self.assertEqual(_steady(STEADY, groups, ()), 0.54)

    def test_a_background_covers_the_words_of_a_group(self):
        from tools.caption_styles import Piece, _behind, font

        used = font(("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf"))
        shadow, one, two = (Piece(text, x, 1000, 90, 1, 2, "#FFFFFF", layer=layer) for text, x, layer in (("only", 400, 0), ("only", 400, 1), ("fair.", 650, 1)))
        self.assertEqual((_behind("none", [one], used), _behind("box", [shadow], used)), ([], []))
        for kind in ("box", "shadow"):
            behind, = _behind(kind, [shadow, one, two], used)
            wide, high, _ = behind.box
            self.assertLess(behind.x - wide / 2, 400 - used.width("only", 90) / 2)
            self.assertGreater(behind.x + wide / 2, 650 + used.width("fair.", 90) / 2)
            self.assertEqual((behind.start, behind.end, behind.y, behind.layer, high > 90), (1, 2, 1000, 0, True))

    def test_two_words_captions_lie_on_a_soft_shadow_unless_the_author_says_otherwise(self):
        from tools import caption_styles
        from tools.engine.capabilities import node

        def shapes(style, **options):
            with tempfile.TemporaryDirectory() as folder:
                file = Path(folder, "x.ass")
                caption_styles.write(file, Path(folder, "y.ass"), node("captions.animated", style=style, **options), WORDS, (1080, 1920), 3)
                return [line for line in file.read_text(encoding="utf-8").splitlines() if r"\p1" in line]

        WORDS = [caption_styles.Word("w1", "only", 0.2, 0.6), caption_styles.Word("w2", "fair.", 0.7, 1.1)]
        shadow, = shapes("duo")
        self.assertIn(r"\blur", shadow)
        self.assertEqual((shapes("duo", background="none"), shapes("net")), ([], []))
        self.assertNotIn(r"\blur", shapes("duo", background="box")[0])


class Title(unittest.TestCase):
    def drawn(self, text, **options):
        with tempfile.TemporaryDirectory() as folder:
            with Image.open(title.create_title_overlay(text, Path(folder, "t.png"), layout_mode="full", **options)) as image:
                return image.getbbox(), image.convert("RGBA").getcolors(1 << 24)

    def test_it_is_large_and_can_be_read_on_white(self):
        (left, top, right, bottom), colors = self.drawn("Her Pet Crashed the Date")
        self.assertTrue(left >= 30 and right <= 1050 and bottom - top > 80)
        solid = {color[:3] for count, color in colors if color[3] == 255 and count > 500}
        self.assertEqual(solid, {title.TITLE_COLOR[:3]})  # No outline: a soft shadow keeps it apart from a white wall.
        self.assertGreater(sum(count for count, color in colors if color[:3] == (0, 0, 0) and color[3] > 90), 5000)

    def test_its_letters_are_tight_and_never_touch_more_than_in_the_font(self):
        font = title.get_bold_font(80)
        placed, wide = title.letters("Read", font, 80)
        self.assertAlmostEqual(wide, font.getlength("Read") + 3 * title.TITLE_TIGHT * 80)
        self.assertEqual([letter for letter, _ in placed], list("Read"))
        self.assertEqual((placed[0][1], title.letters("", font, 80)), (0, ([], 0.0)))

    def test_two_lines_at_most_and_never_out_of_the_picture(self):
        for text in ("Short", "He Did Not Read The Fine Print Before Saying Yes To Her", "Word " * 14):
            (left, top, right, bottom), _ = self.drawn(text.strip())
            with self.subTest(text=text):
                self.assertTrue(left >= 0 and right <= 1080 and bottom - top < 260)

    def test_no_title_unless_somebody_asks(self):
        from argparse import Namespace

        from tools.campaign import apply_campaign_and_layout_defaults

        def resolved(campaign=None, **asked):
            found = apply_campaign_and_layout_defaults(Namespace(**asked), campaign, is_json=True)
            return found["enable_title"], found["title_alone"], found["title_duration"] if found["enable_title"] else None

        self.assertEqual((resolved(), resolved({"id": "x"}), resolved({"no_title": True}, title_duration=3.0)), ((False, False, None),) * 2 + ((True, False, 3.0),))
        for hook in ({"no_title": False}, {"title_duration": 3}, {"title_style": "hook"}):  # Profiles written before keep their title.
            self.assertEqual(resolved(hook), (True, False, 3.0))
        self.assertEqual((resolved(title="Hello"), resolved(mode="crop_card_title")[0]), ((True, False, 3.0), True))
        self.assertEqual((resolved({"title_style": "pov"}), resolved(title_style="pov", title_duration=4.0)), ((True, True, 5.0), (True, True, 4.0)))
        self.assertEqual(resolved({"title_style": "pov"}, no_title=True), (False, False, None))
        with self.assertRaises(ValueError):
            resolved({"title_style": "big"})

    def test_captions_are_the_ones_chosen_by_the_user_unless_somebody_asks(self):
        from argparse import Namespace

        from tools.batch import BatchRequest
        from tools.campaign import apply_campaign_and_layout_defaults
        from tools.cli import build_parser

        def style(args, campaign=None):
            apply_campaign_and_layout_defaults(args, campaign, is_json=True)
            return args.sub_template

        self.assertEqual((style(BatchRequest("v", "c")), style(BatchRequest("v", "c"), {"id": "new"}), style(Namespace())), ("duo",) * 3)
        self.assertEqual(style(build_parser().parse_args(["render", "v", "--start", "0", "--end", "1"])), "duo")
        self.assertEqual(style(BatchRequest("v", "c"), {"sub_template": "kinetic"}), "kinetic")
        self.assertEqual(style(BatchRequest("v", "c", sub_template="jaune"), {"sub_template": "kinetic"}), "jaune")

    def test_captions_wait_for_a_title_that_is_alone(self):
        from tools.clip_files import _waiting
        from tools.engine.capabilities import node
        from tools.engine.montage import Montage

        def hidden(**options):
            nodes = node("overlay.title", text="POV: hello", **options), node("captions.animated", style="duo", hidden=((8, 9),))
            return _waiting(Montage("s.mp4", 10.0, 20.0, nodes).placed()).nodes[1].hidden

        self.assertEqual(hidden(end=5, alone=True), ((0.0, 5.0), (8.0, 9.0)))
        self.assertEqual((hidden(end=5), hidden(alone=True)), (((8.0, 9.0),),) * 2)

    def test_a_pov_is_a_sentence(self):
        from tools.curation import title_limits

        self.assertEqual(title.format_title_casing("Pov: your date would rather watch"), "POV: your date would rather watch")
        self.assertEqual((title_limits("POV: hello"), title_limits("Hello")), ((64, 12), (42, 6)))

    def test_it_leaves_the_faces(self):
        self.assertEqual(picture.clear_of([()]), 0.125)
        self.assertEqual([picture.clear_of([face], 0.11, picture.ALONE_TOPS) for face in ((0.3, 0.1, 0.7, 0.45), (0.3, 0.2, 0.7, 0.53))], [0.48, 0.54])
        self.assertEqual(picture.clear_of([(0.3, 0.3, 0.7, 0.5)]), 0.125)
        self.assertEqual(picture.clear_of([(0.3, 0.12, 0.7, 0.45)], 0.05), 0.125)  # Only hair and forehead.
        for face in ((0.3, 0.12, 0.7, 0.35), (0.3, 0.05, 0.7, 0.3)):
            top = picture.clear_of([face, ()], 0.09)
            with self.subTest(face=face):
                self.assertTrue(top + 0.09 <= face[1] + 0.2 * (face[3] - face[1]) or top >= 0.70)


class SourceText(unittest.TestCase):
    def test_the_captions_of_the_source_leave_the_frame(self):
        import subprocess

        from tools.decide import source_text
        from tools.engine.capabilities import node
        from tools.ffmpeg import get_ffmpeg_exe
        from tools.engine.regions import shown as seen

        with tempfile.TemporaryDirectory() as folder:
            still, video = Path(folder, "s.png"), Path(folder, "s.mp4")
            image = Image.new("RGB", (1280, 720), (70, 40, 40))
            draw = title.ImageDraw.Draw(image)
            draw.text((640, 640), "Remember I used to", font=title.get_bold_font(44), fill=(255, 240, 0), stroke_width=4, stroke_fill=(0, 0, 0), anchor="mm")
            image.save(still)
            subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-loop", "1", "-i", str(still), "-t", "3", "-r", "25", "-pix_fmt", "yuv420p", str(video)],
                           check=True, stdin=subprocess.DEVNULL)
            frame = node("frame.shots", source_size=(1280, 720), shots=[dict(start=0, end=1, frame="focus", x=0.4), dict(start=1, end=3, frame="focus", x=0.5)])
            closed, left = source_text.keep_out(frame, video, 0.0, ((1.2, 2.8),))
            wide = node("frame.shots", source_size=(1280, 720), shots=[dict(start=0, end=3, frame="wide")])
            self.assertEqual(source_text.keep_out(wide, video, 0.0, ((1.2, 2.8),)), (wide, ((1.2, 2.8),)))
        self.assertEqual((left, closed.shots[0]), ((), frame.shots[0]))
        _, top, _, height = seen(closed, 2)[0]
        self.assertLess(top, 3)
        self.assertTrue(500 < top + height < 618)


    def test_a_face_stays_whole_when_the_frame_closes_in(self):
        from tools.decide import source_text
        from tools.engine.capabilities import node

        picture, size = np.zeros((1080, 1920, 3), np.uint8), (1920, 1080)
        still = dict(start=0, end=2, frame="focus", x=0.5)
        moving = {**still, "track": [[0, 0.5], [2, 0.5]]}
        # Whole in the frame of 607 pixels, cut once it takes 478 of them: the frame moves, unless it follows somebody or the text covers the face.
        for shot, face, place in ((still, (640, 200, 790, 400), 871.5 / 1920), (still, (900, 200, 1050, 400), 0.5), (moving, (640, 200, 790, 400), None),
                                  (still, (900, 700, 1100, 900), None), (still, (680, 200, 1240, 700), None), (still, None, 0.5)):
            frame = node("frame.shots", source_size=size, shots=[shot])
            with self.subTest(face=face, moving="track" in shot), patch.object(source_text, "_picture", return_value=picture), \
                    patch.object(source_text, "_subject", return_value=face), patch.object(source_text, "_top", return_value=0.799), \
                    patch.object(source_text, "get_video_metadata", return_value={"width": 1920, "height": 1080}):
                closed, left = source_text.keep_out(frame, "v.mp4", 0.0, ((0.5, 1.5),))
                if place is None:
                    self.assertEqual((closed.shots, left), (frame.shots, ((0.5, 1.5),)))
                    continue
                self.assertEqual(left, ())
                self.assertAlmostEqual(closed.shots[0]["x"], place, delta=0.002)
                if face:
                    (edge, _, wide, _), = closed.shown(closed.shots[0], 1)
                    self.assertTrue(edge <= face[0] and face[2] <= edge + wide)


class Ends(unittest.TestCase):
    def test_a_flash_of_another_camera_leaves_the_ends(self):
        from tools.decide.framing import steady

        shots = [dict(start=a, end=b, frame="focus", x=0.5) for a, b in ((0, 0.19), (0.19, 2), (2, 2.2), (2.2, 4), (4, 4.13))]
        first, short, last = steady(shots)
        self.assertEqual((first["start"], first["picture_start"], first["end"]), (0, 0.19, 2))
        self.assertEqual((last["start"], last["picture_end"], last["end"]), (2.2, 4, 4.13))
        self.assertEqual((short, len(shots), steady(shots[1:4]), steady(shots[:1])), (shots[2], 5, shots[1:4], shots[:1]))

    def test_the_picture_stands_still_and_the_clip_keeps_its_length(self):
        import subprocess

        import cv2

        from tools.cutter import cut_and_reframe
        from tools.ffmpeg import get_ffmpeg_exe

        with tempfile.TemporaryDirectory() as folder:
            source, clip = Path(folder, "s.mp4"), Path(folder, "c.mp4")
            colours = [("red", 1.2), ("blue", 1.6), ("red", 1.2)]
            subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", *(part for name, length in colours for part in ("-f", "lavfi", "-i", f"color=c={name}:s=640x360:r=25:d={length}")),
                            "-f", "lavfi", "-i", "sine=d=4", "-filter_complex", "[0][1][2]concat=n=3[v]", "-map", "[v]", "-map", "3:a", "-pix_fmt", "yuv420p", str(source)],
                           check=True, stdin=subprocess.DEVNULL)
            shots = [dict(start=0, end=1.9, frame="focus", x=0.5, picture_start=0.2, picture_end=1.8)]
            plan = {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": 1.0, "intervals": shots, "montage_version": 8}
            cut_and_reframe(str(source), 1.0, 2.9, output_path=str(clip), mode="full", enable_subtitles=False, enable_title=False,
                            snap_boundaries=False, encoder="cpu", edit_plan=plan)
            reader, colours = cv2.VideoCapture(str(clip)), []
            while (read := reader.read())[0]:
                colours.append(read[1][960, 540])
            reader.release()
        self.assertAlmostEqual(len(colours), 1.9 * 25, delta=1)
        self.assertTrue(all(blue > 150 and red < 80 for blue, _, red in colours))


class Limits(unittest.TestCase):
    def test_only_a_plan_written_by_hand_is_limited(self):
        import json

        from tools.edit_plan import MOST_SHOTS, load_edit_plan, validate_edit_plan

        count = MOST_SHOTS + 32
        plan = {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": 0.0,
                "intervals": [dict(start=index, end=index + 1, frame="wide") for index in range(count)]}
        self.assertEqual(len(validate_edit_plan(plan, 0.0, count)["intervals"]), count)
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder, "plan.json")
            path.write_text(json.dumps(plan), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, str(MOST_SHOTS)):
                load_edit_plan(path, 0.0, count)


class Reuse(unittest.TestCase):
    def test_publishing_does_not_make_the_clips_again(self):
        names = {path.name for path in manifest.rendering_code()}
        self.assertTrue({"cutter.py", "framer.py", "speaking.py", "duo.py", "title.py", "frame_shots.py", "jaune.py", "reading.py"} <= names)
        self.assertFalse({"publication_send.py", "app_service.py", "cli.py", "schedchie.py", "content_rewards.py"} & names)


    def test_a_newer_shorty_keeps_the_clips_already_made(self):
        from tools import batch as batches

        with tempfile.TemporaryDirectory() as directory:
            root, made = Path(directory), []
            source, plan, transcript = root / "video.mp4", root / "approved.json", root / "transcript.json"
            source.write_bytes(b"source"), plan.write_text("{}", encoding="utf8"), transcript.write_text("{}", encoding="utf8")

            def cut(**options):
                made.append(options["start_time"])
                Path(options["output_path"]).write_bytes(b"clip")

            def launch(version, end=2, keep=True, title=False):
                made.clear()
                request = batches.BatchRequest(str(source), str(plan), out_dir=str(root / "clips"), prefix="case", no_title=True, no_subs=True,
                                               encoder="cpu", campaign_run=True, skip_existing=keep)
                request.no_title = not title
                with patch.object(batches, "get_video_metadata", return_value=None), patch.object(batches, "check_and_clean_on_video_switch"), \
                        patch("tools.curation.load_curated_plan", return_value=([dict(start=1, end=end, caption="c", hook_title="T")], transcript)), \
                        patch("tools.manifest.render_library_digest", return_value=version), patch.object(batches, "cut_and_reframe", cut):
                    self.assertEqual(batches.render_batch(request)["render_errors"], {})
                return len(made)

            self.assertEqual(launch("old"), 1)
            self.assertEqual(launch("new"), 0)
            self.assertEqual(launch("new", title=True), 0)  # Another default is not another request.
            saved = manifest.get_manifest_path(root / "clips" / "case_001.mp4")
            data = json.loads(saved.read_text(encoding="utf-8"))
            del data["metadata"]["request_hash"], data["metadata"]["preparation_hash"]  # A lot made before.
            saved.write_text(json.dumps(data), encoding="utf-8")
            self.assertEqual(launch("new"), 0)
            self.assertEqual(launch("new", keep=False), 1)
            self.assertEqual(launch("new", end=3), 1)  # Another passage is another clip.
            (root / "clips" / "case_001.mp4").write_bytes(b"damaged")
            self.assertEqual(launch("new", end=3), 1)


class Download(unittest.TestCase):
    def test_a_shorter_file_than_announced_is_refused_and_put_aside(self):
        from tools import downloader

        with tempfile.TemporaryDirectory() as folder:
            video = Path(folder, "v.mp4")
            for received, accepted in ((2700, True), (2695, True), (540, False)):
                video.write_bytes(b"video")
                with self.subTest(received=received), patch("tools.ffmpeg.get_video_metadata", return_value={"duration": received}):
                    if accepted:
                        downloader._refuse_incomplete(video, 2700)
                    else:
                        self.assertRaises(ValueError, downloader._refuse_incomplete, video, 2700)
                    self.assertEqual(video.is_file(), accepted)


class Transcription(unittest.TestCase):
    def test_a_long_video_is_given_time_and_a_failure_is_told(self):
        import httpx

        from tools import transcription_providers as providers

        failures = []
        with tempfile.TemporaryDirectory() as folder, patch("httpx.post", side_effect=httpx.ReadTimeout("late")) as post:
            sound = Path(folder, "v.wav")
            sound.write_bytes(b"sound")
            self.assertIsNone(providers.transcribe_cloud(sound, {"ELEVENLABS_API_KEY": "x"}, 7200, failures=failures))
        self.assertEqual(post.call_args.kwargs["timeout"].read, 7200)
        self.assertEqual(post.call_count, 1)  # Already billed: never sent twice.
        self.assertEqual(failures, ["elevenlabs (ReadTimeout)"])

    def test_the_service_is_used_as_soon_as_its_key_is_there(self):
        from tools import transcriber

        for asked, used in (({}, True), ({"SHORTY_LOCAL_STT": "1"}, False), ({"SHORTY_ALLOW_CLOUD": "0"}, False)):
            with (tempfile.TemporaryDirectory() as folder, patch.dict(os.environ, asked),
                  patch("tools.transcription_providers.configured_keys", return_value={"ELEVENLABS_API_KEY": "x"}),
                  patch("tools.transcription_providers.transcribe_cloud", return_value={"segments": [], "words": [], "source": "elevenlabs"}) as cloud,
                  patch.object(transcriber, "transcribe_audio", return_value={"segments": []})):
                for name in {"SHORTY_LOCAL_STT", "SHORTY_ALLOW_CLOUD"} - set(asked):
                    os.environ.pop(name, None)
                video = Path(folder, "v.wav")
                with wave.open(str(video), "wb") as sound:
                    sound.setnchannels(1), sound.setsampwidth(2), sound.setframerate(16000)
                    sound.writeframes(bytes(32000))
                transcriber.process_video_to_transcript(video, output_json=Path(folder, "t.json"))
                with self.subTest(asked=asked):
                    self.assertEqual(cloud.called, used)


if __name__ == "__main__":
    unittest.main()
