"""Clips de référence du rendu de production, comparés par tests/test_render_references.py.

    python scripts/render_references.py clips DOSSIER     rendre les clips pour les regarder
    python scripts/render_references.py update CAS ...    remplacer des références, avec l'accord de l'utilisateur
"""
import argparse
import contextlib
import io
import json
import subprocess
import sys
import tempfile
import wave
from pathlib import Path

import av
import cv2
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
REFERENCES = ROOT / "tests" / "references"
START, DURATION = 1.0, 4.0
MOMENTS = (0.3, 1.2, 2.1, 3.0, 3.8)
WORDS = (("Honestly", 1.10, 1.50), ("this", 1.55, 1.75), ("fucking", 1.80, 2.15), ("idea", 2.20, 2.60),
         ("made", 2.75, 3.00), ("$5000", 3.05, 3.60), ("in", 3.70, 3.80), ("one", 3.85, 4.05), ("week.", 4.10, 4.60))


# Two renders of the same code are identical, see chantier 2. The margin only absorbs a codec update.
TOLERANCE = {"motion": 2, "image": 3, "sound": 1, "sound_length": 0}


def _shots(*intervals, **extra):
    return {**extra, "schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": START,
            "intervals": [dict(zip(("start", "end", "frame"), item[:3]), **item[3]) for item in intervals]}


# Campaigns mark their montage with a version, which selects another way of joining the shots.
CAMPAIGN = dict(montage_version=6)
CASES = {
    "full_duo": dict(mode="full", sub_template="duo", hook_title="Une idée à 5000 dollars", logo="bottom_right",
                     bleep=True, bleep_sound="beep", money_sfx=True),
    "full_kinetic": dict(mode="full", sub_template="kinetic", text_sfx="keyboard", enable_title=False, bleep=True,
                         edit_plan=_shots((0, 4, "focus", dict(x=0.3, track=[[0.0, 0.3], [3.5, 0.7]])))),
    "split_duo": dict(mode="split", sub_template="duo", hook_title="Deux points de vue", is_podcast=True,
                         podcast_sfx=True, title_duration=2.5, end_cta=dict(duration=1.0),
                         edit_plan=_shots((0, 2, "split", dict(x=0.25, second_x=0.75)), (2, 4, "focus", dict(x=0.7)),
                                          **CAMPAIGN)),
    "card_editorial": dict(mode="crop_card_title", sub_template="editorial", hook_title="Une idée à 5000 dollars",
                           exposure=0.3, sharpen=1.2),
    "square_motion": dict(mode="square", sub_template="motion", hook_title="Une idée à 5000 dollars",
                          intro="pixel"),
    "blur_jaune": dict(mode="blur", sub_template="jaune", hook_title="Une idée", guest_name="Invité",
                         logo="top_left", video_filter="hue=s=0.7", loudnorm=False),
}


def make_inputs(folder):
    """Build a detailed moving picture, one tone per word, a transcript and a logo."""
    from tools.ffmpeg import get_ffmpeg_exe

    rate = 48000
    time = np.arange(6 * rate) / rate
    sound = np.random.default_rng(7).normal(0, 0.002, time.size)
    sound += 0.03 * np.sin(2 * np.pi * 330 * time)  # Continuous, so that fades are audible at both ends.
    for index, (_, start, end) in enumerate(WORDS):
        inside = (time >= start) & (time < end)
        local = time[inside] - start
        pitch = 140 + 25 * (index % 4)
        voice = sum(np.sin(2 * np.pi * pitch * k * local) / k for k in range(1, 9))
        sound[inside] += 0.15 * voice * np.sin(np.pi * local / (end - start)) ** 0.5
    with wave.open(str(folder / "voice.wav"), "wb") as stream:
        stream.setnchannels(1)
        stream.setsampwidth(2)
        stream.setframerate(rate)
        stream.writeframes((np.clip(sound, -1, 1) * 32767).astype("<i2").tobytes())
    subprocess.run([get_ffmpeg_exe(), "-v", "error", "-y", "-f", "lavfi", "-i", "testsrc2=s=1280x720:r=30:d=6",
                    "-i", str(folder / "voice.wav"), "-vf", "eq=brightness=-0.15:saturation=0.6", "-c:v", "libx264",
                    "-crf", "16", "-pix_fmt", "yuv420p", "-c:a", "aac", "-b:a", "192k", "-shortest",
                    str(folder / "source.mp4")], check=True)
    (folder / "transcript.json").write_text(json.dumps({"language": "en", "duration": 6.0, "segments": [{
        "start": WORDS[0][1], "end": WORDS[-1][2], "text": " ".join(w[0] for w in WORDS),
        "words": [{"word": w, "start": a, "end": b} for w, a, b in WORDS]}]}), encoding="utf-8")
    logo = np.zeros((80, 240, 4), np.uint8)
    cv2.rectangle(logo, (4, 4), (235, 75), (40, 160, 255, 230), -1)
    cv2.putText(logo, "LOGO", (45, 55), cv2.FONT_HERSHEY_SIMPLEX, 1.5, (255, 255, 255, 255), 4)
    cv2.imwrite(str(folder / "logo.png"), logo)


def render(case, inputs, output):
    """Render one case with the production function.

    Framing is frozen when the case has an edit plan. Otherwise the face
    detector runs on a picture without faces and the engine centres the frame.
    """
    from tools.cutter import cut_and_reframe

    options = dict(CASES[case])
    if "logo" in options:
        options.update(watermark_path=inputs / "logo.png", watermark_config={"position": options.pop("logo")})
    if "end_cta" in options:
        options["end_cta"] = {**options["end_cta"], "file": str(inputs / "logo.png")}
    with contextlib.redirect_stdout(io.StringIO()):
        cut_and_reframe(inputs / "source.mp4", START, START + DURATION, transcript_path=inputs / "transcript.json",
                        output_path=output, encoder="cpu", snap_boundaries=False, **options)


def _bands(samples, rate):
    """Level in dB of 12 frequency bands every 50 ms."""
    size = rate // 20
    count = -(-len(samples) // size)
    samples = np.pad(samples, (0, count * size - len(samples)))  # Keep the very end of the clip.
    power = np.abs(np.fft.rfft(samples.reshape(count, size) * np.hanning(size), axis=1)) ** 2
    edges = np.unique(np.geomspace(3, power.shape[1], 13).astype(int))
    levels = np.stack([power[:, a:b].mean(axis=1) for a, b in zip(edges, edges[1:])], axis=1)
    return (10 * np.log10(levels + 1e-3)).astype(np.float32)


def measure(video):
    """Return facts, a small version of every frame, detailed key frames and the levels of each channel."""
    small, keys, sound, starts = [], [], [], {}
    with av.open(str(video)) as media:
        picture, audio = media.streams.video[0], media.streams.audio[0]
        fps, rate = float(picture.average_rate), audio.rate
        facts = {"size": [picture.width, picture.height], "fps": round(fps, 3), "audio": [rate, audio.channels]}
        wanted = [round(moment * fps) for moment in MOMENTS]
        for frame in media.decode(picture, audio):
            starts.setdefault(type(frame), round(frame.time, 3))
            if isinstance(frame, av.AudioFrame):
                sound.append(frame.to_ndarray())  # One row per channel.
                continue
            image = frame.to_ndarray(format="bgr24")
            if len(small) in wanted:
                keys.append(cv2.resize(image, None, fx=0.5, fy=0.5, interpolation=cv2.INTER_AREA))
            small.append(cv2.resize(image, (image.shape[1] // 30, image.shape[0] // 30), interpolation=cv2.INTER_AREA))
    facts.update(frames=len(small), video_start=starts[av.VideoFrame], audio_start=starts[av.AudioFrame])
    return facts, np.stack(small), keys, np.hstack([_bands(line, rate) for line in np.concatenate(sound, axis=1)])


def _blocks(a, b, size):
    """Mean difference of each block, so that a small moved element is not diluted."""
    difference = np.abs(a.astype(np.float32) - b.astype(np.float32)).mean(axis=2)
    height, width = (n // size * size for n in difference.shape)
    return difference[:height, :width].reshape(height // size, size, width // size, size).mean(axis=(1, 3))


def differences(found, expected):
    """Distances between two measures. Facts must be identical before anything is compared."""
    if found[0] != expected[0]:
        return {"facts": (found[0], expected[0])}
    length = min(len(found[3]), len(expected[3]))
    audible = np.maximum(found[3][:length], expected[3][:length]) > 0
    level = np.abs(np.maximum(found[3][:length], 0) - np.maximum(expected[3][:length], 0))
    return {
        "motion": float(np.abs(found[1].astype(int) - expected[1].astype(int)).max()),
        "image": max(float(_blocks(a, b, 20).max()) for a, b in zip(found[2], expected[2])),
        "sound": float(level[audible].max()) if audible.any() else 0.0,
        "sound_length": abs(len(found[3]) - len(expected[3])),
    }


def changes(found, expected):
    """Keep the differences that exceed the tolerance."""
    return {name: value for name, value in differences(found, expected).items()
            if name == "facts" or value > TOLERANCE[name]}


def save(case, measured):
    facts, small, keys, sound = measured
    np.savez_compressed(REFERENCES / f"{case}.npz", small=small, sound=sound)
    (REFERENCES / f"{case}.json").write_text(json.dumps(facts) + "\n", encoding="utf-8")
    for index, image in enumerate(keys):
        cv2.imwrite(str(REFERENCES / f"{case}_{index}.webp"), image, [cv2.IMWRITE_WEBP_QUALITY, 101])  # Lossless.


def load(case):
    with np.load(REFERENCES / f"{case}.npz") as data:
        small, sound = data["small"], data["sound"]
    keys = [cv2.imread(str(REFERENCES / f"{case}_{index}.webp")) for index in range(len(MOMENTS))]
    return json.loads((REFERENCES / f"{case}.json").read_text(encoding="utf-8")), small, keys, sound


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("clips").add_argument("folder", type=Path)
    commands.add_parser("update").add_argument("cases", nargs="+", choices=CASES)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as temporary:
        inputs = Path(temporary)
        make_inputs(inputs)
        cases = list(CASES) if args.command == "clips" else args.cases
        folder = args.folder.resolve() if args.command == "clips" else inputs
        folder.mkdir(parents=True, exist_ok=True)
        for case in cases:
            render(case, inputs, folder / f"{case}.mp4")
            if args.command == "update":
                save(case, measure(folder / f"{case}.mp4"))
            print(case)


if __name__ == "__main__":
    main()
