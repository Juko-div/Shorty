"""Commandes FFmpeg du rendu de production, comparées sans rendu par tests/test_render_commands.py.

    python scripts/render_commands.py show CAS ...    afficher ce que lancent des combinaisons d'options
    python scripts/render_commands.py update          remplacer la référence, chaque différence étant expliquée

FFmpeg et les détecteurs sont remplacés. Tout le reste est le vrai code : textes, images de titre, calques.
"""
import argparse
import contextlib
import hashlib
import io
import json
import os
import random
import re
import shutil
import subprocess
import sys
import tempfile
import zlib
from pathlib import Path
from unittest.mock import patch

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
REFERENCE = ROOT / "tests" / "references" / "commands.json"
WORDS = (("Honestly", 1.10, 1.50), ("this", 1.55, 1.75), ("fucking", 1.80, 2.15), ("idea.", 2.20, 2.60),
         ("It", 2.75, 2.90), ("made", 2.95, 3.20), ("$5000", 3.30, 3.90), ("in", 4.00, 4.10), ("one", 4.15, 4.35),
         ("shit", 4.40, 4.70), ("week,", 4.75, 5.10), ("then", 5.30, 5.50), ("50k", 5.60, 6.00), ("more.", 6.10, 6.50))
LONG, SHORT = (1.0, 7.0), (1.0, 1.9)  # Drawn captions are really drawn, so those clips stay short.


def shots(*intervals, start=1.0, **extra):
    return {**extra, "schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": start,
            "intervals": [dict(zip(("start", "end", "frame"), item[:3]), **(item[3] if len(item) > 3 else {}))
                          for item in intervals]}


FOCUS = dict(x=0.3, track=[[0.0, 0.3], [2.5, 0.7]])
SPLIT, PANELS = dict(x=0.25, second_x=0.75), dict(x=0.75, seam=0.5)
CUTS = shots((0, 2, "focus", FOCUS), (2, 4, "split", SPLIT), (4, 6, "wide"))
SPECIAL = shots((0, 2, "panels", PANELS), (2, 4, "typography"), (4, 6, "focus", dict(x=0.6)), montage_version=6)
BROLL = shots((0, 1.5, "auto"), (1.5, 3, "broll", dict(media="<logo>", motion="pan_left")),
              (3, 4.5, "broll", dict(media="<source>", motion="none")), (4.5, 6, "focus", dict(x=0.9)))
AUTO = shots((0, 6, "auto"), montage_version=6)
TALK = {**shots((0, 6, "focus", dict(x=0.4)), montage_version=6),
        "turns": [dict(speaker="A", start=0, end=3), dict(speaker="B", start=3, end=6)]}
ANCHORED = {**CUTS, "approved_bounds": [1.5, 6.2], "audio_boundaries": {
    "start_word": dict(word="this", start=1.55, end=1.75, time=1.62),
    "end_word": dict(word="50k", start=5.6, end=6.0, time=5.9)}}
ONE_SHOT, TWO_SHOTS = [(0.0, 6.0, 90)], [(0.0, 2.5, 40), (2.5, 6.0, 200, 260)]
DUO = dict(type="duo", crop_x=60, cx=160, left_x=160.0, right_x=470.0, left_y=130.0, right_y=150.0)
SOLO = dict(DUO, type="solo")
HYBRID = [dict(SOLO, st=0.0, et=2.0), dict(DUO, st=2.0, et=4.0), dict(SOLO, st=4.0, et=6.0, crop_x=300, cx=400)]
LOGO = dict(watermark_path="<logo>")
CARD = dict(end_cta=dict(file="<logo>", duration=2.0, vertical_crop=[0.1, 0.8]))
TITLE = "Une idée à 5000 dollars"

RUDE = {"scenes": [
    {"type": "zigzag", "start": 0.05, "end": 0.45, "amorce": [dict(text="shit", start=0.05, end=0.15)],
     "hero": dict(text="shit", start=0.15, end=0.35, font="serif"),
     "resolution": dict(words=[dict(text="fucking", start=0.35, end=0.45)])},
    {"type": "narrative_flow", "start": 0.5, "end": 0.85,
     "words": [dict(text="fucking", start=0.5, end=0.65), dict(text="idea", start=0.65, end=0.85)]}]}

# Keys starting with « _ » describe the situation. The others are options of cut_and_reframe.
CASES = {
    # Framing, with and without faces.
    "smart_center": dict(mode="smart"),
    "smart_one_shot": dict(mode="smart", _shots=ONE_SHOT),
    "smart_two_shots": dict(mode="smart", _shots=TWO_SHOTS),
    "smart_podcast_near": dict(mode="smart", is_podcast=True, _speakers=(None, 200.0, 400.0)),
    "smart_podcast_far": dict(mode="smart", is_podcast=True, _speakers=(None, 90.0, 560.0)),
    "smart_far": dict(mode="smart", _speakers=(300.0, 90.0, 560.0)),
    "smart_single": dict(mode="smart", _speakers=(210.0, None, None)),
    "full_center": dict(mode="full"),
    "full_speaker": dict(mode="full", _speakers=(500.0, None, None)),
    "full_one_shot": dict(mode="full", _shots=ONE_SHOT),
    "full_two_shots": dict(mode="full", _shots=TWO_SHOTS),
    "full_hybrid": dict(mode="full", duo_mode="split", _hybrid=HYBRID),
    "full_hybrid_duo": dict(mode="full", duo_mode="smart", _hybrid=[dict(DUO, st=0.0, et=6.0)]),
    "full_hybrid_two_duos": dict(mode="full", duo_mode="split",
                                 _hybrid=[dict(DUO, st=0.0, et=3.0), dict(DUO, st=3.0, et=6.0, left_x=200.0)]),
    "full_hybrid_solo": dict(mode="full", duo_mode="split", _hybrid=[HYBRID[0], HYBRID[2]]),
    "full_hybrid_one_solo": dict(mode="full", duo_mode="split", _hybrid=[dict(SOLO, st=0.0, et=6.0)]),
    "full_hybrid_nothing": dict(mode="full", duo_mode="split", _shots=ONE_SHOT),
    "stream_split": dict(mode="stream_split", hook_title=TITLE),
    "split": dict(mode="split"),
    "card": dict(mode="card", hook_title=TITLE),
    "card_one_shot": dict(mode="crop_card_1to1", _shots=ONE_SHOT),
    "card_title_two_shots": dict(mode="crop_card_title", hook_title=TITLE, _shots=TWO_SHOTS),
    "blur": dict(mode="blur", hook_title=TITLE, title_duration=2.0),
    "square": dict(mode="square", hook_title=TITLE),
    "square_black": dict(mode="square_black"),
    "square_option_black": dict(mode="1:1", square_bg="black"),
    "vertical_native": dict(mode="smart", _source="native"),
    "vertical_small": dict(mode="full", _source="vertical"),
    "vertical_card": dict(mode="card", _source="vertical"),
    "vertical_auto_plan": dict(mode="full", _source="vertical", edit_plan=AUTO),
    "vertical_split": dict(mode="split", _source="vertical"),
    "narrow": dict(mode="full", _source="narrow"),
    "narrow_hybrid": dict(mode="full", duo_mode="split", _source="narrow", _hybrid=HYBRID),
    "unknown_mode": dict(mode="autre", _speakers=(210.0, None, None)),
    # Planned shots.
    "shots": dict(mode="full", edit_plan=CUTS, hook_title=TITLE, title_duration=3.0),
    "shots_campaign": dict(mode="full", edit_plan={**CUTS, "montage_version": 6}, hook_title=TITLE),
    "shots_campaign_card": dict(mode="crop_card_title", edit_plan={**CUTS, "montage_version": 6}, hook_title=TITLE),
    "shots_card_auto": dict(mode="card", edit_plan=AUTO),
    "shots_one": dict(mode="full", edit_plan=shots((0, 6, "wide"), montage_version=6)),
    "shots_broll": dict(mode="full", edit_plan=BROLL, **LOGO),
    "shots_broll_only": dict(mode="full", edit_plan=shots((0, 6, "broll", dict(media="<logo>")))),
    "shots_special": dict(mode="full", edit_plan=SPECIAL, hook_title=TITLE, bleep=True),
    "shots_special_card": dict(mode="card", edit_plan=SPECIAL),
    "shots_special_difference": dict(mode="full", edit_plan=SPECIAL, sub_template="difference"),
    "shots_anchored": dict(mode="full", edit_plan=ANCHORED),
    "focus_speaker": dict(mode="full", framing_focus="speaker", _podcast=TALK),
    "focus_scene": dict(mode="full", framing_focus="scene", preserve_illustrations=True, duo_mode="split", _podcast=CUTS),
    # Dressing.
    "colour": dict(mode="full", exposure=0.25, sharpen=True, video_filter=" hue=s=0.7,eq=contrast=1.1 "),
    "sharpen_amount": dict(mode="full", sharpen=1.3, exposure=0.0),
    "title_details": dict(mode="full", hook_title=TITLE, guest_name="Invité", title_keywords=["idée"], title_duration=1.5,
                          title_font="assets/fonts/Inter-Bold.ttf"),
    "title_advercase": dict(mode="full", hook_title=TITLE, sub_template="advercase_yellow"),
    "title_disabled": dict(mode="full", hook_title=TITLE, enable_title=False),
    "title_blank": dict(mode="full", hook_title="  "),
    "logo_top_right": dict(mode="full", hook_title=TITLE, **LOGO, **CARD,
                           watermark_config=dict(position="top_right", scale_width=150, margin_x=10, margin_y=20)),
    "logo_bottom_right": dict(mode="full", **LOGO, watermark_config=dict(position="bottom_right")),
    "logo_top_left": dict(mode="full", **LOGO, watermark_config=dict(position="top_left")),
    "logo_unknown": dict(mode="full", **LOGO, watermark_config=dict(position="ailleurs")),
    "logo_absent": dict(mode="full", watermark_path="absent.png", end_cta="absent.png"),
    "end_card_center": dict(mode="full", end_cta=dict(file="<logo>", position="center", scale_width=500)),
    "end_card_top": dict(mode="full", end_cta=dict(file="<logo>", position="top_center", duration=60)),
    "end_card_file": dict(mode="full", end_cta="<logo>"),
    "pixel": dict(mode="full", intro="pixel", exposure=0.2, hook_title=TITLE),
    "pixel_silent": dict(mode="full", intro="pixel", intro_sound=False, enable_subtitles=False),
    "flash": dict(mode="full", intro="flash", hook_title=TITLE, sharpen=True, **LOGO),
    "flash_shots": dict(mode="full", intro="flash", edit_plan=BROLL, intro_sound=False, text_sfx="pop"),
    "flash_square": dict(mode="square", intro="flash"),
    "flash_refused": dict(mode="full", intro="flash", text_sfx="click", _matte=0.0),
    "flash_broken": dict(mode="full", intro="flash", is_podcast=True, podcast_sfx=True, _matte=None),
    # Sound.
    "bleep_duck": dict(mode="blur", bleep=True),
    "bleep_beep": dict(mode="blur", bleep=True, bleep_sound="beep"),
    "bleep_coin": dict(mode="blur", bleep=True, bleep_sound="coin", money_sfx=True),
    "bleep_nothing": dict(mode="blur", bleep=True, money_sfx=True, _clip=(1.0, 1.79)),
    "bleep_one": dict(mode="blur", bleep=True, money_sfx=True, _clip=(1.0, 4.2)),
    "loudness_off": dict(mode="blur", loudnorm=False),
    "loudness_off_bleep": dict(mode="blur", loudnorm=False, bleep=True, bleep_sound="bell"),
    "text_sfx_title": dict(mode="blur", hook_title=TITLE, text_sfx="keyboard"),
    "text_sfx_kenney": dict(mode="blur", text_sfx="kenney/click_001", source_caption_policy="complement",
                            _source_captions=[(0.0, 1.2)]),
    "podcast_sfx": dict(mode="blur", is_podcast=True, podcast_sfx=True),
    "podcast_sfx_talk": dict(mode="full", is_podcast=True, podcast_sfx=True, edit_plan=TALK),
    "podcast_sfx_and_text": dict(mode="blur", is_podcast=True, podcast_sfx=True, text_sfx="tick"),
    "podcast_sfx_refused": dict(mode="blur", podcast_sfx=True),
    # Plain captions.
    "captions_off": dict(mode="blur", enable_subtitles=False),
    "captions_none": dict(mode="blur", sub_template="none"),
    "captions_no_words": dict(mode="blur", bleep=True, money_sfx=True, _transcript=False),
    "captions_simple": dict(mode="blur", sub_template="simple"),
    "captions_difference": dict(mode="square", sub_template="difference"),
    "captions_source_complement": dict(mode="blur", source_caption_policy="complement",
                                       _source_captions=[(0.5, 1.5), (3.0, 4.0)]),
    "captions_source_difference": dict(mode="blur", source_caption_policy="complement", sub_template="difference",
                                       _source_captions=[(0.5, 1.5)]),
    "captions_source_preserve": dict(mode="blur", source_caption_policy="preserve", _source_captions=[(0.5, 1.5)]),
    "captions_source_nothing": dict(mode="blur", source_caption_policy="preserve"),
    # Drawn captions, second encoding.
    "editorial": dict(mode="full", sub_template="editorial", hook_title=TITLE, _clip=SHORT),
    "editorial_podcast": dict(mode="crop_card_title", sub_template="editorial_hybrid", is_podcast=True, podcast_sfx=True,
                              bleep=True, _clip=(1.7, 2.7)),
    "editorial_excluded": dict(mode="full", sub_template="editorial_cinema", source_caption_policy="complement",
                               _source_captions=[(0.2, 0.6)], _clip=SHORT),
    "editorial_plan": dict(mode="full", sub_template="editorial", _plan="rude", bleep=True, _clip=SHORT),
    "editorial_plan_kept": dict(mode="full", sub_template="editorial", _plan="rude", _clip=SHORT),
    "spatial": dict(mode="full", sub_template="spatial", _clip=SHORT),
    "spatial_plan": dict(mode="full", sub_template="spatial", _plan="editorial", _clip=SHORT),
    "kinetic": dict(mode="full", sub_template="kinetic", text_sfx="keyboard", _clip=SHORT),
    "kinetic_plan": dict(mode="card", sub_template="kinetic_stack", _plan="kinetic", bleep=True, _clip=(1.0, 2.2)),
    "kinetic_excluded": dict(mode="full", sub_template="kinetic", _plan="kinetic", source_caption_policy="complement",
                             _source_captions=[(0.2, 0.6)], _clip=SHORT),
    "motion": dict(mode="full", sub_template="motion", _clip=SHORT),
    "motion_card": dict(mode="card", sub_template="motion_broll", source_caption_policy="complement",
                        _source_captions=[(0.2, 0.4)], _clip=SHORT),
    "motion_shots": dict(mode="full", sub_template="motion", _plan="motion", _clip=SHORT,
                         edit_plan=shots((0, 0.9, "focus", dict(x=0.4)), montage_version=6)),
    "drawn_no_words": dict(mode="full", sub_template="kinetic", _transcript=False),
    "drawn_wrong_plan": dict(mode="full", sub_template="motion", _plan="kinetic"),
    # Bounds, files, encoders and failures.
    "snapped": dict(mode="blur", snap_boundaries=True, _clip=(1.3, 5.45)),
    "very_short": dict(mode="blur", _clip=(1.0, 1.1)),
    "default_folder": dict(mode="blur", _output=False),
    "kept_files": dict(mode="full", hook_title=TITLE, keep_intermediates=True, edit_plan=SPECIAL),
    "kept_base": dict(mode="full", sub_template="kinetic", _plan="kinetic", keep_intermediates=True, _clip=SHORT),
    "source_in_input": dict(mode="blur", _source="input"),
    "missing_source": dict(mode="full", _source="absent"),
    "encoder_nvenc": dict(mode="blur", encoder="nvenc", _hardware=["h264_nvenc"]),
    "encoder_auto_none": dict(mode="full", encoder="auto", edit_plan=CUTS),
    "encoder_auto_qsv": dict(mode="full", encoder="auto", edit_plan=CUTS, _hardware=["h264_qsv"]),
    "encoder_refused": dict(mode="full", encoder="qsv", edit_plan=CUTS, _hardware=["h264_qsv"], _refused=["h264_qsv"]),
    "encoder_refused_kinetic": dict(mode="full", sub_template="kinetic", _plan="kinetic", encoder="qsv", _hardware=["h264_qsv"],
                                    _refused=["h264_qsv"], _clip=SHORT),
    "encoder_refused_editorial": dict(mode="full", sub_template="editorial", _plan="editorial", encoder="nvenc", _hardware=["h264_nvenc"],
                                      _refused=["h264_nvenc"], _clip=SHORT),
    "encoder_refused_motion": dict(mode="full", sub_template="motion", _plan="motion", encoder="qsv", _hardware=["h264_qsv"],
                                   _refused=["h264_qsv"], _clip=SHORT),
    "encoding_fails_kinetic": dict(mode="full", sub_template="kinetic", _plan="kinetic", hook_title=TITLE, _refused_pictures=True,
                                   _clip=SHORT),
    "encoding_fails_motion": dict(mode="full", sub_template="motion", _plan="motion", _refused_pictures=True, _clip=SHORT),
    "encoding_fails": dict(mode="full", hook_title=TITLE, _refused=["libx264"]),
    "encoding_writes_nothing": dict(mode="full", _empty=True),
    # The commands that caption a whole video.
    "whole_editorial": dict(_whole="editorial", _shots=ONE_SHOT),
    "whole_kinetic": dict(_whole="kinetic", _shots=TWO_SHOTS),
    "whole_kinetic_unframed": dict(_whole="kinetic", reframe=False),
}


def _mixed_cases(count=60):
    """Add combinations nobody thought of, always the same ones."""
    choose = random.Random(3).choice
    choices = dict(
        mode=("smart", "full", "split", "stream_split", "card", "crop_card_title", "blur", "square", "square_black"),
        _shots=(None, None, ONE_SHOT, TWO_SHOTS), _speakers=((None, None, None), (300.0, 150.0, 480.0)),
        duo_mode=("speaker", "split"), _hybrid=(None, HYBRID), hook_title=(None, TITLE), title_duration=(None, 2.5),
        sub_template=("simple", "karaoke", "difference", "gadzhi_yellow", "none"), exposure=(None, -0.2),
        sharpen=(False, True), video_filter=(None, "hue=s=0.5"), intro=("none", "none", "pixel"),
        text_sfx=("none", "none", "pop"), watermark_path=(None, "<logo>"), end_cta=(None, CARD["end_cta"]),
        bleep=(False, True), bleep_sound=("duck", "beep", "coin"), money_sfx=(False, True), loudnorm=(True, True, False),
        _plan_choice=(None, None, CUTS, SPECIAL, BROLL, AUTO), _source_captions=((), (), [(1.0, 2.0)]),
    )
    for index in range(count):
        options = {name: choose(values) for name, values in choices.items()}
        plan = options.pop("_plan_choice")
        if plan and options["mode"] in (("full", "smart", "split", "card", "crop_card_title")
                                        if plan.get("montage_version") else ("full", "smart", "split")):
            options["edit_plan"] = plan
        if options["_source_captions"]:
            options["source_caption_policy"] = "complement"
        yield f"mixed_{index:02d}", options


CASES.update(_mixed_cases())


def make_inputs(folder):
    from tools.ffmpeg import get_ffmpeg_exe

    def video(name, size, seconds):
        subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", f"testsrc2=s={size}:r=25:d={seconds}",
                        "-f", "lavfi", "-i", f"sine=d={seconds}", "-c:v", "libx264", "-preset", "ultrafast",
                        "-c:a", "aac", str(folder / f"{name}.mp4")], check=True, stdin=subprocess.DEVNULL)

    video("source", "640x360", 1.2)
    video("vertical", "360x640", 0.2)
    video("narrow", "480x640", 0.2)
    video("native", "1080x1920", 0.2)
    video("encoded", "270x480", 1.2)
    from PIL import Image

    Image.new("RGBA", (120, 40), (255, 160, 40, 230)).save(folder / "logo.png")
    (folder / "transcript.json").write_text(json.dumps({"language": "en", "duration": 8.0, "segments": [{
        "start": WORDS[0][1], "end": WORDS[-1][2], "text": " ".join(w[0] for w in WORDS),
        "words": [{"word": w, "start": a, "end": b} for w, a, b in WORDS]}]}), encoding="utf-8")


class FakeProcess:
    """Stands for FFmpeg. Notes the command and the pictures it receives, then leaves a small video."""

    def __init__(self, trace, command, **options):
        self.args, self.trace = command, trace
        self.returncode, output = 0, b""
        arguments = [str(item) for item in command[1:]]
        codecs = [arguments[i + 1] for i, item in enumerate(arguments[:-1]) if item == "-c:v"]
        if arguments[-3:-1] == ["-f", "null"]:
            self.returncode = 0 if codecs[0] in trace.hardware else 1
            trace.commands.append([f"essai de {codecs[0]}"])
        else:
            trace.commands.append(trace.readable(arguments))
            if arguments[-1] == "-":
                width, height = map(int, re.search(r"scale=(\d+):(\d+)(?::flags=area,format=rgb24)?\[(?:thumb|look)\]", " ".join(arguments)).groups())
                count = int(arguments[arguments.index("-frames:v") + 1]) if "-frames:v" in arguments else 2
                output = bytes(count * width * height * 3)
            elif codecs[0] in trace.refused or (trace.refused_pictures and options.get("stdin") == subprocess.PIPE):
                self.returncode = 1
            elif trace.empty:
                Path(arguments[-1]).touch()
            else:
                shutil.copyfile(trace.inputs / "encoded.mp4", arguments[-1])
        text = options.get("text") or options.get("encoding")
        self.stdout = io.StringIO(output.decode()) if text else io.BytesIO(output)
        error = "refus simulé\n" if self.returncode else ""
        self.stderr = io.StringIO(error) if text else io.BytesIO(error.encode())
        self.stdin = Pictures(trace) if options.get("stdin") == subprocess.PIPE else None

    def communicate(self, input=None, timeout=None):
        return self.stdout.read(), self.stderr.read()

    def poll(self):
        return self.returncode

    def wait(self, timeout=None):
        return self.returncode

    def kill(self):
        pass

    def __enter__(self):
        return self

    def __exit__(self, *_):
        pass


class Pictures:
    def __init__(self, trace):
        self.trace, self.count, self.checksum, self.closed = trace, 0, 0, False

    def write(self, data):
        self.count += 1
        self.checksum = zlib.crc32(data, self.checksum)  # Much faster than a hash on raw pictures.

    def flush(self):
        pass

    def close(self):
        if not self.closed:
            self.closed = True
            self.trace.commands.append([f"{self.count} images reçues, {self.checksum:08x}"])


class Trace:
    def __init__(self, inputs, folder, options):
        self.inputs, self.folder, self.commands, self.decisions = inputs, folder, [], []
        self.hardware, self.refused = options.get("_hardware", ()), options.get("_refused", ())
        self.refused_pictures = options.get("_refused_pictures", False)
        self.empty = options.get("_empty", False)

    def text(self, value):
        """Replace what changes from one run to the next. A written file is named after its content."""
        for folder, name in ((self.folder, "<work>"), (self.inputs, "<inputs>"), (ROOT, "<shorty>")):
            for written in (str(folder), folder.as_posix(), folder.as_posix().replace(":", r"\:")):
                value = value.replace(written, name)
        if value.startswith("<"):
            value = value.replace("\\", "/")

        def name(match):
            path = self.folder / match.group(1)
            if path.suffix not in (".ass", ".png"):
                return "<work>/" + re.sub(r"[0-9a-f]{32}|(?<=_)[0-9a-f]{6}(?=\.)", "*", match.group(1))
            return f"<{path.suffix[1:]} {hashlib.sha256(path.read_bytes()).hexdigest()[:16]}>"

        return re.sub(r"<work>/([^\s'\":,;]+)", name, value)

    def readable(self, arguments):
        """One line per filter, and one for the options between the filter graphs."""
        lines, options = [], []
        for item in arguments:
            if options and options[-1] == "-filter_complex":
                lines += [" ".join(options), *(self.text(part) for part in item.split(";"))]
                options = []
            else:
                options.append(self.text(item))
        return [*lines, " ".join(options)]

    def decision(self, name, value):
        def fake(*args, **kwargs):
            given = [str(item).replace("\\", "/") for item in args] + [f"{key}={item}" for key, item in sorted(kwargs.items())]
            self.decisions.append(self.text(f"{name} : {', '.join(given)}"))
            return value() if callable(value) else value
        return fake


def _framer(options, found):
    """Stands for the framer: the people announced by the case, written as the shots it would return."""
    def fake(source, start, end, *, ratio, split):
        found.decision("cadreur", None)(source, start, end, ratio=ratio, split=split)
        shots, length = [], end - start
        if split and options.get("_hybrid"):
            for item in options["_hybrid"]:
                shot = {"start": item["st"], "end": item["et"], "frame": "focus", "x": 0.4}
                if item["type"] == "duo":
                    shot = {**shot, "frame": "areas", "top": [10, 10, 225, 200], "bottom": [240, 20, 225, 200]}
                    del shot["x"]
                shots.append(shot)
        for left, right, x, *after in () if shots else options.get("_shots") or [(0.0, length, 219)]:
            shot = {"start": left, "end": right, "frame": "focus", "x": (x + 101) / 640}
            shots.append({**shot, "track": [[left, shot["x"]], [right, (after[0] + 101) / 640]]} if after else shot)
        shots = [shot for shot in shots if shot["start"] < length]
        shots[-1]["end"] = length
        return shots
    return fake


def _resolved(value, inputs):
    if isinstance(value, dict):
        return {key: _resolved(item, inputs) for key, item in value.items()}
    if isinstance(value, (list, tuple)):
        return type(value)(_resolved(item, inputs) for item in value)
    return {"<logo>": str(inputs / "logo.png"), "<source>": str(inputs / "source.mp4")}.get(value, value) \
        if isinstance(value, str) else value


def _render(options, inputs, folder):
    from scripts.render_references import plan_file

    call = {key: value for key, value in _resolved(options, inputs).items() if not key.startswith("_")}
    source = inputs / f"{options.get('_source', 'source')}.mp4"
    if options.get("_whole"):
        from tools.editorial_subtitles import render_editorial_clip
        from tools.kinetic_subtitles import render_kinetic_clip

        words = [{"word": w, "start": a, "end": b} for w, a, b in WORDS]
        whole = {"editorial": render_editorial_clip, "kinetic": render_kinetic_clip}[options["_whole"]]
        return whole(str(source), str(folder / "clip.mp4"), words=words, start=1.0, duration=0.8, layout_mode="full", **call)
    from tools.cutter import cut_and_reframe

    if options.get("_plan"):
        call["editorial_plan"] = RUDE if options["_plan"] == "rude" else json.loads(plan_file(options["_plan"]).read_text(encoding="utf-8"))
    if options.get("_transcript", True):
        call["transcript_path"] = inputs / "transcript.json"
    if options.get("_output", True):
        call["output_path"] = folder / "clip.mp4"
    start, end = options.get("_clip", LONG)
    if options.get("_source") == "input":  # A bare name is also looked for in the input folder.
        (folder / "input").mkdir()
        shutil.copyfile(inputs / "source.mp4", folder / "input" / "source.mp4")
        with contextlib.chdir(folder):
            return cut_and_reframe("source.mp4", start, end, encoder="cpu", snap_boundaries=False, **call)
    return cut_and_reframe(source, start, end, **{"encoder": "cpu", "snap_boundaries": False, **call})


def trace(case, inputs):
    """Run the production function and return what it asked for."""
    from tools import clip_fx, ffmpeg

    options = CASES[case]
    matte = options.get("_matte", 0.4)

    def alpha(frame, *_):
        result = np.zeros(frame.shape[:2], np.float32)
        result[:, :int(frame.shape[1] * matte)] = 1
        return result

    def segmenter():
        if matte is None:
            raise FileNotFoundError("Aucun modèle")
        return None, True

    def occupancy(frame, *_):
        maps = np.zeros((*frame.shape[:2], 4), np.float32)
        maps[frame.shape[0] // 3:, :, 0] = 1
        return maps

    real, executable = subprocess.Popen, ffmpeg.get_ffmpeg_exe()

    def launch(command, *args, **kwargs):
        if str(command[0]) != executable:
            return real(command, *args, **kwargs)  # Python asks Windows for its version this way.
        return FakeProcess(found, command, **kwargs)

    with tempfile.TemporaryDirectory() as temporary:
        folder = Path(temporary).resolve()
        found = Trace(inputs, folder, options)
        quiet = io.StringIO()
        with (
            contextlib.redirect_stdout(quiet), contextlib.redirect_stderr(quiet),
            patch.object(subprocess, "Popen", launch),
            patch.object(ffmpeg, "_CACHED_ENCODER_INFO", None),
            patch("tools.cutter.DEFAULT_TEMP_DIR", folder), patch("tools.cutter.DEFAULT_OUTPUT_DIR", folder / "output"),
            patch("tools.reframer.detect_camera_cuts_and_crops", found.decision("plans", options.get("_shots") or [])),
            patch("tools.reframer.detect_speaker_positions",
                  found.decision("visages", options.get("_speakers", (None, None, None)))),
            patch("tools.decide.framer.choose", _framer(options, found)),
            patch("tools.reframer.analyze_hybrid_segments", found.decision("duo", options.get("_hybrid"))),
            patch("tools.subtitles_detector.detect_caption_intervals",
                  found.decision("sous-titres source", tuple(options.get("_source_captions", ())))),
            patch("tools.podcast.prepare_podcast",
                  found.decision("podcast", (None, None, _resolved(options.get("_podcast"), inputs)))),
            patch("tools.bleeper.get_or_create_elastic_duck", lambda length, **_: ROOT / f"canard de {length:.3f} s"),
            patch.object(clip_fx, "segmenter", segmenter), patch.object(clip_fx, "portrait_alpha", alpha),
            patch("tools.spatial_subtitles.occupancy", occupancy),
        ):
            try:
                result = str(_render(options, inputs, folder))
            except Exception as error:
                result = f"{type(error).__name__} : {error}"
        left = sorted(found.text(path.as_posix()) for path in folder.rglob("*") if path.is_file())
        return {"decisions": found.decisions, "commands": found.commands, "result": found.text(result), "files": left}


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("show").add_argument("cases", nargs="+", choices=CASES, metavar="CAS")
    commands.add_parser("update")
    args = parser.parse_args()
    os.chdir(ROOT)
    with tempfile.TemporaryDirectory() as temporary:
        inputs = Path(temporary).resolve()
        make_inputs(inputs)
        found = {case: trace(case, inputs) for case in (args.cases if args.command == "show" else CASES)}
    text = json.dumps(found, ensure_ascii=False, indent=1) + "\n"
    if args.command == "show":
        print(text)
    else:
        REFERENCE.write_text(text, encoding="utf-8", newline="\n")
        print(f"{len(found)} combinaisons enregistrées")


if __name__ == "__main__":
    main()
