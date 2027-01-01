"""Kinds of settings. Each one checks a value, places its times on the clip and describes itself.

Three clocks exist. An instant counts from the clip, or follows a word. What was read in the source, such as
the position of a face, counts from the start of the passage and slides when the cut moves.
"""
import re
from collections.abc import Mapping
from math import isfinite
from numbers import Real
from typing import NamedTuple

from .errors import EngineError

GONE = object()  # What a time becomes when the cut removed its word.


def shown(value):
    text = repr(value)
    return text if len(text) <= 60 else text[:57] + "..."


def finite(value):
    """Whether a value is a number that can be used."""
    try:
        return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)
    except OverflowError:
        return False


class Kind:
    """Anything. Used for values that the engine only passes on."""
    name = "any"

    def __init__(self, help=""):
        self.help = help

    def read(self, value):
        """Return the value to keep, or raise ValueError with what was expected."""
        return value

    def place(self, value, clock):
        """Return the value in seconds of the clip, or GONE."""
        return value

    def copies(self, value, clock):
        """Every place that an item of a list takes in a clip made of several pieces: none, one, or more when a passage is heard twice."""
        placed = self.place(value, clock)
        return () if placed is GONE else (placed,)

    def anchor(self, value, hold):
        """The value, where `hold` ties each moment given in seconds to the word beside it."""
        return value

    def words(self, value):
        """Identifiers of the words that the value follows."""
        return ()

    def files(self, value):
        """Files that must exist."""
        return ()

    def moments(self, value):
        """When it shows or sounds, once placed on the clip."""
        return ()

    def describe(self):
        return {"type": self.name, **({"help": self.help} if self.help else {})}


class Prepared(Kind):
    """Written by the renderer just before the clip. Never asked from an author."""
    name = "prepared"


class Number(Kind):
    name = "number"

    def __init__(self, least=None, most=None, whole=False, help=""):
        super().__init__(help)
        self.least, self.most, self.whole = least, most, whole

    def read(self, value):
        if not finite(value):
            raise ValueError("expected a number")
        if self.whole and value != int(value):
            raise ValueError("expected a whole number")
        if (self.least is not None and value < self.least) or (self.most is not None and value > self.most):
            raise ValueError("number out of range")
        return value

    def describe(self):
        limits = {"min": self.least, "max": self.most}
        return {**super().describe(), "type": "integer" if self.whole else "number",
                **{key: value for key, value in limits.items() if value is not None}}


class Length(Kind):
    """Pixels, or a calculation that FFmpeg does. Nothing in it can end the filter and start another one."""
    name = "length"
    CALCULATION = re.compile(r"[0-9A-Za-z_.+\-*/() ]+")

    def read(self, value):
        if not isinstance(value, str):
            return Number().read(value)
        if not self.CALCULATION.fullmatch(value):
            raise ValueError("expected pixels or a simple calculation such as W/10")
        return value


class Flag(Kind):
    name = "boolean"

    def read(self, value):
        if not isinstance(value, bool):
            raise ValueError("expected true or false")
        return value


class Text(Kind):
    name = "string"

    def read(self, value):
        if not isinstance(value, str) or not value.strip():
            raise ValueError("expected text")
        return value


class File(Text):
    name = "file"

    def files(self, value):
        return (value,)


class Choice(Kind):
    name = "string"

    def __init__(self, *choices, help=""):
        super().__init__(help)
        self.choices = choices

    def read(self, value):
        if value not in self.choices:
            raise ValueError(f"expected one of {', '.join(self.choices)}")
        return value

    def describe(self):
        return {**super().describe(), "choices": list(self.choices)}


class Several(Kind):
    """A list. `count` imposes its length, `least` refuses a shorter one."""
    name = "list"

    def __init__(self, kind, count=None, help="", least=0):
        super().__init__(help)
        self.kind, self.count, self.least = kind, count, least

    def read(self, value):
        if not isinstance(value, (list, tuple)):
            raise ValueError("expected a list")
        if self.count is not None and len(value) != self.count:
            raise ValueError(f"expected {self.count} values")
        if len(value) < self.least:
            raise ValueError(f"expected at least {self.least}")
        return tuple(self.kind.read(item) for item in value)

    def place(self, value, clock):
        if clock.parts and self.count is None:
            kept = tuple(found for item in value for found in self.kind.copies(item, clock))
        else:
            kept = tuple(item for item in (self.kind.place(item, clock) for item in value) if item is not GONE)
        return GONE if value and not kept else kept

    def anchor(self, value, hold):
        return tuple(self.kind.anchor(item, hold) for item in value)

    def words(self, value):
        return [word for item in value for word in self.kind.words(item)]

    def files(self, value):
        return [file for item in value for file in self.kind.files(item)]

    def moments(self, value):
        return [time for item in value for time in self.kind.moments(item)]

    def describe(self):
        return {**super().describe(), "items": self.kind.describe(), **({"count": self.count} if self.count else {}),
                **({"min_items": self.least} if self.least else {})}


class Fields(Kind):
    """An object whose keys are known."""
    name = "object"

    def __init__(self, required, optional=None, help=""):
        super().__init__(help)
        self.required, self.optional = required, optional or {}
        self.kinds = {**required, **self.optional}

    def read(self, value):
        if not isinstance(value, Mapping):
            raise ValueError("expected an object")
        for key in self.required:
            if key not in value:
                raise ValueError(f"« {key} » is missing")
        for key in value:
            if key not in self.kinds:
                raise ValueError(f"« {key} » is not one of {', '.join(self.kinds)}")
        result = {}
        for key, item in value.items():
            try:
                result[key] = self.kinds[key].read(item)
            except ValueError as error:
                raise ValueError(f"« {key} » {error}") from None
        return result

    def place(self, value, clock):
        placed = {key: self.kinds[key].place(item, clock) for key, item in value.items()}
        return GONE if any(item is GONE for item in placed.values()) else placed

    def anchor(self, value, hold):
        return {key: self.kinds[key].anchor(item, hold) for key, item in value.items()}

    def words(self, value):
        return [word for key, item in value.items() for word in self.kinds[key].words(item)]

    def files(self, value):
        return [file for key, item in value.items() for file in self.kinds[key].files(item)]

    def moments(self, value):
        return [time for key, item in value.items() for time in self.kinds[key].moments(item)]

    def describe(self):
        return {**super().describe(), "required": list(self.required),
                "properties": {key: kind.describe() for key, kind in self.kinds.items()}}


class WordId(Text):
    """A word of the montage. It is left out when the cut removes it."""
    name = "word"

    def place(self, value, clock):
        return value if clock.word(value) else GONE

    def copies(self, value, clock):
        return clock.heard(value)

    def words(self, value):
        return (value,)


class Instant(Kind):
    """A moment of the clip: a number of seconds from its start, or an anchor."""
    name = "instant"

    def read(self, value):
        if not isinstance(value, Mapping):
            return Number(least=0).read(value)
        anchor = "word" if "word" in value else "from"
        allowed = {"word", "edge", "offset"} if anchor == "word" else {"from", "offset"}
        if anchor not in value or set(value) - allowed:
            raise ValueError('expected seconds, {"word", "edge", "offset"} or {"from", "offset"}')
        Number().read(value.get("offset", 0))
        if anchor == "word":
            WordId().read(value["word"])
        Choice("start", "end").read(value.get("edge", "start") if anchor == "word" else value["from"])
        return dict(value)

    def place(self, value, clock):
        return clock.instant(value)

    def copies(self, value, clock):
        if not isinstance(value, Mapping) or "word" not in value:
            return super().copies(value, clock)
        return tuple(clock.instant({**value, "word": name}) for name in clock.heard(value["word"]))

    def anchor(self, value, hold):
        return hold(value) if isinstance(value, Real) and value > 0.05 else value  # What opens the clip still opens it.

    def moments(self, value):
        return (value,)

    def words(self, value):
        return (value["word"],) if isinstance(value, Mapping) and "word" in value else ()


class Span(Kind):
    """Two instants. What leaves the clip is cut."""
    name = "span"

    def read(self, value):
        pair = Several(Instant(), 2).read(value)
        if all(isinstance(item, Real) for item in pair) and pair[0] >= pair[1]:
            raise ValueError("expected a start before an end")
        return pair

    def place(self, value, clock):
        start, end = (clock.instant(item) for item in value)
        if start is GONE or end is GONE:
            return GONE
        end = min(end, clock.duration)
        return (start, end) if start < end else GONE

    def copies(self, value, clock):
        edges = [clock.filmed(item) for item in value]
        if None not in edges:  # Between two words of the source: what each piece takes of it.
            found = []
            for left, right in ((part.slide(left), part.slide(right)) for part, left, right in clock.within(*edges)):
                start = found.pop()[0] if found and abs(found[-1][1] - left) < 1e-3 else left
                found.append((start, right))
            return tuple(found)
        starts, ends = (Instant().copies(item, clock) for item in value)
        found = ((start, min((end for end in ends if end > start), default=start)) for start in starts)
        return tuple((start, min(end, clock.duration)) for start, end in found if start < min(end, clock.duration))

    def anchor(self, value, hold):
        return tuple(hold(item) if isinstance(item, Real) else item for item in value)

    def moments(self, value):
        return ((value[0] + value[1]) / 2,)

    def words(self, value):
        return [word for item in value for word in Instant().words(item)]


class PassageTime(Number):
    """Seconds from the start of the passage."""
    name = "passage_time"

    def place(self, value, clock):
        return clock.slide(value)

    def describe(self):
        return {**super().describe(), "type": self.name}


class PassageSpan(Several):
    """A start and an end, in seconds from the start of the passage."""

    def __init__(self, help=""):
        super().__init__(PassageTime(), 2, help)

    def copies(self, value, clock):
        return tuple((part.slide(start), part.slide(end)) for part, start, end in clock.within(*value))

    def describe(self):
        return {**Kind.describe(self), "type": "passage_span"}


class Filmed(Fields):
    """Something seen in the source from its « start » to its « end »."""

    def copies(self, value, clock):
        return tuple({**self.place(value, part), "start": part.slide(start), "end": part.slide(end)}
                     for part, start, end in clock.within(value["start"], value["end"]))


class Moving(Kind):
    """One position in pixels, or shots: [start, end, position] holds, [start, end, from, to] slides."""
    name = "position"

    def read(self, value):
        if not isinstance(value, (list, tuple)):
            return Number().read(value)
        shots = tuple(Several(Number()).read(shot) for shot in value)
        if not shots or any(len(shot) not in (3, 4) for shot in shots):
            raise ValueError("expected a number, or shots of 3 or 4 numbers")
        return shots

    def place(self, value, clock):
        if not isinstance(value, tuple):
            return value
        if clock.parts:  # Each piece holds its own positions, up to the next one.
            return tuple((part.slide(start), part.slide(end), *_between(shot, start, end))
                         for part in clock.parts for shot, start, end in _held(value, part))
        return tuple((clock.slide(shot[0]), clock.slide(shot[1]), *shot[2:]) for shot in value)


def _held(shots, part):
    """Shots during a piece. The first one holds before it starts, and the last one after its end."""
    last = len(shots) - 1
    for index, shot in enumerate(shots):
        start = part.left if index == 0 else max(part.left, shots[index - 1][1])
        end = part.right if index == last else min(part.right, shot[1])
        if start < end:
            yield shot, start, end


def _between(shot, start, end):
    """Position of a shot, or those where its move stands when a piece begins and stops."""
    if len(shot) == 3 or shot[1] - shot[0] <= 1e-3:
        return (shot[2],)
    return tuple(shot[2] + (shot[3] - shot[2]) * min(1.0, max(0.0, (time - shot[0]) / (shot[1] - shot[0]))) for time in (start, end))


WORD = Fields(
    {"id": Text(), "text": Text(), "start": Number(help="Seconds in the source."),
     "end": Number(help="Seconds in the source.")},
    {"segment": Number(whole=True, help="Sentence of the transcript. A caption never joins two of them."),
     "phrase": Flag(help="The transcript only timed this whole sentence.")})
SIMPLE = {float: Number, int: lambda: Number(whole=True), str: Text, bool: Flag}


def kind_of(annotation):
    """Kind of a setting. A new effect may simply write float, int, str or bool."""
    if isinstance(annotation, Kind):
        return annotation
    if annotation in SIMPLE:
        return SIMPLE[annotation]()
    raise TypeError(f"Declare this setting with a kind of tools.engine.settings: {annotation}")


class Clock:
    """Turns the times of a montage into seconds of its clip."""
    parts = ()  # Filled when the clip is made of several pieces.

    def __init__(self, start, duration, words=(), passage=None):
        self.start, self.duration = start, duration
        self.known = {word["id"]: word for word in words}
        self.moved = passage is not None and tuple(passage) != (start, duration)
        self.shift = passage[0] - start if self.moved else 0.0
        self.end = round(start + duration, 6)

    def word(self, name):
        """The word, or None when it is outside the cut."""
        if name not in self.known:
            if name.partition("~")[0] in self.known:  # It was the second time of a word that is now heard once.
                return None
            raise EngineError("unknown_word", f"Unknown word: {name}", word=name)
        word = self.known[name]
        return word if word["end"] >= self.start and word["start"] <= self.end else None

    def slide(self, seconds):
        return round(seconds + self.shift, 6) if self.shift else seconds

    def instant(self, value):
        if not isinstance(value, Mapping):
            return value
        offset = value.get("offset", 0.0)
        if "from" in value:
            return max(0.0, (self.duration if value["from"] == "end" else 0.0) + offset)
        word = self.word(value["word"])
        return max(0.0, round(word[value.get("edge", "start")] - self.start + offset, 6)) if word else GONE


HEARD = 0.04  # Seconds: less of a word is not heard.


class Part(NamedTuple):
    """One piece of a clip: what it takes, in seconds from the start of the passage, and how far it moves."""
    left: float
    right: float
    shift: float
    parts = ()

    def slide(self, seconds):
        return round(seconds + self.shift, 6)


class PiecesClock(Clock):
    """The clock of a clip made of several pieces of the source, in the order they play. A piece can play twice."""

    def __init__(self, pieces, words, origin):
        super().__init__(0.0, round(sum(end - start for start, end in pieces), 6))
        self.origin = origin
        self.moved, self.parts, self.words, self._all = True, [], [], {word["id"]: word for word in words}
        self._names, length = {}, 0.0
        for rank, (start, end) in enumerate(pieces):
            self.parts.append(Part(start - origin, end - origin, round(length - start + origin, 9)))
            for word in words:
                first, last = max(start, word["start"]), min(end, word["end"])
                if last - first > HEARD or start <= (word["start"] + word["end"]) / 2 < end:
                    self._names.setdefault(word["id"], []).append(len(self.words))
                    # Two pieces are two sentences: a caption never joins them.
                    self.words.append({**word, "start": round(first - start + length, 6), "end": round(last - start + length, 6),
                                       "segment": rank * 1_000_000 + word.get("segment", 0), "piece": rank})
            length += end - start
        lengths = [round(end - start, 3) for start, end in pieces]
        for name, places in self._names.items():
            # A word keeps its name in the longest piece, where the story is told. The others are its copies.
            main = max(places, key=lambda place: lengths[self.words[place]["piece"]])
            copies = iter(range(2, len(places) + 1))
            self._names[name] = [name if place == main else f"{name}~{next(copies)}" for place in places]
            for place, given in zip(places, self._names[name]):
                self.words[place]["id"] = given
        for word in self.words:
            del word["piece"]
        self.known = {word["id"]: word for word in self.words}

    def filmed(self, value):
        """An instant that follows a word, in seconds of the passage. None when it follows something else, or one copy of a word."""
        word = self._all.get(value.get("word")) if isinstance(value, Mapping) else None
        return word and word[value.get("edge", "start")] + value.get("offset", 0.0) - self.origin

    def passage(self, source):
        """Seconds of the source, counted from the start of the passage."""
        return source - self.origin

    def heard(self, name):
        """The word each time it is heard in the clip."""
        if name.partition("~")[0] not in self._all:
            raise EngineError("unknown_word", f"Unknown word: {name}", word=name)
        return tuple(self._names.get(name, (name,) if name in self.known else ()))

    def word(self, name):
        self.heard(name)
        return self.known.get(name)

    def within(self, start, end):
        """What each piece takes of a moment of the passage."""
        for part in self.parts:
            if max(start, part.left) < min(end, part.right):
                yield part, max(start, part.left), min(end, part.right)
