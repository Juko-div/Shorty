"""The only value that goes from decisions to rendering. Same montage and files, same clip.

A cut never erases a decision: times are placed on the clip when it is rendered. So a montage can be cut again,
wider or narrower, and going back gives exactly the first clip.
"""
import json
from dataclasses import dataclass, fields, replace
from itertools import accumulate
from typing import NamedTuple, Optional

from .capabilities import freeze, place, read, thaw, words_of
from .errors import EngineError
from .graph import SOURCE_AUDIO_FILTER, Graph
from .settings import WORD, Clock, Flag, Kind, Number, PiecesClock, Several, Text, finite

_TOLERANCE = 1e-6
RETIRED = ("captions.written", "captions.drawn")  # Effects of older clips.


NEAR = 5.0  # Seconds: a moment further than this from any word does not follow one.


def _rate(fps):
    """The exact rate behind a rounded one: 23.98 is 24000/1001. Far in a source, the difference makes several pictures."""
    exact = round(fps or 0) * 1000 / 1001
    return exact if fps and abs(exact - fps) < 0.006 else fps


class Recut(NamedTuple):
    montage: "Montage"
    lost: tuple  # What followed a word that the new cut leaves out: effect, word and text.


@dataclass(frozen=True)
class Montage:
    source: str
    start: float
    duration: float
    nodes: tuple                     # Framing first, then the effects in the order they are applied.
    encoder: str = "auto"
    fps: Optional[float] = None      # Rate of the source.
    output_fps: Optional[float] = None  # Rate of the clip, when it must be imposed.
    planned: bool = False            # Shots chosen one by one need more memory: fewer threads.
    words: tuple = ()                # Words heard in the passage and around it, timed in the source.
    language: Optional[str] = None
    known: Optional[tuple] = None    # Start and end, in the source, of what was analysed. A cut stays inside.
    passage: Optional[tuple] = None  # First start and duration, once the cut has moved.
    pieces: Optional[tuple] = None   # Parts of the source, in the order they play, when the clip is not one block.
    apart: Optional[tuple] = None    # Other parts of the source that were analysed, away from `known`.

    def __post_init__(self):
        if not all(finite(value) for value in (self.start, self.duration)) or self.duration <= 0:
            raise EngineError("invalid_cut", "Invalid montage bounds: expected a start and a positive duration in seconds")
        for name in ("nodes", "words", "known", "passage", "pieces", "apart"):
            object.__setattr__(self, name, freeze(getattr(self, name)))
        for word in self.words:
            try:
                WORD.read(word)
            except ValueError as error:
                raise EngineError("invalid_montage", f"words: {error}") from None
        if len({word["id"] for word in self.words}) < len(self.words):
            raise EngineError("invalid_montage", "words: an id is used twice")
        if self.pieces is not None:
            self._check_pieces()
        self._placed()  # Refuse now a time that names an unknown word.

    @property
    def end(self):
        """Where the clip stops, on the same clock as `start`: in the source, or in the clip once it is placed."""
        return self.pieces[-1][1] if self.pieces and self.passage else round(self.start + self.duration, 6)

    def _check_pieces(self):
        pieces = self.pieces
        if not isinstance(pieces, tuple) or not pieces or any(
                not isinstance(piece, tuple) or len(piece) != 2 or not all(map(finite, piece)) or not 0 <= piece[0] < piece[1] for piece in pieces):
            raise EngineError("invalid_cut", "pieces: expected a list of [start, end], in seconds of the source")
        if abs(self.duration - sum(end - start for start, end in pieces)) > 0.001:
            raise EngineError("invalid_cut", "pieces: their lengths do not add up to the duration of the clip")
        fixed = [item.type for item in self.nodes if item.type in ("audio.replace", "captions.ass", "captions.difference")]
        if self.passage and fixed:  # Made for one cut, in one block.
            raise EngineError("invalid_cut", f"{', '.join(fixed)} comes from a file made for the whole clip: it cannot be cut in pieces")

    @property
    def clock(self):
        if self.pieces and self.passage:
            return PiecesClock(self.pieces, self.words, self.passage[0])
        return Clock(self.start, self.duration, self.words, self.passage)

    def _placed(self):
        clock = self.clock
        return tuple(filter(None, (place(item, clock) for item in self.nodes)))

    def placed(self):
        """Same clip, with every time written in seconds of the clip."""
        if self.pieces and self.passage:
            clock = self.clock
            return replace(self, start=0.0, nodes=self._placed(), words=tuple(clock.words), passage=None)
        return replace(self, nodes=self._placed(), passage=None)

    @property
    def joins(self):
        """Moments of the clip where a piece gives way to the next one."""
        lengths = accumulate(end - start for start, end in self.pieces or ())
        return tuple(round(length, 6) for length in lengths)[:-1]

    def source_time(self, time):
        """Where a moment of the clip is in the source."""
        for start, end in self.pieces or ():
            if time < end - start:
                return start + time
            time -= end - start
        return self.pieces[-1][1] + time if self.pieces else self.start + time

    def parts_of(self, start, end):
        """What a moment of the clip takes in each piece: where it begins in the clip, then its limits in the source."""
        found, length = [], 0.0
        for left, right in self.pieces or ((self.start, self.end),):
            first, last = max(start, length), min(end, length + right - left)
            if last - first > _TOLERANCE:
                found.append((first, left + first - length, left + last - length))
            length += right - left
        return found

    @property
    def seen(self):
        """Every part of the source that was analysed."""
        return tuple(sorted((self.known, *(self.apart or ())))) if self.known else ()

    def covers(self, start, end, margin=_TOLERANCE):
        """Whether this part of the source was analysed."""
        return not self.known or any(left - margin <= start and end <= right + margin for left, right in self.seen)

    def in_pieces(self, pieces):
        """Same decisions, on other parts of the source. They play in the order given, and one can come back."""
        pieces = [(float(start), float(end)) for start, end in pieces]
        if rate := _rate(self.fps):  # Whole pictures, so that the sound never slides away from them.
            pieces = [(start if start in (self.start, self.known and self.known[0]) else round(start * rate) / rate, end) for start, end in pieces]
            pieces = [(start, start + max(1, round((end - start) * rate)) / rate) for start, end in pieces[:-1]] + pieces[-1:]
        pieces = tuple((round(start, 6), round(end, 6)) for start, end in pieces)
        if not all(self.covers(*piece, margin=0.05) for piece in pieces):
            raise EngineError("not_analysed", "The source was analysed " + ", ".join(f"from {start:.3f} to {end:.3f} s" for start, end in self.seen),
                              allowed=list(self.known))
        before, self = self, replace(self, nodes=self._anchored())
        passage = self.passage or (self.start, self.duration)
        if len(pieces) == 1:
            start, duration = pieces[0][0], round(pieces[0][1] - pieces[0][0], 6)
            cut = replace(self, start=start, duration=duration, pieces=None, passage=None if passage == (start, duration) else passage)
        else:
            cut = replace(self, start=pieces[0][0], duration=round(sum(end - start for start, end in pieces), 6), pieces=pieces, passage=passage)
        return Recut(cut, before._lost(cut))

    def _anchored(self):
        """Effects whose lists of moments follow the words, so that they stay on what they were put on."""
        placed = self.placed()
        words = [(word["start"] - placed.start, word["id"].partition("~")[0]) for word in placed.words
                 if word["end"] > placed.start and word["start"] < placed.start + placed.duration]

        def hold(seconds):
            start, name = min(words, key=lambda word: abs(word[0] - seconds), default=(None, None))
            if name is None or abs(start - seconds) > NEAR:
                return seconds
            return {"word": name, "offset": round(seconds - start, 6)}

        return tuple(replace(item, **{name: kind.anchor(getattr(item, name), hold) for name, kind in item.kinds.items()
                                      if isinstance(kind, Several) and getattr(item, name)}) for item in self.nodes)

    def _lost(self, cut):
        """What followed a word that the other cut leaves out."""
        before, after, lost = self.clock, cut.clock, []
        for item in self.nodes:
            for word in dict.fromkeys(words_of(item)):
                if (found := before.word(word)) and not after.word(word):
                    lost.append(freeze({"effect": item.type, "word": word, "text": found["text"]}))
        return tuple(lost)

    def recut(self, start, duration):
        """Move the cut. What follows a word stays on it, what follows an end of the clip stays there."""
        if not finite(start) or not finite(duration) or start < 0 or duration <= 0:
            raise EngineError("invalid_cut", "Expected a start and a positive duration in seconds")
        if not self.covers(start, start + duration):
            raise EngineError(
                "not_analysed", f"The source was analysed from {self.known[0]:.3f} to {self.known[1]:.3f} s, "
                f"the cut goes from {start:.3f} to {start + duration:.3f} s", allowed=list(self.known))
        passage = self.passage or (self.start, self.duration)
        cut = replace(self, start=start, duration=duration, passage=None if passage == (start, duration) else passage)
        return Recut(cut, self._lost(cut))

    def graph(self):
        """Write the FFmpeg graph. No file is opened and nothing is analysed."""
        graph = Graph(self.source, self.duration, self.pieces or ())
        if not self.pieces:
            graph.sound(f"[0:a]{SOURCE_AUDIO_FILTER}", "a_clean")
        for item in self._placed():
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
        nodes = data["nodes"] if isinstance(data.get("nodes"), list) else ()
        if data.pop("captions", None) or any(isinstance(item, dict) and item.get("type") in RETIRED for item in nodes):
            raise EngineError("retired_captions", "The captions of this clip have a style that Shorty no longer has. Render it again")
        allowed = [field.name for field in fields(cls)]
        wrong = [f"unknown field « {name} »" for name in data if name not in allowed]
        wrong += [f"« {name} » is missing" for name in MANDATORY if name not in data]
        wrong += [f"« {name} »: {error}" for name, error in _errors(data)]
        if wrong:
            raise EngineError("invalid_montage", "; ".join(wrong), allowed=allowed)
        data = {name: value for name, value in data.items() if value is not None}
        nodes = tuple(read(item) for item in data["nodes"])
        if not nodes or not nodes[0].type.startswith("frame."):
            raise EngineError("invalid_montage", "`nodes` starts with a « frame.* » effect")
        return cls(**{**data, "nodes": nodes})


class _List(Kind):
    name = "list"

    def read(self, value):
        if not isinstance(value, list):
            raise ValueError("expected a list")


class _Pair(_List):
    def read(self, value):
        if not isinstance(value, list) or len(value) != 2 or not all(map(finite, value)):
            raise ValueError("expected two numbers")


FIELDS = {
    "source": Text("Path of the video. Relative paths start from the folder where Shorty runs."),
    "start": Number(least=0, help="Where the clip starts, in seconds of the source."),
    "duration": Number(help="Length of the clip in seconds."),
    "nodes": _List("Effects, applied in this order. The usual order is: one « frame.* », « image.* », "
                   "« intro.* », « overlay.* », captions, « audio.replace », « audio.bleep », « audio.money », « audio.loudness », "
                   "« audio.fades », « audio.accents ». Only the first is mandatory."),
    "encoder": Text("auto, cpu, nvenc, qsv or amf."),
    "fps": Number(least=1, help="Pictures per second of the source, such as 23.976. Optional, used by « intro.flash »."),
    "output_fps": Number(least=1, help="Rate to impose on the clip. Leave null."),
    "planned": Flag("true with « frame.shots »."),
    "words": _List("Words heard around the clip, in the order they are said. Needed by captions and by anchors. The ids are free, each one is used once."),
    "language": Text("Language of the words, such as en or fr."),
    "known": _Pair("Start and end, in seconds of the source, of what was analysed. A cut cannot leave it. Null when nothing was."),
    "passage": _Pair("Written when the cut moves. Leave null."),
    "pieces": _List("[start, end] parts of the source, in the order they play, when the clip is not one block. Written by « remove-passage » and « place-passage ». Leave null."),
    "apart": _List("[start, end] parts of the source that were analysed away from « known ». Written with « pieces ». Leave null."),
}
MANDATORY = ("source", "start", "duration", "nodes")


def _errors(data):
    for name, kind in FIELDS.items():
        if name in data and (data[name] is not None or name in MANDATORY):
            try:
                kind.read(data[name])
            except ValueError as error:
                yield name, error
