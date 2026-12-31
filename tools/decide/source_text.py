"""Keep out of the clip the captions that the source already shows, when the frame would cut them."""
import subprocess
from dataclasses import replace

import numpy as np

from tools.engine.capabilities import freeze, thaw
from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata
from tools.reading import face_detector

MARGIN, CLOSEST = 0.012, 1.45   # Height left above the text, largest zoom accepted: past it, the text of the source stays.


def _picture(source, moment, size):
    width, height = size
    done = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-nostdin", "-ss", f"{moment:.3f}", "-i", str(source), "-frames:v", "1",
                           "-pix_fmt", "bgr24", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
    if len(done.stdout) != width * height * 3:
        return None
    return np.frombuffer(done.stdout, np.uint8).reshape(height, width, 3)


def _top(source, moment, size):
    """Height where the text starts in a picture, from 0 to 1. None without text."""
    from tools.subtitles_detector import characters

    picture = _picture(source, moment, size)
    found = () if picture is None else characters(picture)
    return min(top for _, top, _, _ in found) / size[1] if found else None


def _subject(picture, area):
    """The largest face whose middle is in an area of the picture: left, top, right, bottom. None without one."""
    import cv2

    height, width = picture.shape[:2]
    scale = min(1, 960 / width)
    small = cv2.resize(picture, (round(width * scale), round(height * scale)), interpolation=cv2.INTER_AREA)
    rows = face_detector(small.shape[1], small.shape[0]).detect(small)[1]
    left, _, wide, _ = area
    found = [row[:4] / scale for row in (() if rows is None else rows) if left <= (row[0] + row[2] / 2) / scale <= left + wide]
    if not found:
        return None
    x, y, wide, high = max(found, key=lambda face: face[3])
    return x, y, x + wide, y + high


def _closer(frame, shot, zoom, source, start, size):
    """The shot closed in, moved if needed so that the face stays whole. None when it cannot."""
    closed, (width, height) = {**shot, "zoom": round(zoom, 3), "y": round(0.5 / zoom, 4)}, size
    low, high = 0.0, float(width)  # Where the middle of the frame can stand.
    for part in (0.15, 0.5, 0.85):
        time = shot["start"] + (shot["end"] - shot["start"]) * part
        picture = _picture(source, start + time, size)
        face = None if picture is None else _subject(picture, frame.shown(shot, time)[0])
        if face is None:
            continue
        left, top, wide, tall = frame.shown(closed, time)[0]
        beside = 0.05 * (face[2] - face[0])
        if face[3] > top + tall:
            return None
        if shot.get("track"):
            if face[0] - beside < left or face[2] + beside > left + wide:
                return None
        else:
            low, high = max(low, face[2] + beside - wide / 2), min(high, face[0] - beside + wide / 2)
    if low > high:
        return None
    if not shot.get("track"):
        closed["x"] = round(min(max(shot["x"], low / width), high / width), 5)
    return closed


def keep_out(frame, source, start, spans):
    """Close the shots in, above the text of the source. Return the framing and the spans where that text still shows.

    A whole shot changes, so that nothing jumps when the text comes. When a face would be cut, the text stays. The source must be wide: a tall one is shown whole.
    """
    if not spans or frame.type != "frame.shots":
        return frame, spans
    meta = get_video_metadata(source)
    shots, left = thaw(frame.shots), []
    for begin, end in spans:
        inside = [shot for shot in shots if shot["start"] < end - 0.05 and shot["end"] > begin + 0.05]
        tops = [_top(source, start + begin + (end - begin) * part, (meta["width"], meta["height"])) for part in (0.3, 0.5, 0.7)]
        top = min((value for value in tops if value is not None), default=None)
        zoom = 1 / (top - MARGIN) if top and top > MARGIN else CLOSEST + 1
        if not inside or zoom > CLOSEST or any(shot["frame"] != "focus" for shot in inside):
            left.append((begin, end))
            continue
        closed = [_closer(frame, shot, zoom, source, start, (meta["width"], meta["height"])) if shot.get("zoom", 1) < zoom else shot for shot in inside]
        if None in closed:
            left.append((begin, end))
            continue
        for shot, closer in zip(inside, closed):
            shot.update(closer)
    return replace(frame, shots=freeze(shots)), tuple(left)
