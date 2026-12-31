"""Decide what to show of each camera shot. The result is a list of shots for « frame.shots », that an author can change.

One person: the frame is centred on them and follows them gently. Two people who matter: one above the other when the
clip is tall. Somebody seen from behind, or cut by the side of the picture, never takes a half. Without a face that
can be trusted, the whole picture is shown.
"""
from dataclasses import dataclass

import numpy as np

from tools.decide.footage import Footage, person


@dataclass(frozen=True)
class Rules:
    """Numbers chosen on nine excerpts, then kept for six others. See docs/chantiers/21-un-seul-cadreur.md."""
    equal: float = 0.87      # Size of a face, compared with the largest, from which it matters as much.
    beside: float = 0.5      # Smallest size of the one who takes the place of a person seen from behind.
    group: float = 0.85      # Size from which somebody stands beside that person.
    long: float = 4.0        # Seconds from which a shot is searched for its best subject.
    changing: float = 4.0    # Cost of going from one person to another in a long shot.
    profile: float = 0.45    # Weight of a face seen from the side, compared with one that looks ahead.
    still: float = 0.18      # Part of the width of the frame where a person moves without moving it.
    smooth: float = 0.6      # Seconds. Softness of a move.
    widest: float = 0.85     # Largest face that fits, compared with the width of the frame.


class Framer:
    """`ratio` is the width of the picture divided by its height. Only a tall one is split between two people."""

    def __init__(self, footage: Footage, ratio=9 / 16, split=True, rules=Rules()):
        self.footage, self.rules = footage, rules
        self.width = min(footage.width, footage.height * ratio)
        self.split = split and ratio < 0.7

    def shots(self):
        """Shots in seconds from the start of the passage, one after the other."""
        found = []
        for first, last in self.footage.shots():
            shot, single, group = self._short(first, last)
            sweeps = self.footage.sweeps(first, last)
            if not group and (sweeps or single and (last - first) / self.footage.fps >= self.rules.long):
                found += self._long(first, last) or [shot]
            else:
                found.append(shot)
        return self._timed(_joined(found))

    def _timed(self, shots):
        """A shot starts half a picture early, so that rounding never leaves its first picture to the one before."""
        fps, total = self.footage.fps, round(self.footage.count / self.footage.fps, 6)
        for shot in shots:
            shot["start"] = round(max(0.0, shot["start"] - 0.5) / fps, 6)
            shot["end"] = total if shot["end"] >= self.footage.count else round((shot["end"] - 0.5) / fps, 6)
            if "track" in shot:
                shot["track"] = [[round(number / fps, 4), round(x, 5)] for number, x in shot["track"]]
        return shots

    # One camera shot

    def _short(self, first, last):
        """Return the shot, whether it shows one place, and whether it is the view of a group."""
        footage, middle = self.footage, self.footage.width / 2
        if self.split and footage.shows_two_pictures(first, last):
            left, right = footage.people(first, last, 0, middle), footage.people(first, last, middle)
            if left and right:
                return self._areas(first, last, self._half(left[0], 0, middle - 6), self._half(right[0], middle + 6, footage.width)), False, False
        people = footage.people(first, last)
        if not people:
            return _shot(first, last, "wide"), True, False
        if len(people) >= 3 and people[0].face.height < 0.11 * footage.height:
            return self._group(first, last, people)
        chosen = self._who(people)
        if not chosen:
            return _shot(first, last, "wide"), True, False
        chosen.sort(key=lambda found: found.face.x)
        left, right = chosen[0].face.x - chosen[0].face.width / 2, chosen[-1].face.x + chosen[-1].face.width / 2
        if len(chosen) > 1 and right - left > self.width * 0.92:
            if self.split:
                return self._two(first, last, chosen), False, False
            chosen = [max(chosen, key=lambda found: found.face.height)]
        return self._one(first, last, chosen), True, False

    def _who(self, people):
        """Those who matter in a shot, from the largest."""
        rules, largest = self.rules, people[0].face.height
        hidden = [one for one in people if one.face.height >= 0.6 * largest and (one.cut or one.turned_from(people, rules.beside))]
        if people[0] not in hidden:
            return [one for one in people if one.face.height >= rules.equal * largest and one not in hidden]
        others = [one for one in people if one not in hidden and not one.cut and one.face.height >= rules.beside * largest
                  and all(abs(one.face.x - other.face.x) > other.face.height for other in hidden)]
        if others:
            head = others[0].face
            return [one for one in others if one.face.height >= rules.group * head.height
                    and abs(one.face.x - head.x) + (one.face.width + head.width) / 2 < self.width * 0.92][:2]
        return [] if people[0].cut else [people[0]]

    def _group(self, first, last, people):
        """Small faces: the two on each side of the middle when they are close to each other, or the middle."""
        width = self.footage.width
        left = max((one for one in people if one.face.x < width / 2), key=lambda one: one.face.x, default=None)
        right = min((one for one in people if one.face.x >= width / 2), key=lambda one: one.face.x, default=None)
        outside = [one for one in (left, right) if one and abs(one.face.x - width / 2) + one.face.width * 0.8 > self.width / 2]
        if self.split and left and right and outside and right.face.x - left.face.x < width * 0.6:
            return self._pair(first, last, left, right), False, False
        return _shot(first, last, "focus", x=0.5), True, True

    def _one(self, first, last, chosen):
        """The frame on one person, or on people who fit in it together."""
        faces = [one.face for one in chosen]
        if max(face.width for face in faces) > self.rules.widest * self.width:
            return _shot(first, last, "wide")
        width = self.footage.width
        center = (min(face.x - face.width / 2 for face in faces) + max(face.x + face.width / 2 for face in faces)) / 2 if len(faces) > 1 else faces[0].x
        # Close to the middle, the frame of the camera is the right one.
        shot = _shot(first, last, "focus", x=0.5 if abs(center - width / 2) < width * 0.057 else round(center / width, 5))
        track = self._followed(chosen)
        if track:
            shot["track"] = track
        return shot

    def _followed(self, chosen):
        """Positions that keep the person inside, without answering to each of their moves."""
        looked = sorted({number for one in chosen for number, _ in one.seen})
        if len(looked) < 4:
            return None
        rules, fps = self.rules, self.footage.fps
        place = np.mean([np.interp(looked, [number for number, _ in one.seen], [face.x for _, face in one.seen]) for one in chosen], axis=0)
        if np.ptp(place) <= self.width * rules.still:
            return None
        free, numbers = self.width * rules.still / 2, np.arange(looked[0], looked[-1] + 1, max(1, round(fps / 8)))
        place = np.interp(numbers, looked, place)
        path = [place[0]]
        for x in place[1:]:
            path.append(min(max(path[-1], x - free), x + free))
        spread = max(0.1, rules.smooth * 8)
        around = np.arange(-int(3 * spread), int(3 * spread) + 1)
        weights = np.exp(-around * around / 2 / spread / spread)
        path = np.convolve(np.pad(path, len(around) // 2, "edge"), weights / weights.sum(), "valid")
        return [[int(number), float(x) / self.footage.width] for number, x in _simple(numbers, path)]

    # Two people

    def _two(self, first, last, chosen):
        """The widest gap parts the picture. The largest person of each side is shown."""
        gap = max(range(len(chosen) - 1), key=lambda index: chosen[index + 1].face.x - chosen[index].face.x)
        sides = chosen[:gap + 1], chosen[gap + 1:]
        return self._pair(first, last, *(max(side, key=lambda one: one.face.height) for side in sides))

    def _pair(self, first, last, left, right):
        limit = (left.face.x + left.face.width / 2 + right.face.x - right.face.width / 2) / 2
        return self._areas(first, last, self._half(left, 0, limit), self._half(right, limit, self.footage.width))

    def _half(self, one, left, right):
        """Head and shoulders of a person, without crossing the limits given."""
        face, tall = one.face, self.footage.height
        height = min(tall, max(face.height * 3.4, tall * 0.5), (right - left) / 1.125)
        width = height * 1.125
        return min(max(face.x - width / 2, left), right - width), min(max(face.y - height * 0.42, 0), tall - height), width, height

    def _areas(self, first, last, *halves):
        top, bottom = ([int(value) // 2 * 2 for value in half] for half in halves)
        return _shot(first, last, "areas", top=top, bottom=bottom)

    # Long shots

    def _long(self, first, last):
        """Follow the best subject from the start to the end, and change only when somebody else is clearly better."""
        footage = self.footage
        parts, looked, seconds = self._subjects(first, last), footage.looked(first, last), (last - first) / footage.fps
        parts = [part for part in parts if (part[-1][0] - part[0][0]) / footage.fps >= min(0.8, seconds * 0.4)
                 and np.median([face.edge for _, face in part]) > 0.1]
        if not parts or sum(map(len, parts)) < 0.35 * len(looked):
            return None
        limits = [first, *((before[-1][0] + after[0][0]) // 2 for before, after in zip(parts, parts[1:])), last]
        return [self._one(left, right, [person(part)]) for part, left, right in zip(parts, limits, limits[1:])]

    def _subjects(self, first, last):
        """The best series of faces (Viterbi), parted each time it goes to somebody else."""
        footage, rules = self.footage, self.rules
        looked, step = [number for number in footage.looked(first, last) if footage.faces[number]], footage.fps / 4
        if len(looked) < 4:
            return []

        def value(face):
            return (min(face.height / footage.height / 0.2, 1.5) * (rules.profile if face.eyes < 0.2 else 1)
                    * (0.3 if face.edge < 0.3 else 1))

        def same(before, after, elapsed):
            near = footage.width * 0.07 * max(1, min(4, elapsed / step))
            return abs(after.x - before.x) < near and 0.6 < after.height / before.height < 1.67

        scores, origins = [value(face) for face in footage.faces[looked[0]]], []
        for before, number in zip(looked, looked[1:]):
            row, origin = [], []
            for face in footage.faces[number]:
                costs = [score - (0 if same(other, face, number - before) else rules.changing)
                         for score, other in zip(scores, footage.faces[before])]
                best = int(np.argmax(costs))
                row.append(costs[best] + value(face) * (number - before) / step)
                origin.append(best)
            scores = row
            origins.append(origin)
        best = int(np.argmax(scores))
        path = [best]
        for origin in reversed(origins):
            best = origin[best]
            path.append(best)
        seen = [(number, footage.faces[number][index]) for number, index in zip(looked, reversed(path))]
        parts = [[seen[0]]]
        for before, after in zip(seen, seen[1:]):
            if same(before[1], after[1], after[0] - before[0]):
                parts[-1].append(after)
            else:
                parts.append([after])
        return parts


def _shot(first, last, frame, **settings):
    return {"start": first, "end": last, "frame": frame, **settings}


def _joined(shots):
    """Two shots of the camera framed alike are one for the clip. Fewer shots render faster."""
    kept = []
    for shot in shots:
        same = kept and {**kept[-1], "start": 0, "end": 0} == {**shot, "start": 0, "end": 0} and "track" not in shot
        if same:
            kept[-1]["end"] = shot["end"]
        else:
            kept.append(shot)
    return kept


def _simple(numbers, path, near=2.0):
    """Fewer points, never further than `near` pixels from the path."""
    kept, waiting = {0, len(path) - 1}, [(0, len(path) - 1)]
    while waiting:
        left, right = waiting.pop()
        if right - left < 2:
            continue
        far = np.abs(path[left:right + 1] - np.interp(numbers[left:right + 1], [numbers[left], numbers[right]], [path[left], path[right]]))
        worst = left + int(np.argmax(far))
        if far[worst - left] > near:
            kept.add(worst)
            waiting += [(left, worst), (worst, right)]
    return [(numbers[index], path[index]) for index in sorted(kept)]


def choose(source, start, end, *, ratio=9 / 16, split=True):
    """Shots of a passage of the source, in seconds from its start."""
    return Framer(Footage.read(source, start, end), ratio, split).shots()
