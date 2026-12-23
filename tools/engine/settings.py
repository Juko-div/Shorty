"""Kinds of settings. Each one checks a value, places its times on the clip and describes itself.

Three clocks exist. An instant counts from the clip, or follows a word. What was read in the source, such as
the position of a face, counts from the start of the passage and slides when the cut moves.
"""
import re
from collections.abc import Mapping
from math import isfinite
from numbers import Real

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
        kept = tuple(item for item in (self.kind.place(item, clock) for item in value) if item is not GONE)
        return GONE if value and not kept else kept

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

    def describe(self):
        return {**Kind.describe(self), "type": "passage_span"}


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
        return tuple((clock.slide(shot[0]), clock.slide(shot[1]), *shot[2:]) for shot in value)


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

    def __init__(self, start, duration, words=(), passage=None):
        self.start, self.duration = start, duration
        self.known = {word["id"]: word for word in words}
        self.moved = passage is not None and tuple(passage) != (start, duration)
        self.shift = passage[0] - start if self.moved else 0.0
        self.end = round(start + duration, 6)

    def word(self, name):
        """The word, or None when it is outside the cut."""
        if name not in self.known:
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
