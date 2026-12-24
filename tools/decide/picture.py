"""What the framed picture shows: where the person stands, and how bright it is. Looked at before rendering, never during."""
import hashlib
import json
import math
import subprocess
import tempfile
from dataclasses import replace
from pathlib import Path

import numpy as np

from tools.clip_files import canvas, prepare
from tools.decide import windows
from tools.engine.capabilities import thaw
from tools.engine.capabilities.image_tone import Tone
from tools.engine.errors import EngineError

RATE, MOST = 2.0, 90              # Pictures looked at: per second, and in all.
WIDTH = 270
SQUARES = (16, 9)                 # Lines and columns where the light is measured.
ROWS = 24                         # The silhouette is kept as one span for each horizontal band.
MIDDLE, LIGHTS = 0.36, 0.82       # Levels aimed at. Measured on the reference clips: middle 0.05 to 0.30, lights 0.45 to 0.90.
DARKEST = 0.22                    # Seen on a white wall: at 0.35 it turns grey and the blacks close.


def complete(montage):
    """Fill what an author left to Shorty: the people of the windows, the tone, and the places that captions avoid."""
    montage = windows.complete(montage)
    tones = [item for item in montage.nodes if item.type == "image.tone" and (item.darken is None or item.lights is None)]
    key = _framing(montage)
    captions = [item for item in montage.nodes if item.type == "captions.animated" and not _known(item, montage, key)]
    if not tones and not captions:
        return montage
    pictures, step = _pictures(montage)
    if not len(pictures):
        raise EngineError("ffmpeg_failed", "No picture could be read in this passage")
    changes = {}
    if tones:
        darken, lights = tone(pictures)
        for item in tones:
            changes[id(item)] = replace(item, darken=darken if item.darken is None else item.darken,
                                        lights=lights if item.lights is None else item.lights)
    if captions:
        seen = tuple((round(montage.start + index * step, 3), *found, brightness(picture), edges(picture))
                     for index, (found, picture) in enumerate(zip(people(pictures), pictures)))
        for item in captions:
            changes[id(item)] = replace(item, subject=seen, framed=key)
    return replace(montage, nodes=tuple(changes.get(id(item), item) for item in montage.nodes))


def _framing(montage):
    """Changes as soon as the framing does."""
    frames = [thaw(item) for item in montage.nodes if item.type.startswith("frame.")]
    return hashlib.sha256(json.dumps([montage.passage and montage.passage[0] or montage.start, frames], sort_keys=True,
                                     default=str).encode()).hexdigest()[:16]


def _known(item, montage, key):
    if item.framed != key or not item.subject:
        return False
    times = [seen[0] for seen in item.subject]
    step = max(1 / RATE, (times[-1] - times[0]) / max(1, len(times) - 1)) + 0.1
    return times[0] <= montage.start + step and times[-1] >= montage.end - step


def _pictures(montage):
    """Small pictures of the clip, framed and coloured, without anything over them. Return them with the seconds between two."""
    from tools.ffmpeg import get_ffmpeg_exe

    kept = [item for item in montage.nodes if item.type.startswith(("frame.", "image."))
            and not (item.type == "image.tone" and (item.darken is None or item.lights is None))]
    layout = next((item.layout for item in montage.nodes if item.type == "captions.animated"), "full")
    width, height = canvas(layout)
    height, rate = round(WIDTH * height / width / 2) * 2, min(RATE, MOST / montage.duration)
    with tempfile.TemporaryDirectory() as folder:
        ready, _ = prepare(replace(montage, nodes=tuple(kept), captions=None), Path(folder), "look")
        graph = ready.graph()
        # The first picture of each step, and not the one in the middle.
        text = f"{graph.picture_text};{graph.video}fps={rate:.4f}:round=up,scale={WIDTH}:{height}:flags=area,format=rgb24[look]"
        done = subprocess.run(
            [get_ffmpeg_exe(), "-v", "error", "-nostdin", "-ss", f"{montage.start:.3f}", "-t", f"{montage.duration:.3f}", *graph.inputs,
             "-filter_complex_threads", "2", "-filter_complex", text, "-map", "[look]", "-f", "rawvideo", "-"],
            capture_output=True, timeout=300)
    if done.returncode:
        raise EngineError("ffmpeg_failed", f"The framed picture cannot be read: {done.stderr.decode(errors='replace')[-400:]}")
    return np.frombuffer(done.stdout, np.uint8).reshape(-1, height, WIDTH, 3), 1 / rate


def tone(pictures):
    """How much to darken, and where to bring white, for these pictures. A dark picture is left alone."""
    light = pictures[..., 0] * 0.2126 + pictures[..., 1] * 0.7152 + pictures[..., 2] * 0.0722
    light = light[light > 6] / 255  # Without the black around a window.
    if not light.size:
        return 0.0, 1.0
    middle, high = (float(np.percentile(light, part)) for part in (50, 95))
    lights = 1.0 if high <= LIGHTS else max(0.6, (1 + LIGHTS ** -4 - high ** -4) ** -0.25)  # Brings « high » to LIGHTS.
    softened = Tone.at(middle, 0, lights)
    darken = 0.0 if softened <= MIDDLE else min(DARKEST, math.log(MIDDLE) / math.log(softened) - 1)
    return round(darken, 3), round(lights, 3)


def people(pictures):
    """For each picture: the box around the faces, or nothing, then the span of the person in each band. In parts of the picture."""
    from tools import clip_fx
    from tools.reframer import _get_yunet_detector

    height, width = pictures.shape[1:3]
    models = Path(__file__).resolve().parents[2] / "models"
    faces = _get_yunet_detector(str(models / "face_detection_yunet_2023mar.onnx"), width, height)
    try:
        session = clip_fx.segmenter()
    except FileNotFoundError:
        session = None
    for picture in pictures:
        found = faces.detect(picture[..., ::-1].copy())[1]
        boxes = [(float(face[0]), float(face[1]), float(face[0] + face[2]), float(face[1] + face[3]))
                 for face in (found if found is not None else ()) if face[14] > 0.6]
        face = tuple(round(max(0.0, min(1.0, pick(box[side] for box in boxes) / (width, height)[side % 2])), 3)
                     for side, pick in enumerate((min, min, max, max))) if boxes else ()
        yield face, _spans(clip_fx.portrait_alpha(picture, *session) > 0.5) if session else ()


def brightness(picture):
    """How light each part of the picture is: one digit for each square, 0 is black and 9 is white, line after line."""
    light = (picture @ np.array([0.2126, 0.7152, 0.0722])) / 25.6
    return tuple("".join(str(int(part.mean())) for part in np.array_split(row, SQUARES[1], axis=1)) for row in np.array_split(light, SQUARES[0]))


def edges(picture):
    """Top and bottom of the picture between two black bars, from 0 to 1."""
    lit = np.flatnonzero(picture.max(axis=(1, 2)) > 24)
    return (round(float(lit[0]) / len(picture), 3), round(float(lit[-1] + 1) / len(picture), 3)) if len(lit) else (0.0, 1.0)


def _spans(shape):
    spans = []
    for band in np.array_split(shape, ROWS):
        columns = np.flatnonzero(band.mean(0) > 0.3)
        spans.append((round(float(columns[0]) / shape.shape[1], 3), round(float(columns[-1] + 1) / shape.shape[1], 3))
                     if len(columns) > 3 else ())
    return tuple(spans)
