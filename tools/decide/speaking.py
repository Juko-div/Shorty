"""Who speaks: a model listens to the voice and looks at each face. LR-ASD, https://github.com/Junhua-Liao/LR-ASD, MIT license.

Everything here follows how its authors prepare faces and sound. The scores are theirs: above 1 somebody clearly speaks.
"""
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from tools.reading import HEARD, sound

MODEL = Path(__file__).resolve().parents[2] / "models" / "speaking_lr_asd.onnx"
RATE, SIDE = 25, 112                 # Faces per second, size of a face in pixels.
PARTS = (3,)                         # Seconds listened to at once. (2, 4) takes twice the time and frames the same way.
SURE = 1.0                           # Score from which somebody speaks.


def crop(grey, x, y, size):
    """The face as the model wants it. `size` is half of its largest side."""
    half = 0.7 * size
    matrix = np.float32([[2 * half / SIDE, 0, x - half], [0, 2 * half / SIDE, y + 0.4 * size - half]])
    return cv2.warpAffine(grey, matrix, (SIDE, SIDE), flags=cv2.INTER_LINEAR | cv2.WARP_INVERSE_MAP, borderValue=110)


def scores(voice, faces, first):
    """How much a face speaks at each of its pictures. `first` is the number of its first picture, at 25 per second."""
    step = HEARD // RATE
    heard = features(voice[first * step:(first + len(faces)) * step])
    length = min(len(heard) // 4, len(faces))
    if length < 3:
        return np.zeros(length)
    faces, found = np.asarray(faces[:length], np.float32), np.zeros((len(PARTS), length))
    for row, seconds in zip(found, PARTS):
        for start in range(0, length, seconds * RATE):
            seen = faces[start:start + seconds * RATE]
            if len(seen) < 3:
                row[start:] = row[start - 1]
                continue
            row[start:start + len(seen)] = _model().run(None, {
                "sound": heard[None, 4 * start:4 * (start + len(seen))], "faces": seen[None]})[0]
    return found.mean(0)


@lru_cache(1)
def _model():
    import onnxruntime

    options = onnxruntime.SessionOptions()
    options.intra_op_num_threads = 3
    return onnxruntime.InferenceSession(str(MODEL), options, providers=["CPUExecutionProvider"])


@lru_cache(1)
def _filters(count=26, size=512):
    """Triangles that share the frequencies like an ear."""
    mel = np.linspace(0, 2595 * np.log10(1 + HEARD / 2 / 700), count + 2)
    edges = np.floor((size + 1) * 700 * (10 ** (mel / 2595) - 1) / HEARD)
    bins = np.arange(size // 2 + 1)
    filters = np.zeros((count, size // 2 + 1))
    for row, left, middle, right in zip(filters, edges, edges[1:], edges[2:]):
        rising, falling = (bins >= left) & (bins < middle), (bins >= middle) & (bins < right)
        row[rising] = (bins[rising] - left) / (middle - left)
        row[falling] = (right - bins[falling]) / (right - middle)
    return filters


def features(voice):
    """Thirteen numbers for each hundredth of a second (MFCC). `voice` goes from -32768 to 32767."""
    voice = np.asarray(voice, np.float64)
    if len(voice) < 400:
        return np.zeros((0, 13), np.float32)
    voice = np.append(voice[0], voice[1:] - 0.97 * voice[:-1])
    count = 1 + int(np.ceil((len(voice) - 400) / 160))
    voice = np.pad(voice, (0, (count - 1) * 160 + 400 - len(voice)))
    parts = np.lib.stride_tricks.sliding_window_view(voice, 400)[::160]
    power = np.abs(np.fft.rfft(parts, 512)) ** 2 / 512
    tiny = np.finfo(float).eps
    energy, bands = power.sum(1), power @ _filters().T
    waves = np.cos(np.pi / 26 * np.outer(np.arange(26) + 0.5, np.arange(13))) * np.sqrt(2 / 26)
    waves[:, 0] /= np.sqrt(2)
    found = np.log(np.where(bands == 0, tiny, bands)) @ waves
    found *= 1 + 11 * np.sin(np.pi * np.arange(13) / 22)
    found[:, 0] = np.log(np.where(energy == 0, tiny, energy))
    return found.astype(np.float32)


class Listener:
    """Follows the large faces while a passage is read, then says who speaks. Pictures are given one by one, small."""
    LARGE, MOST, TOGETHER = 0.06, 6, 12   # Height of a face in the picture, faces followed at once, pictures seen with somebody else.
    CUT = 22                              # Mean change of the picture from which the camera is another one.

    def __init__(self, fps):
        self.fps, self.open, self.done, self.waiting, self.tick = fps, [], [], [], 0

    def see(self, number, picture, change):
        """Keep the picture if the model needs it. Rates other than 25 give a picture twice, or leave some out."""
        if change > self.CUT:
            self._close()
        grey = None
        while round(self.tick * self.fps / RATE) <= number:
            grey = cv2.cvtColor(picture, cv2.COLOR_BGR2GRAY) if grey is None else grey
            self.waiting.append((self.tick, number, grey))
            self.tick += 1

    def look(self, number, tall, faces):
        """`faces` found in this picture, as (centre x, centre y, largest side / 2). The place in the list names the face."""
        large = sorted((index for index, face in enumerate(faces) if 2 * face[2] > self.LARGE * tall), key=lambda index: -faces[index][2])
        large, opened = large[:self.MOST], []
        places = [np.array(faces[index], float) for index in large]
        # The closest pairs first, so that two people side by side never exchange their voices.
        pairs = sorted((np.hypot(*(track["face"] - face)[:2]) / face[2], which, rank)
                       for rank, face in enumerate(places) for which, track in enumerate(self.open)
                       if 0.6 < face[2] / track["face"][2] < 1.7)
        known, taken = {}, set()
        for distance, which, rank in pairs:
            if distance < 1.3 and which not in taken and rank not in known:
                known[rank] = self.open[which]
                taken.add(which)
        for rank, (index, face) in enumerate(zip(large, places)):
            near = known.get(rank) or {"face": face, "number": number, "first": None, "crops": [], "looks": {}, "views": []}
            for tick, seen, grey in self.waiting:
                if near["number"] < seen <= number or seen == number and not near["crops"]:
                    part = (seen - near["number"]) / max(1, number - near["number"])
                    near["first"] = tick if near["first"] is None else near["first"]
                    near["crops"].append(crop(grey, *(near["face"] + part * (face - near["face"]))))
            near.update(face=face, number=number)
            near["looks"][number] = index
            opened.append(near)
        self.done += [track for which, track in enumerate(self.open) if which not in taken]
        self.open, self.waiting = opened, []

    def views(self, number, every):
        """Followed faces that were not looked at closely for a while: (place in the list of faces, where to keep the view)."""
        for track in self.open:
            if track["number"] == number and number >= track.get("viewed", -every) + every:
                track["viewed"] = number
                yield track["looks"][number], track["views"]

    def _close(self):
        self.done += self.open
        self.open, self.waiting = [], []

    def speaking(self, source, start, duration):
        """Score of each face that was followed next to another one: {(picture, place in its list): score}."""
        self._close()
        tracks = [track for track in self.done if len(track["crops"]) >= self.TOGETHER]
        tracks = [track for track in tracks if any(
            min(track["first"] + len(track["crops"]), other["first"] + len(other["crops"])) - max(track["first"], other["first"]) >= self.TOGETHER
            for other in tracks if other is not track)]
        if not tracks:
            return {}
        if not MODEL.is_file():
            print(f"[Shorty] Modèle absent, impossible de savoir qui parle : {MODEL}", flush=True)
            return {}
        heard = sound(source, start, duration)
        if heard is None or not np.any(heard):
            return {}
        found = {}
        for track in tracks:
            line = scores(heard * 32768, track["crops"], track["first"])
            for number, index in track["looks"].items():
                middle = min(max(0, round(number * RATE / self.fps) - track["first"]), len(line) - 1) if len(line) else 0
                found[number, index] = float(line[max(0, middle - 12):middle + 13].mean()) if len(line) else 0.0
        return found
