"""Keep out of the clip the captions that the source already shows, when the frame would cut them."""
import subprocess
from dataclasses import replace

import numpy as np

from tools.engine.capabilities import freeze, thaw
from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata

MARGIN, CLOSEST = 0.012, 1.45   # Height left above the text, largest zoom accepted: past it, the text of the source stays.


def _top(source, moment, size):
    """Height where the text starts in a picture, from 0 to 1. None without text."""
    from tools.subtitles_detector import characters

    width, height = size
    done = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-nostdin", "-ss", f"{moment:.3f}", "-i", str(source), "-frames:v", "1",
                           "-pix_fmt", "bgr24", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
    if len(done.stdout) != width * height * 3:
        return None
    found = characters(np.frombuffer(done.stdout, np.uint8).reshape(height, width, 3))
    return min(top for _, top, _, _ in found) / height if found else None


def keep_out(frame, source, start, spans):
    """Close the shots in, above the text of the source. Return the framing and the spans where that text still shows.

    A whole shot changes, so that nothing jumps when the text comes. The source must be wide: a tall one is shown whole.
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
        for shot in inside:
            if shot.get("zoom", 1) < zoom:
                shot.update(zoom=round(zoom, 3), y=round(0.5 / zoom, 4))
    return replace(frame, shots=freeze(shots)), tuple(left)
