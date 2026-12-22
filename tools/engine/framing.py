"""Clip-local framing decisions. No decoding or analysis here."""
from collections.abc import Sequence
from copy import deepcopy
from math import hypot, isfinite

from .face_observations import FaceObservation

EPS = 1e-8


def number(value):
    if type(value) not in (int, float) or not isfinite(value):
        raise ValueError("Coordonnée ou instant invalide")
    return value


def video(document, target):
    matches = [item for track in document["tracks"] for item in track.get("items", [])
               if item.get("id") == target]
    if len(matches) != 1 or matches[0]["type"] not in ("video", "framed_video"):
        raise ValueError("Identifiant vidéo absent ou ambigu")
    return matches[0]


def validate(item):
    plan = item["framing"]
    if not isinstance(plan, dict) or plan.get("version") != 1 or item.get("move"):
        raise ValueError("Cadrage incompatible")
    length = number(item.get("_full_duration", item["duration"]))
    phase = number(item.get("_phase", 0))
    if phase < 0 or phase + number(item["duration"]) > length + EPS:
        raise ValueError("Fenêtre de cadrage invalide")
    tracks = plan["tracks"]
    if not isinstance(tracks, dict) or set(tracks) not in ({"solo"}, {"left", "right"}):
        raise ValueError("Une trajectoire solo ou deux trajectoires sont requises")
    for points in tracks.values():
        previous = -1
        if not isinstance(points, list) or not points or not points[0] or points[0][0] != 0:
            raise ValueError("Trajectoire sans point initial")
        for t, x, y in points:
            if not previous < number(t) <= length + EPS or not (
                0 <= number(x) <= 1 and 0 <= number(y) <= 1
            ):
                raise ValueError("Points de cadrage invalides")
            previous = t
    allowed = {"solo"} if "solo" in tracks else {"duo", "left", "right"}
    previous = -1
    if not plan["layouts"] or not plan["layouts"][0] or plan["layouts"][0][0] != 0:
        raise ValueError("Disposition initiale manquante")
    for t, mode in plan["layouts"]:
        if mode not in allowed or not previous < number(t) < length:
            raise ValueError("Disposition incompatible avec les trajectoires")
        previous = t
    for subject, ranges in plan["overrides"].items():
        if subject not in tracks:
            raise ValueError("Sujet inconnu")
        previous = 0
        for a, b, x, y in ranges:
            if not previous <= number(a) < number(b) <= length + EPS or not (
                0 <= number(x) <= 1 and 0 <= number(y) <= 1
            ):
                raise ValueError("Correction hors limites")
            previous = b


def modify(item, *, mode=None, subject=None, x=None, y=None, start=0, end=None):
    """Replace only the selected half-open interval. Missing coordinates clear a lock."""
    if item["type"] != "framed_video" or "_phase" in item:
        raise ValueError("Utiliser une coupe suivie complète")
    plan = item["framing"]
    length = item["duration"]
    end = length if end is None else end
    if not 0 <= number(start) < number(end) <= length:
        raise ValueError("Plage en dehors du clip")
    if mode is not None:
        if subject is not None or x is not None or y is not None:
            raise ValueError("Séparer la disposition et la correction")
        old = plan["layouts"]
        rows = [row for row in old if row[0] < start] + [[start, mode]]
        if end < length:
            rows.append([end, next(m for t, m in reversed(old) if t <= end)])
            rows.extend(row for row in old if row[0] > end)
        plan["layouts"] = [row for n, row in enumerate(rows) if not n or row[1] != rows[n-1][1]]
    else:
        if subject not in plan["tracks"] or (x is None) != (y is None):
            raise ValueError("Sujet ou point de correction invalide")
        locks = plan["overrides"]
        rows = []
        for a, b, cx, cy in locks.get(subject, []):
            if a < start:
                rows.append([a, min(b, start), cx, cy])
            if b > end:
                rows.append([max(end, a), b, cx, cy])
        if x is not None:
            rows.append([start, end, number(x), number(y)])
        if rows:
            locks[subject] = sorted(rows)
        else:
            locks.pop(subject, None)
    validate(item)


def attach(item, plan):
    if plan is None:
        item.pop("framing", None)
        item["type"] = "video"
    else:
        item["framing"] = deepcopy(plan)
        item["type"] = "framed_video"
        validate(item)


def plan_from_observations(samples: Sequence[FaceObservation], *, duo: bool):
    """Resolve trajectories from reusable, ordered clip-relative face observations."""
    # Establish the two seats from the first unambiguous observation.
    if duo:
        pair = next(
            (row for _, row in samples if len(row) == 2 and row[1].x - row[0].x >= .20),
            None,
        )
        if pair is None:
            raise ValueError("Deux visages distincts requis dans le même plan")
        seam = (pair[0].x + pair[1].x) / 2
        names = ("left", "right")
    else:
        names = ("solo",)
    tracks = {name: [] for name in names}
    missed = {name: 0 for name in names}
    for t, row in samples:
        for name, points in tracks.items():
            candidates = row if not duo else [
                face for face in row
                if (face.x < seam - .015 if name == "left" else face.x > seam + .015)
            ]
            if points:
                _, px, py = points[-1]
                face = min(candidates, key=lambda f: hypot(f.x - px, f.y - py), default=None)
                if not face or hypot(face.x - px, face.y - py) > .25:
                    missed[name] += 1
                    continue
                x, y, _ = face
                if abs(x - px) < .012 and abs(y - py) < .018:
                    continue
                # Hold during detection gaps, ease only into the next sample.
                if t - points[-1][0] > .38:
                    points.append([round(t - .24, 6), px, py])
                points.append([t, round(px + .55 * (x - px), 5), round(py + .55 * (y - py), 5)])
            elif candidates:
                x, y, _ = max(candidates, key=lambda f: f.reference_area)
                points.append([0, round(x, 5), round(y, 5)])
            else:
                missed[name] += 1
    if not all(tracks.values()):
        raise ValueError("Visage non détecté sur la coupe")
    return {"version": 1, "tracks": tracks, "layouts": [[0, "duo" if duo else "solo"]],
            "overrides": {}, "samples": len(samples), "missed": missed}
