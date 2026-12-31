"""What a passage of the source shows, read once: its changes of camera, and the people in it."""
import subprocess
from typing import NamedTuple

import cv2
import numpy as np

from tools.decide.people import signature
from tools.decide.speaking import Listener
from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata
from tools.reading import face_detector

WIDTH = 960              # Pictures are read at this width.
LOOKS = 4                # Pictures where faces are searched, per second.
SURE = 0.55              # Score from which a face is kept.
CUT = 13                 # Mean difference between two pictures, out of 255, that can be a change of camera.


class Face(NamedTuple):
    """In pixels of the source. `x` and `y` are its centre."""
    x: float
    y: float
    width: float
    height: float
    eyes: float   # Distance between the eyes, in widths of the face. Small when the head is turned.
    edge: float   # Distance to the nearest side of the picture, in widths of the face.
    first: float = 0.0  # 1 when the author wants to show them first, 0.5 when nobody can tell who it is, see « people ».
    voice: float = 0.0  # Whether they speak: above 1 for sure, see « speaking ». 0 when nobody else is there.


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
    def read(cls, source, start, end, gallery=None):
        meta = get_video_metadata(source)
        width, height, fps = meta["width"], meta["height"], float(meta.get("fps") or 30)
        tall, scale = round(WIDTH * height / width / 2) * 2, width / WIDTH
        detector = face_detector(WIDTH, tall, SURE)
        changes, faces, divided, before, step = [], {}, {}, None, max(1, round(fps / LOOKS))
        listener = Listener(fps)
        for number, picture in enumerate(_pictures(source, start, end - start, fps, tall)):
            small = cv2.resize(picture, (96, max(2, round(96 * tall / WIDTH))), interpolation=cv2.INTER_AREA).astype(np.float32)
            changes.append(0.0 if before is None else float(np.abs(small - before).mean()))
            before = small
            listener.see(number, picture, changes[-1])
            if number % step == 0 or changes[-1] > CUT:
                found = detector.detect(picture)[1]
                rows = [row for row in (() if found is None else found.tolist())
                        if row[0] > -4 and row[0] + row[2] < WIDTH + 4 and row[3] > 14]
                faces[number] = [_face(row, scale) for row in rows]
                listener.look(number, tall, [(row[0] + row[2] / 2, row[1] + row[3] / 2, max(row[2:4]) / 2) for row in rows])
                if gallery:
                    for index, views in listener.views(number, round(fps / 2)):
                        views.append(signature(picture, rows[index])[0])
                divided[number] = _divided(picture)
        if not changes:
            raise RuntimeError(f"Aucune image lisible entre {start:.2f} et {end:.2f} s : {source}")
        for (number, index), voice in listener.speaking(source, start, end - start).items():
            faces[number][index] = faces[number][index]._replace(voice=voice)
        for track in listener.done if gallery else ():
            rank = gallery.rank(track["views"])
            for number, index in track["looks"].items():
                faces[number][index] = faces[number][index]._replace(first=rank)
        return cls(width, height, fps, changes, faces, divided)

    def looked(self, first, last):
        """Pictures of a shot where faces were searched."""
        return [number for number in self.faces if first <= number < last]

    def shots(self):
        """First and last pictures of each camera shot. A fast move is one change, at its end. A clip can start just before a cut."""
        found = [0]
        for number, change in enumerate(self.changes):
            if change > CUT and (number - found[-1] > 4 or 0 < number <= 4 and self._sudden(number)):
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


def _divided(picture):
    """Whether a straight line in the middle parts two pictures side by side."""
    grey = cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY).astype(np.int16)
    return bool((np.abs(np.diff(grey, axis=1)) > 40)[:, 440:520].mean(0).max() > 0.9)


def _pictures(source, start, duration, fps, tall):
    """Every picture of the passage, small. The clock starts at the first one, as in the clip: see `source` in engine/graph.py.

    Two threads: another clip can be rendering.
    """
    command = [get_ffmpeg_exe(), "-v", "error", "-nostdin", "-threads", "2", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", str(source),
               "-an", "-vf", f"setpts=PTS-STARTPTS,fps={fps:.6f},scale={WIDTH}:{tall}:flags=bilinear,setsar=1", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"]
    size = WIDTH * tall * 3
    process = subprocess.Popen(command, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=size)
    try:
        while len(data := process.stdout.read(size)) == size:
            yield np.frombuffer(data, np.uint8).reshape(tall, WIDTH, 3)
    finally:
        process.kill()
        process.stdout.close()
        process.wait()
