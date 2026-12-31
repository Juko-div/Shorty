"""Decide what to show of each camera shot. The result is a list of shots for « frame.shots », that an author can change.

The frame goes to the one who speaks. While nobody speaks, it stands in the middle of the source. It leaves the middle only
when nobody is there, or when somebody closer to the camera is on a side. Then it goes to them. With nobody on the sides either, it stays in the middle.
Those who come first for the author win over anybody else, even silent: see « people ». When none is there, nothing changes.
The picture is parted between two people only when that is asked for.
"""
from dataclasses import dataclass

import numpy as np

from tools.decide.footage import Footage, person
from tools.decide.people import DOUBT, gallery
from tools.decide.speaking import SURE

HALF, HEAD = 1.125, 0.42  # Shape of half a tall clip, and where the face stands in it from the top.
POINTS = 24  # Most points of a move, as in the plan of an author.


@dataclass(frozen=True)
class Rules:
    """Numbers of the decision. See docs/chantiers/21-un-seul-cadreur.md."""
    enough: float = 0.7      # Worth of somebody in the middle, compared with the best subject, from which the frame stays.
    close: float = 0.85      # Height of a face in the middle, compared with that subject, from which the frame stays too.
    held: float = 0.8        # Part of the shot when the middle must hold such a person.
    speaking: float = 2.0    # Added to the worth of the one who speaks: more than any difference of size.
    first: float = 5.0       # Added to the worth of somebody who comes first: more than all the rest together.
    visible: float = 0.45    # Height, compared with a close face of the shot, under which coming first does not count.
    profile: float = 0.45    # Weight of a face seen from the side, compared with one that looks ahead.
    changing: float = 6.0    # Cost of going from one person to another in the same shot.
    loyal: float = 2.5       # How much more it costs to go to somebody silent: the last one who spoke keeps the frame.
    shortest: float = 1.6    # Seconds: a subject kept for less is not worth a move.
    tiny: float = 0.11       # Height of the largest face, in the picture, when people are seen from far away.
    room: float = 0.12       # Space kept beside a face, in widths of that face.
    drift: float = 0.22      # Part of the width of the frame where a person moves without moving it.
    smooth: float = 0.6      # Seconds. Softness of a move.


class Framer:
    """`ratio` is the width of the picture divided by its height."""

    def __init__(self, footage: Footage, ratio=9 / 16, split=False, rules=Rules()):
        self.footage, self.split, self.rules = footage, split, rules
        self.width = min(footage.width, footage.height * ratio)

    def shots(self):
        """Shots in seconds from the start of the passage, one after the other."""
        found = []
        for first, last in self.footage.shots():
            both = self._pair(first, last) if self.split else None
            if both:
                found.append(self._parted(first, last, *both))
                continue
            far = self._far(first, last)
            if far is not None:
                found.append(_shot(first, last, far))
                continue
            parts = self._subjects(first, last)
            if not parts:
                found.append(_shot(first, last, 0.5))
                continue
            limits = [first, *((before[-1][0] + after[0][0]) // 2 for before, after in zip(parts, parts[1:])), last]
            found += [self._framed(left, right, part) for part, left, right in zip(parts, limits, limits[1:])]
        return self._timed(found)

    def _timed(self, shots):
        """A shot starts half a picture early, so that rounding never leaves its first picture to the one before."""
        fps, total = self.footage.fps, round(self.footage.count / self.footage.fps, 6)
        for shot in shots:
            shot["start"] = round(max(0.0, shot["start"] - 0.5) / fps, 6)
            shot["end"] = total if shot["end"] >= self.footage.count else round((shot["end"] - 0.5) / fps, 6)
            if "track" in shot:
                shot["track"] = [[round(number / fps, 4), round(x, 5)] for number, x in shot["track"]]
        return shots

    def _far(self, first, last):
        """Where the frame stands when the camera shows many people from far away: on the best of those near the middle."""
        people, middle = self.footage.people(first, last), self.footage.width / 2
        if len(people) < 4 or people[0].face.height > self.rules.tiny * self.footage.height:
            return None
        if any(_speaks(one.face) or one.face.first > DOUBT for one in people):  # Whoever speaks is followed, however far.
            return None
        nearest = min(people, key=lambda one: abs(one.face.x - middle))
        if abs(nearest.face.x - middle) < self.width * 0.3:
            return 0.5
        near = [one for one in people if abs(one.face.x - middle) < 0.25 * self.footage.width] or [nearest]
        return self._part(max(near, key=lambda one: self._worth(one.face)).face.x, self.width / 2, 2 * middle - self.width / 2)

    # Where the frame stands

    def _framed(self, first, last, part):
        """The middle when it holds somebody who matters, the subject otherwise."""
        left, right = self._limits(first, last, part)
        middle = self.footage.width / 2
        if (left, right) == (0, self.footage.width):
            subject = person(part).face

            def matters(face):
                if subject.first > DOUBT >= face.first:
                    return False
                if _speaks(subject) > 0.3:  # Somebody who listens in the middle does not keep the frame there.
                    return abs(face.x - subject.x) < 0.1 * self.footage.width
                return self._worth(face) >= self.rules.enough * self._worth(subject) or face.height >= self.rules.close * subject.height

            sliced = not self._holds(middle, subject) and abs(subject.x - middle) - subject.width / 2 < self.width / 2
            looked = [self.footage.faces[number] for number in self.footage.looked(first, last) if self.footage.faces[number]]
            if not sliced and np.mean([any(self._holds(middle, face) and matters(face) for face in seen) for seen in looked]) >= self.rules.held:
                return _shot(first, last, 0.5)
        low, high = left + self.width / 2, right - self.width / 2
        place = np.array([face.x for _, face in part])
        start = middle if low <= middle <= high and self._holds(middle, part[0][1]) else None
        path = self._followed(part, start)
        if path is None:
            return _shot(first, last, self._part(self._clear(first, last, person(part).face, min(max(np.median(place), low), high)), low, high))
        track = [[number, self._part(x, low, high)] for number, x in path]
        if np.ptp([x for _, x in track]) < 0.01:
            return _shot(first, last, track[0][1])
        return {**_shot(first, last, track[0][1]), "track": track}

    def _clear(self, first, last, subject, center):
        """Move the frame a little when it cuts the face of somebody else, as long as the subject stays well inside."""
        others = [one.face for one in self.footage.people(first, last)
                  if one.face.height >= 0.6 * subject.height and abs(one.face.x - subject.x) > subject.width / 2]

        def cut(place):
            return sum(abs(abs(face.x - place) - self.width / 2) < face.width * 0.45 for face in others)

        moves = sorted((step * self.width / 40 for step in range(-10, 11)), key=abs)
        return center + min((move for move in moves if self._holds(center + move, subject)), key=lambda move: cut(center + move), default=0)

    def _limits(self, first, last, part):
        """Columns that the frame does not cross. A source that shows two pictures side by side has a wall in the middle."""
        width = self.footage.width
        if not self.footage.shows_two_pictures(first, last) or self.width > width / 2:
            return 0, width
        return (0, width / 2) if np.median([face.x for _, face in part]) < width / 2 else (width / 2, width)

    def _part(self, x, low, high):
        return round(float(min(max(x, low), high)) / self.footage.width, 5)

    def _holds(self, center, face):
        """Whether a frame shows the whole of a face. One wider than the frame only has to be centred."""
        free = (self.width - face.width * (1 + 2 * self.rules.room)) / 2
        return abs(face.x - center) <= max(free, self.width * 0.08)

    def _followed(self, part, start):
        """Positions that keep the person inside, without answering to each of their moves. None when the frame can stay still."""
        rules, fps = self.rules, self.footage.fps
        looked, place = [number for number, _ in part], [face.x for _, face in part]
        if len(looked) < 4 or start is None and np.ptp(place) <= 2 * rules.drift * self.width:
            return None
        free, numbers = self.width * rules.drift, np.arange(looked[0], looked[-1] + 1, max(1, round(fps / 8)))
        place = np.interp(numbers, looked, place)
        path = [place[0] if start is None else start]
        for x in place[1:]:
            path.append(min(max(path[-1], x - free), x + free))
        spread = max(0.1, rules.smooth * 8)
        around = np.arange(-int(3 * spread), int(3 * spread) + 1)
        weights = np.exp(-around * around / 2 / spread / spread)
        path = np.convolve(np.pad(path, len(around) // 2, "edge"), weights / weights.sum(), "valid")
        room = max(0.0, (self.width - np.median([face.width for _, face in part]) * 1.1) / 2)
        path = np.clip(path, place - room, place + room)  # When the camera turns fast, a soft move would lose the person.
        near, points = 2.0, _simple(numbers, path)
        while len(points) > POINTS:
            near *= 1.5
            points = _simple(numbers, path, near)
        return [(int(number), float(x)) for number, x in points]

    # Two people, on demand

    def _pair(self, first, last):
        """The two largest people who do not fit in the frame together, from left to right. None when there is only one to show."""
        middle, people = self.footage.width / 2, self.footage.people(first, last)
        if self.footage.shows_two_pictures(first, last):
            sides = self.footage.people(first, last, 0, middle), self.footage.people(first, last, middle)
            return (sides[0][0], sides[1][0]) if all(sides) else None
        people = [one for one in people if not one.cut and not one.turned_from(people, self.rules.enough)]
        for other in people[1:]:
            apart = abs(other.face.x - people[0].face.x) + (other.face.width + people[0].face.width) / 2
            if other.face.height >= self.rules.enough * people[0].face.height and apart > self.width * 0.92:
                return tuple(sorted((people[0], other), key=lambda one: one.face.x))
        return None

    def _parted(self, first, last, left, right):
        """Head and shoulders of each, one above the other. Neither goes over the limit between them."""
        limit = (left.face.x + left.face.width / 2 + right.face.x - right.face.width / 2) / 2

        def half(face, low, high):
            tall = self.footage.height
            height = min(tall, max(face.height * 3.4, tall * 0.5), (high - low) / HALF)
            corner = min(max(face.x - height * HALF / 2, low), high - height * HALF), min(max(face.y - height * HEAD, 0), tall - height)
            return [int(value) // 2 * 2 for value in (*corner, height * HALF, height)]

        return {"start": first, "end": last, "frame": "areas", "top": half(left.face, 0, limit), "bottom": half(right.face, limit, self.footage.width)}

    # Who matters

    def _worth(self, face, usual=None):
        """Close to the camera, looking at it, whole, and speaking. `usual` is the height that counts as close in this shot."""
        size = min(face.height / (usual or 0.2 * self.footage.height), 1.5)
        return size * _whole(face) * ((self.rules.profile if face.eyes < 0.2 else 1) + self.rules.speaking * _speaks(face))

    def _ranked(self, face, usual):
        """The same, where those who come first win unless they are tiny. Between them, nothing changes.
        Somebody who speaks and cannot be named is not set aside for a silent one: it is often one of them, seen from the side."""
        known = 1.0 if face.first > DOUBT and face.height >= self.rules.visible * usual else _speaks(face) if face.first == DOUBT else 0.0
        return self._worth(face, usual) + self.rules.first * _whole(face) * known

    def _subjects(self, first, last):
        """The best series of faces (Viterbi), parted each time it goes to somebody else."""
        footage, rules = self.footage, self.rules
        every = footage.looked(first, last)
        looked, step = [number for number in every if footage.faces[number]], footage.fps / 4
        if len(looked) < max(1, 0.2 * len(every)):
            return []

        usual = min(0.2 * footage.height, float(np.median([max(face.height for face in footage.faces[number]) for number in looked])))

        def same(before, after, elapsed, turned):
            near = footage.width * 0.11 * max(1, min(3, elapsed / step))
            return abs(after.x - before.x - turned) < near and 0.7 < after.height / before.height < 1.43

        turns = {}
        scores, origins = [self._ranked(face, usual) for face in footage.faces[looked[0]]], []
        for before, number in zip(looked, looked[1:]):
            row, origin, turned = [], [], _turned(footage.faces[before], footage.faces[number], footage.width)
            turns[number] = turned
            for face in footage.faces[number]:
                leaving = rules.changing * (1 if _speaks(face) or face.first > DOUBT else rules.loyal)
                costs = [score - (0 if same(other, face, number - before, turned) else leaving)
                         for score, other in zip(scores, footage.faces[before])]
                best = int(np.argmax(costs))
                row.append(costs[best] + self._ranked(face, usual) * min(4, (number - before) / step))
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
            if same(before[1], after[1], after[0] - before[0], turns[after[0]]):
                parts[-1].append(after)
            else:
                parts.append([after])
        lasting = [part for part in parts if (part[-1][0] - part[0][0]) / footage.fps >= rules.shortest]
        return lasting or [max(parts, key=len)]


def _turned(before, after, width):
    """How far the camera turned between two pictures: the move that brings most faces onto another one."""
    best, found = (0, 0.0), 0.0
    for one in before:
        for other in after:
            move = other.x - one.x
            if abs(move) > width * 0.25 or not 0.8 < other.height / one.height < 1.25:
                continue
            kept = sum(any(abs(face.x + move - seen.x) < width * 0.03 and 0.8 < seen.height / face.height < 1.25 for seen in after) for face in before)
            if (kept, -abs(move)) > best:
                best, found = (kept, -abs(move)), move
    return found


def _whole(face):
    """Little for a face that the edge of the picture cuts."""
    return 0.1 if face.edge < 0.1 else 0.3 if face.edge < 0.3 else 1


def _speaks(face):
    """From 0, silent or not sure, to 1."""
    return min(1.0, face.voice / 3) if face.voice > SURE * 0.7 else 0.0


def _shot(first, last, x):
    return {"start": first, "end": last, "frame": "focus", "x": x}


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


def choose(source, start, end, *, ratio=9 / 16, split=False):
    """Shots of a passage of the source, in seconds from its start."""
    return Framer(Footage.read(source, start, end, gallery(source)), ratio, split).shots()
