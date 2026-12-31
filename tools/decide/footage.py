"""What a passage of the source shows, read once: its changes of camera, and the people in it."""
import subprocess
from collections import deque
from pathlib import Path
from typing import NamedTuple

import cv2
import numpy as np

from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata

WIDTH = 960              # Pictures are read at this width.
LOOKS = 4                # Pictures where faces are searched, per second.
SURE = 0.55              # Score from which a face is kept.
CUT = 13                 # Mean difference between two pictures, out of 255, that can be a change of camera.
MOVING = 7               # The same difference when the camera sweeps.
MODEL = Path(__file__).resolve().parents[2] / "models" / "face_detection_yunet_2023mar.onnx"


class Face(NamedTuple):
    """In pixels of the source. `x` and `y` are its centre."""
    x: float
    y: float
    width: float
    height: float
    eyes: float   # Distance between the eyes, in widths of the face. Small when the head is turned.
    edge: float   # Distance to the nearest side of the picture, in widths of the face.
    lips: float = 0.0  # How much the mouth moves, from 0 to 1, among those seen at the same time.


class Person(NamedTuple):
    """One face followed during a shot. Its numbers are the middle ones of its pictures."""
    face: Face
    seen: tuple   # (picture, face)

    @property
    def cut(self):
        """Partly outside the picture."""
        return self.face.edge < 0.3

    def turned_from(self, others, size):
        """Shows the back or the side of the head while somebody else faces the camera."""
        return any(self.face.eyes < 0.27 and other.face.eyes - self.face.eyes > 0.12 and not other.cut
                   and other.face.height >= size * self.face.height and abs(other.face.x - self.face.x) > self.face.height
                   for other in others)


class Footage:
    """Times are picture numbers from the start of the passage."""

    def __init__(self, width, height, fps, changes, faces, divided):
        self.width, self.height, self.fps = width, height, fps
        self.changes, self.faces, self.divided = changes, faces, divided
        self.count = len(changes)

    @classmethod
    def read(cls, source, start, end):
        meta = get_video_metadata(source)
        width, height, fps = meta["width"], meta["height"], float(meta.get("fps") or 30)
        tall, scale = round(WIDTH * height / width / 2) * 2, width / WIDTH
        detector = cv2.FaceDetectorYN.create(str(MODEL), "", (WIDTH, tall), SURE)
        changes, faces, divided, before, step = [], {}, {}, None, max(1, round(fps / LOOKS))
        recent = deque(maxlen=max(2, round(fps / 12)))  # What the mouths are compared with, about 80 ms before.
        for number, picture in enumerate(_pictures(source, start, end - start, fps, tall)):
            small = cv2.resize(picture, (96, max(2, round(96 * tall / WIDTH))), interpolation=cv2.INTER_AREA).astype(np.float32)
            changes.append(0.0 if before is None else float(np.abs(small - before).mean()))
            before = small
            if number % step == 0 or changes[-1] > CUT:
                found = detector.detect(picture)[1]
                rows = [row for row in (() if found is None else found.tolist())
                        if row[0] > -4 and row[0] + row[2] < WIDTH + 4 and row[3] > 14]
                still = not recent or changes[-1] > CUT
                faces[number] = [_face(row, scale)._replace(lips=0.0 if still else _lips(recent[0], picture, row)) for row in rows]
                divided[number] = _divided(picture)
            recent.append(picture)
        if not changes:
            raise RuntimeError(f"Aucune image lisible entre {start:.2f} et {end:.2f} s : {source}")
        return cls(width, height, fps, changes, _speaking(faces, fps, width), divided)

    def looked(self, first, last):
        """Pictures of a shot where faces were searched."""
        return [number for number in self.faces if first <= number < last]

    def shots(self):
        """First and last pictures of each camera shot. A fast move is one change, at its end."""
        found = [0]
        for number, change in enumerate(self.changes):
            if change > CUT and number - found[-1] > 4:
                found.append(number)
        limits = [0]
        for index, number in enumerate(found[1:], 1):
            following = found[index + 1] if index + 1 < len(found) else None
            if self._sudden(number) or following is None or following - number > self.fps * 0.7 or self._sudden(following):
                limits.append(number)
        limits.append(self.count)
        return list(zip(limits, limits[1:]))

    def _sudden(self, number):
        around = self.changes[max(0, number - 4):number] + self.changes[number + 1:number + 5]
        return bool(around) and self.changes[number] > 2.5 * float(np.median(around))

    def sweeps(self, first, last):
        """Whether the camera moves during a good part of the shot."""
        moving = np.array(self.changes[first + 1:last]) > MOVING
        return bool(len(moving)) and float(moving.mean()) > 0.25

    def shows_two_pictures(self, first, last):
        looked = self.looked(first, last)
        return bool(looked) and float(np.mean([self.divided[number] for number in looked])) > 0.5

    def people(self, first, last, left=0.0, right=None):
        """People of a shot between two columns, the largest first. A face seen too briefly is left out."""
        right, looked, tracks = self.width if right is None else right, self.looked(first, last), []
        for number in looked:
            for face in self.faces[number]:
                if not left <= face.x < right:
                    continue
                near = min(tracks, key=lambda track: abs(track[-1][1].x - face.x), default=None)
                if near and abs(near[-1][1].x - face.x) < self.width * 0.07 and near[-1][0] != number:
                    near.append((number, face))
                else:
                    tracks.append([(number, face)])
        lasting = [track for track in tracks if len(track) >= max(1, 0.35 * len(looked))]
        return sorted((person(track) for track in lasting), key=lambda found: -found.face.height)


def person(track):
    return Person(Face(*(float(value) for value in np.median([face for _, face in track], axis=0))), tuple(track))


def _face(row, scale):
    x, y, width, height = row[:4]
    return Face((x + width / 2) * scale, (y + height / 2) * scale, width * scale, height * scale,
                abs(row[6] - row[4]) / width, min(x, WIDTH - x - width) / width)


def _lips(before, after, row):
    """Move of the mouth, less the one of the eyes, which follows the whole head."""
    height = row[3]

    def moved(x, y):
        half, tall = max(4, int(row[2] * 0.26)), max(3, int(height * 0.13))
        left, top = max(0, int(x) - half), max(0, int(y) - tall)
        one, two = (cv2.cvtColor(picture[top:top + 2 * tall, left:left + 2 * half], cv2.COLOR_BGR2GRAY).astype(np.float32)
                    for picture in (before, after))
        return float(np.abs(one - two).mean()) / (float(two.std()) + 8)

    return max(0.0, moved((row[10] + row[12]) / 2, (row[11] + row[13]) / 2) - moved((row[4] + row[6]) / 2, (row[5] + row[7]) / 2))


def _speaking(faces, fps, width, around=1.25, silent=0.04, plain=0.12):
    """Give each face its share of the moves of the mouths seen around the same moment."""
    result = {}
    for number, seen in faces.items():
        near = [other for other in faces if abs(other - number) <= around * fps]
        means = []
        for face in seen:
            moves = [min(row, key=lambda one: abs(one.x - face.x)) for row in (faces[other] for other in near) if row]
            means.append(float(np.mean([one.lips for one in moves if abs(one.x - face.x) < width * 0.07] or [0.0])))
        most = max([*means, plain])
        result[number] = [face._replace(lips=max(0.0, mean - silent) / (most - silent)) for face, mean in zip(seen, means)]
    return result


def _divided(picture):
    """Whether a straight line in the middle parts two pictures side by side."""
    grey = cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY).astype(np.int16)
    return bool((np.abs(np.diff(grey, axis=1)) > 40)[:, 440:520].mean(0).max() > 0.9)


def _pictures(source, start, duration, fps, tall):
    """Every picture of the passage, small. Two threads: another clip can be rendering."""
    command = [get_ffmpeg_exe(), "-v", "error", "-nostdin", "-threads", "2", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(source),
               "-an", "-vf", f"fps={fps:.6f},scale={WIDTH}:{tall}:flags=bilinear,setsar=1", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    size = WIDTH * tall * 3
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=size)
    try:
        while len(data := process.stdout.read(size)) == size:
            yield np.frombuffer(data, np.uint8).reshape(tall, WIDTH, 3)
    finally:
        process.kill()
        process.stdout.close()
        process.wait()
