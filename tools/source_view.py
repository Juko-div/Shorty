"""Show the source with what the clip takes in it, beside the picture of the clip. An author reads there where to move the frame."""
import subprocess

import cv2
import numpy as np

from tools.decide.footage import MODEL, SURE, WIDTH
from tools.engine.regions import shown
from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata

FRAME, FACE, MARK = (0, 190, 255), (90, 230, 90), (255, 255, 255)


def draw(montage, pictures, moments):
    """One picture for each moment, in place of those of the clip. Marks go from 0 to 1, like x and y of a « reframe »."""
    size = get_video_metadata(montage.source)
    frame = montage.placed().nodes[0]
    for path, time in zip(pictures, moments):
        source = _picture(montage.source, montage.start + time, size)
        clip = cv2.imdecode(np.fromfile(path, np.uint8), cv2.IMREAD_COLOR)
        view = _marked(source, shown(frame, time), size)
        clip = cv2.resize(clip, (round(clip.shape[1] * view.shape[0] / clip.shape[0]), view.shape[0]), interpolation=cv2.INTER_AREA)
        cv2.imencode(".jpg", np.hstack([view, clip]), [cv2.IMWRITE_JPEG_QUALITY, 88])[1].tofile(path)
    return pictures


def _picture(source, time, size):
    tall = round(WIDTH * size["height"] / size["width"] / 2) * 2
    last = max(0.0, size["duration"] - 0.1)
    done = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-nostdin", "-ss", f"{min(time, last):.3f}", "-i", str(source), "-frames:v", "1",
                           "-vf", f"scale={WIDTH}:{tall}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"], capture_output=True, timeout=60)
    if len(done.stdout) != WIDTH * tall * 3:
        raise RuntimeError(f"Image illisible à {time:.2f} s : {source}")
    return np.frombuffer(done.stdout, np.uint8).reshape(tall, WIDTH, 3)


def _marked(picture, parts, size):
    tall, scale = picture.shape[0], WIDTH / size["width"]
    grey = cv2.cvtColor(cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY), cv2.COLOR_GRAY2BGR)
    view = picture.copy() if parts is None else cv2.addWeighted(grey, 0.45, grey, 0, 25)
    boxes = [tuple(round(value * scale) for value in (x, y, x + width, y + (size["height"] if height is None else height)))
             for x, y, width, height in parts or ()]
    for left, top, right, bottom in boxes:
        view[top:bottom, left:right] = picture[top:bottom, left:right]
    for left, top, right, bottom in boxes:
        cv2.rectangle(view, (left + 1, top + 1), (right - 2, bottom - 2), FRAME, 3)
    found = cv2.FaceDetectorYN.create(str(MODEL), "", (WIDTH, tall), SURE).detect(picture)[1]
    for x, y, width, height in (row[:4] for row in ([] if found is None else found.tolist())):
        cv2.rectangle(view, (int(x), int(y)), (int(x + width), int(y + height)), FACE, 1)
        _write(view, f"x {(x + width / 2) / WIDTH:.2f}", (int(x), max(34, int(y) - 6)), FACE)
    for step in range(1, 10):
        across, down = WIDTH * step // 10, tall * step // 10
        cv2.line(view, (across, 0), (across, 9), MARK, 2)
        cv2.line(view, (0, down), (9, down), MARK, 2)
        _write(view, f".{step}", (across + 4, 16), MARK)
        if step % 2 == 0:
            _write(view, f".{step}", (12, down + 5), MARK)
    return view


def _write(view, text, place, colour):
    cv2.putText(view, text, place, cv2.FONT_HERSHEY_SIMPLEX, 0.5, (0, 0, 0), 4)
    cv2.putText(view, text, place, cv2.FONT_HERSHEY_SIMPLEX, 0.5, colour, 1, cv2.LINE_AA)
