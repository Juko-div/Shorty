"""Small readings of a source or a picture that several parts of Shorty share."""
import re
import subprocess
import threading
from pathlib import Path

import numpy as np

from tools.ffmpeg import SOURCE_AUDIO_FILTER, get_ffmpeg_exe

FACES = Path(__file__).resolve().parents[1] / "models" / "face_detection_yunet_2023mar.onnx"
HEARD = 16000                       # Sound samples per second.
CHANGED, SHORTEST = 0.20, 0.4       # Part of the picture that changes at a cut, seconds between two cuts.
_kept = threading.local()


def face_detector(width, height, sure=0.6):
    """The detector of faces for pictures of this size. Kept for each thread, because it is not shared safely."""
    import cv2

    detectors = _kept.__dict__.setdefault("detectors", {})
    if sure not in detectors:
        detectors[sure] = cv2.FaceDetectorYN.create(str(FACES), "", (width, height), sure, 0.3)
    detectors[sure].setInputSize((width, height))
    return detectors[sure]


def sound(path, start, duration):
    """Voice of a passage between -1 and 1, at HEARD samples per second. None when nothing can be read."""
    done = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-nostdin", "-ss", f"{max(0.0, start):.3f}", "-t", f"{max(0.1, duration):.3f}",
                           "-i", str(path), "-vn", "-af", SOURCE_AUDIO_FILTER, "-f", "s16le", "-ar", str(HEARD), "-ac", "1", "-"], capture_output=True)
    if done.returncode or len(done.stdout) < 320:
        return None
    return np.frombuffer(done.stdout, np.int16).astype(np.float32) / 32768.0


def camera_cuts(path, start, end):
    """When the camera changes, in seconds from `start`."""
    duration = max(0.5, end - start)
    done = subprocess.run([get_ffmpeg_exe(), "-hide_banner", "-nostats", "-nostdin", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(path),
                           "-filter_complex", f"select='gt(scene,{CHANGED})',metadata=print", "-f", "null", "-"], capture_output=True)
    cuts = [0.0]
    for time in map(float, re.findall(rb"pts_time:([0-9.]+)", done.stderr)):
        if time - cuts[-1] >= SHORTEST and duration - time >= 0.3:
            cuts.append(round(time, 3))
    return cuts[1:]
