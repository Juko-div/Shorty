"""Who is who in a source. Optional: it only runs when somebody must be shown first.

The source is read once, its faces are put together by person, and the author says who comes first. What was decided is kept
for this source: every command that frames it follows.
"""
import hashlib
import json
import subprocess
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np

from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata
from tools.reading import face_detector

ROOT = Path(__file__).resolve().parents[2]
MODEL, KEPT = ROOT / "models" / "face_recognition_sface_2021dec.onnx", ROOT / "campaigns" / ".people"
WIDTH, TALLEST, SURE = 1280, 0.08, 0.7     # Pictures read to look for people, smallest face, score from which it is kept.
ENOUGH = 400                               # Pictures that show everybody. A short source is read more closely to get them.
ALIKE, SEEN, MOST = 0.42, 4, 5000          # Mean likeness inside one person, fewest views, most faces compared.
KNOWN, APART = 0.45, 0.05                  # Likeness from which somebody is recognised, and lead over anybody else.
DOUBT = 0.5                                # Rank of a face that nobody can name.
CLEAR = 0.02                               # Part of the views from which a group without a name is surely one person.
ACROSS, SHOWN = 9, 24                      # Views of each person and people on the board.


@lru_cache(1)
def _model():
    if not MODEL.is_file():
        raise FileNotFoundError(f"Modèle absent, impossible de reconnaître les visages : {MODEL}. Voir « Personnes à montrer d'abord » dans le RUNBOOK.")
    return cv2.FaceRecognizerSF.create(str(MODEL), "")


def signature(picture, row):
    """What makes a face different from the others, and the face set upright. `row` is what the detector gave."""
    upright = _model().alignCrop(picture, np.asarray(row, np.float32))
    values = _model().feature(upright)[0].astype(np.float64)
    return values / np.linalg.norm(values), upright


# The people of a source

def _place(source):
    from tools.manifest import get_cached_file_digest

    return KEPT / f"{get_cached_file_digest(Path(source))[:16]}.json"


def load(source):
    """What is known of the people of a source, or None."""
    path = _place(source)
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else None


def _save(source, known):
    from tools.manifest import write_json

    KEPT.mkdir(parents=True, exist_ok=True)
    write_json(_place(source), known)
    return known


def _pictures(source, rate=None):
    """Pictures of the whole source: its key pictures, which fall on the changes of camera, or `rate` of them each second."""
    meta = get_video_metadata(source)
    tall = round(WIDTH * meta["height"] / meta["width"] / 2) * 2
    size = WIDTH * tall * 3
    process = subprocess.Popen(
        [get_ffmpeg_exe(), "-v", "error", "-nostdin", "-threads", "2", *(() if rate else ("-skip_frame", "nokey")), "-i", str(source), "-an",
         "-fps_mode", "passthrough", "-vf", f"{f'fps={rate},' if rate else ''}scale={WIDTH}:{tall}", "-pix_fmt", "bgr24", "-f", "rawvideo", "-"],
        stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, bufsize=size)
    try:
        while len(data := process.stdout.read(size)) == size:
            yield np.frombuffer(data, np.uint8).reshape(tall, WIDTH, 3)
    finally:
        process.kill()
        process.stdout.close()
        process.wait()


def _faces(source):
    duration = get_video_metadata(source)["duration"]
    closely = round(min(2.0, max(0.5, ENOUGH / duration)), 3)
    for rate in (None, closely):
        found, count = [], 0
        for picture in _pictures(source, rate):
            count += 1
            rows = face_detector(WIDTH, picture.shape[0], SURE).detect(picture)[1]
            for row in () if rows is None else rows:
                if row[3] >= TALLEST * picture.shape[0] and row[0] > 2 and row[0] + row[2] < WIDTH - 2:
                    found.append(signature(picture, row))
        if count >= min(ENOUGH, closely * duration):  # A short source has few key pictures, and some long ones hardly any.
            break
    step = max(1, -(-len(found) // MOST))
    return found[::step]


def together(signatures):
    """Put together the faces of each person: the two closest groups join until none are alike. The largest groups first."""
    count = len(signatures)
    if not count:
        return []
    alike = (signatures @ signatures.T).astype(np.float32)
    np.fill_diagonal(alike, -1)
    sizes, alive, groups = np.ones(count), np.ones(count, bool), [[index] for index in range(count)]
    nearest = alike.argmax(1)
    likeness = alike[np.arange(count), nearest]
    while True:
        one = int(np.argmax(np.where(alive, likeness, -2)))
        if likeness[one] < ALIKE:
            break
        other = int(nearest[one])
        alike[one] = alike[:, one] = (sizes[one] * alike[one] + sizes[other] * alike[other]) / (sizes[one] + sizes[other])
        alike[one, one], alike[other], alike[:, other] = -1, -1, -1
        sizes[one] += sizes[other]
        groups[one] += groups[other]
        alive[other], likeness[other] = False, -2
        again = np.append(np.flatnonzero(alive & ((nearest == one) | (nearest == other))), one)
        nearest[again] = alike[again].argmax(1)
        likeness[again] = alike[again, nearest[again]]
        closer = np.flatnonzero(alive & (alike[:, one] > likeness))
        nearest[closer], likeness[closer] = one, alike[closer, one]
    return sorted((groups[index] for index in np.flatnonzero(alive) if len(groups[index]) >= SEEN), key=len, reverse=True)


def scan(source):
    """Read a source and draw its board. What was already said about it is asked again: the numbers change."""
    found = _faces(source)
    groups, rows, known = together(np.array([face for face, _ in found])), [], []
    for number, group in enumerate(groups[:SHOWN], 1):
        middle = np.mean([found[index][0] for index in group], axis=0)
        middle /= np.linalg.norm(middle)
        best = sorted(group, key=lambda index: -float(found[index][0] @ middle))
        views = [best[index] for index in sorted({round(part) for part in np.linspace(0, len(best) - 1, ACROSS)})]
        known.append({"number": number, "views": len(group), "name": None, "face": [round(float(value), 5) for value in middle]})
        label = np.zeros((112, 112, 3), np.uint8)
        cv2.putText(label, str(number), (10, 62), cv2.FONT_HERSHEY_SIMPLEX, 1.6, (0, 255, 255), 4)
        cv2.putText(label, f"{len(group)} vues", (8, 98), cv2.FONT_HERSHEY_SIMPLEX, 0.55, (255, 255, 255), 1)
        faces = [found[index][1] for index in views]
        rows.append(np.hstack([label, *faces, *[np.zeros((112, 112, 3), np.uint8)] * (ACROSS - len(faces))]))
    board = _place(source).with_suffix(".jpg")
    board.parent.mkdir(parents=True, exist_ok=True)
    cv2.imencode(".jpg", np.vstack(rows) if rows else np.zeros((112, 112, 3), np.uint8), [cv2.IMWRITE_JPEG_QUALITY, 85])[1].tofile(board)
    return _save(source, {"source": str(Path(source).resolve()), "board": str(board), "people": known, "first": []})


def _called(known, label):
    """People of a number or of a name. A name can be that of several groups, such as somebody seen from the front and from the side."""
    label = str(label).strip()
    return [one for one in known["people"] if str(one["number"]) == label or (one["name"] or "").casefold() == label.casefold()]


def tell(source, names=None, first=None):
    """Name people by their number, and say who is shown first, by names or numbers. An empty `first` shows nobody first."""
    known = load(source) or scan(source)
    for number, name in (names or {}).items():
        found = [one for one in known["people"] if str(one["number"]) == str(number)]
        if not found:
            raise ValueError(f"Personne {number} absente de la planche, qui va de 1 à {len(known['people'])}")
        found[0]["name"] = name.strip() or None
    if first is not None:
        absent = [label for label in first if not _called(known, label)]
        if absent:
            raise ValueError(f"Inconnu dans cette vidéo : {', '.join(map(str, absent))}. Regarder la planche : {known['board']}")
        known["first"] = [str(label).strip() for label in first]
    return _save(source, known)


def missing(source, names):
    """Those of `names` that nobody of the source has received yet."""
    known = load(source) or scan(source)
    return [name for name in names if not _called(known, name)]


# While framing

@dataclass(frozen=True)
class Gallery:
    """Those who come first, among everybody known in the source."""
    faces: np.ndarray
    persons: tuple  # Name of each face, or None when it can be anybody.
    first: frozenset

    def rank(self, views):
        """1 for somebody who comes first, 0 for somebody else that is known, 0.5 in doubt: from the side, small or blurred."""
        votes = [vote for vote in map(self._who, views) if vote is not None]
        if not votes:
            return DOUBT
        first = sum(vote in self.first for vote in votes) / len(votes)
        return 1.0 if first > 0.5 else 0.0 if first < 0.5 else DOUBT

    def _who(self, view):
        likeness = self.faces @ view
        best = int(np.argmax(likeness))
        others = [value for value, person in zip(likeness, self.persons) if person != self.persons[best]]
        sure = likeness[best] >= KNOWN and likeness[best] - max(others, default=-1) >= APART
        return self.persons[best] if sure else None  # None too for a small group without a name: they mix people seen from the side.


def gallery(source):
    """The gallery of a source, or None when nobody comes first."""
    known = load(source) if KEPT.is_dir() and Path(source).is_file() else None
    if not known or not known["first"]:
        return None
    total = sum(one["views"] for one in known["people"])
    persons = tuple((one["name"] or str(one["number"])).casefold() if one["name"] or str(one["number"]) in known["first"] or one["views"] >= CLEAR * total
                    else None for one in known["people"])
    first = {(one["name"] or str(one["number"])).casefold() for label in known["first"] for one in _called(known, label)}
    return Gallery(np.array([one["face"] for one in known["people"]]), persons, frozenset(first))


def fingerprint(source):
    """Changes when other people come first, so that finished clips are made again. None when nobody does."""
    found = gallery(source)
    return hashlib.sha256(json.dumps([sorted(found.first), found.persons, found.faces.tolist()]).encode()).hexdigest()[:16] if found else None
