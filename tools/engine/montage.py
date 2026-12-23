"""The only value that goes from decisions to rendering. Same montage and files, same clip.

A cut never erases a decision: times are placed on the clip when it is rendered. So a montage can be cut again,
wider or narrower, and going back gives exactly the first clip.
"""
import json
from dataclasses import dataclass, fields, replace
from math import isfinite
from numbers import Real
from typing import Any, NamedTuple, Optional

from .capabilities import freeze, place, read, thaw, words_of
from .errors import EngineError
from .graph import SOURCE_AUDIO_FILTER, Graph
from .settings import WORD, Clock, Flag, Kind, Number, Text

_TOLERANCE = 1e-6


class Recut(NamedTuple):
    montage: "Montage"
    lost: tuple  # What followed a word that the new cut leaves out: effect, word and text.


@dataclass(frozen=True)
class Montage:
    source: str
    start: float
    duration: float
    nodes: tuple                     # Framing first, then the effects in the order they are applied.
    captions: Optional[Any] = None   # Captions drawn picture by picture, in a second encoding.
    encoder: str = "auto"
    fps: Optional[float] = None      # Rate of the source, used to draw captions.
    output_fps: Optional[float] = None  # Rate of the clip, when it must be imposed.
    planned: bool = False            # Shots chosen one by one need more memory: fewer threads.
    words: tuple = ()                # Words heard in the passage and around it, timed in the source.
    language: Optional[str] = None
    known: Optional[tuple] = None    # Start and end, in the source, of what was analysed. A cut stays inside.
    passage: Optional[tuple] = None  # First start and duration, once the cut has moved.

    def __post_init__(self):
        if not all(_number(value) for value in (self.start, self.duration)) or self.duration <= 0:
            raise EngineError("invalid_cut", "Invalid montage bounds: expected a start and a positive duration in seconds")
        for name in ("nodes", "words", "known", "passage"):
            object.__setattr__(self, name, freeze(getattr(self, name)))
        for word in self.words:
            try:
                WORD.read(word)
            except ValueError as error:
                raise EngineError("invalid_montage", f"words: {error}") from None
        if len({word["id"] for word in self.words}) < len(self.words):
            raise EngineError("invalid_montage", "words: an id is used twice")
        if any(item.type == "captions.drawn" for item in self.nodes):
            raise EngineError("invalid_montage", "« captions.drawn » goes in `captions`, not in `nodes`")
        if self.captions and self.captions.type != "captions.drawn":
            raise EngineError("invalid_montage", f"« {self.captions.type} » goes in `nodes`, not in `captions`")
        self._placed()  # Refuse now a time that names an unknown word.

    @property
    def end(self):
        return round(self.start + self.duration, 6)

    @property
    def clock(self):
        return Clock(self.start, self.duration, self.words, self.passage)

    def _placed(self):
        clock = self.clock
        nodes = tuple(filter(None, (place(item, clock) for item in self.nodes)))
        return nodes, self.captions and place(self.captions, clock)

    def placed(self):
        """Same clip, with every time written in seconds of the clip."""
        nodes, captions = self._placed()
        return replace(self, nodes=nodes, captions=captions, passage=None)

    def recut(self, start, duration):
        """Move the cut. What follows a word stays on it, what follows an end of the clip stays there."""
        if not _number(start) or not _number(duration) or start < 0 or duration <= 0:
            raise EngineError("invalid_cut", "Expected a start and a positive duration in seconds")
        if self.known and (start < self.known[0] - _TOLERANCE or start + duration > self.known[1] + _TOLERANCE):
            raise EngineError(
                "not_analysed", f"The source was analysed from {self.known[0]:.3f} to {self.known[1]:.3f} s, "
                f"the cut goes from {start:.3f} to {start + duration:.3f} s", allowed=list(self.known))
        passage = self.passage or (self.start, self.duration)
        cut = replace(self, start=start, duration=duration, passage=None if passage == (start, duration) else passage)
        before, after, lost = self.clock, cut.clock, []
        for item in (*self.nodes, *([self.captions] if self.captions else [])):
            for word in dict.fromkeys(words_of(item)):
                if before.word(word) and not after.word(word):
                    lost.append(freeze({"effect": item.type, "word": word, "text": before.known[word]["text"]}))
        return Recut(cut, tuple(lost))

    def graph(self):
        """Write the FFmpeg graph. No file is opened and nothing is analysed."""
        graph = Graph(self.source, self.duration)
        graph.sound(f"[0:a]{SOURCE_AUDIO_FILTER}", "a_clean")
        for item in self._placed()[0]:
            item.compile(graph)
        return graph

    def to_json(self):
        return json.dumps({field.name: thaw(getattr(self, field.name)) for field in fields(self)},
                          ensure_ascii=False, indent=1)

    @classmethod
    def from_json(cls, text):
        try:
            data = json.loads(text)
        except ValueError as error:
            raise EngineError("invalid_montage", f"Invalid JSON: {error}") from None
        if not isinstance(data, dict):
            raise EngineError("invalid_montage", "A montage is a JSON object")
        allowed = [field.name for field in fields(cls)]
        wrong = [f"unknown field « {name} »" for name in data if name not in allowed]
        wrong += [f"« {name} » is missing" for name in MANDATORY if name not in data]
        wrong += [f"« {name} »: {error}" for name, error in _errors(data)]
        if wrong:
            raise EngineError("invalid_montage", "; ".join(wrong), allowed=allowed)
        data = {name: value for name, value in data.items() if value is not None}
        captions, nodes = data.pop("captions", None), tuple(read(item) for item in data["nodes"])
        if not nodes or not nodes[0].type.startswith("frame."):
            raise EngineError("invalid_montage", "`nodes` starts with a « frame.* » effect")
        return cls(**{**data, "nodes": nodes},
                   captions=read(captions) if captions else None)


def _number(value):
    return isinstance(value, Real) and not isinstance(value, bool) and isfinite(value)


class _List(Kind):
    name = "list"

    def read(self, value):
        if not isinstance(value, list):
            raise ValueError("expected a list")


class _Pair(_List):
    def read(self, value):
        if not isinstance(value, list) or len(value) != 2 or not all(map(_number, value)):
            raise ValueError("expected two numbers")


FIELDS = {
    "source": Text("Path of the video. Relative paths start from the folder where Shorty runs."),
    "start": Number(least=0, help="Where the clip starts, in seconds of the source."),
    "duration": Number(help="Length of the clip in seconds."),
    "nodes": _List("Effects, applied in this order. The usual order is: one « frame.* », « image.* », "
                   "« intro.* », « overlay.* », captions, « audio.bleep », « audio.money », « audio.loudness », "
                   "« audio.fades », « audio.accents ». Only the first is mandatory."),
    "captions": Kind("A « captions.drawn » effect, or null. The other effects, captions included, go in « nodes »."),
    "encoder": Text("auto, cpu, nvenc, qsv or amf."),
    "fps": Number(least=1, help="Pictures per second of the source, such as 23.976. Optional, used by drawn captions and by « intro.flash »."),
    "output_fps": Number(least=1, help="Rate to impose on the clip. Leave null."),
    "planned": Flag("true with « frame.shots »."),
    "words": _List("Words heard around the clip, in the order they are said. Needed by captions and by anchors. The ids are free, each one is used once."),
    "language": Text("Language of the words, such as en or fr."),
    "known": _Pair("Start and end, in seconds of the source, of what was analysed. A cut cannot leave it. Null when nothing was."),
    "passage": _Pair("Written when the cut moves. Leave null."),
}
MANDATORY = ("source", "start", "duration", "nodes")


def _errors(data):
    for name, kind in FIELDS.items():
        if name in data and (data[name] is not None or name in MANDATORY):
            try:
                kind.read(data[name])
            except ValueError as error:
                yield name, error
