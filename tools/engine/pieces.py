"""Take out, copy or move a passage of a clip. Only the list of pieces changes: the decisions of the montage stay whole."""
from typing import NamedTuple, Optional

from .errors import EngineError
from .reframing import seconds_of
from .settings import finite

TAIL, LEAD = 0.18, 0.12   # Silence kept after a word and before the next one: a natural breath.
SHORTEST = 0.1            # Seconds: removing less is not seen, it only makes the picture jump.
LEFT = 1.0                # Seconds that a clip keeps at least.
NEAR = 0.35               # Seconds: a bit of shot shorter than this beside a join would be a flash.
PAUSE = 0.8               # Seconds without a word that are worth a look.


def pauses(montage):
    """Silences of a clip, in seconds of the clip. Each one is named by the word before it. They are not faults."""
    words = _words(montage)
    return [{"after": word["id"], "at": round(word["end"], 2), "seconds": round(following["start"] - word["end"], 2)}
            for word, following in zip(words, words[1:]) if following["start"] - word["end"] >= PAUSE]


class Change(NamedTuple):
    """What a correction asks, in seconds of the clip before it."""
    gone: Optional[tuple] = None  # Passage taken out.
    at: Optional[float] = None    # Where something goes.
    parts: tuple = ()             # What goes there, in seconds of the source.


def change(montage, action, asked):
    """Read a « remove-passage » or a « place-passage »."""
    words, asked = _words(montage), dict(asked)
    if action == "remove-passage":
        return Change(gone=_removed(montage, words, **asked))
    at, source, move = _moment(montage, words, asked.pop("at")), asked.pop("source", None), asked.pop("move", False)
    if not isinstance(move, bool):
        raise _wrong("« move » is true or false")
    if source is not None:
        if asked or move:
            raise _wrong("« source » goes alone, without start, end or move")
        if not isinstance(source, (list, tuple)) or len(source) != 2 or not all(map(finite, source)) or not 0 <= source[0] <= source[1] - SHORTEST:
            raise _wrong("« source » is a start and an end, in seconds of the source")
        return Change(at=at, parts=(tuple(source),))
    if not asked:
        raise _wrong("give « start » and « end », « shot » or « source »")
    first, last = _copied(montage, words, **asked)
    return Change(_removed(montage, words, **asked) if move else None, at, tuple((left, right) for _, left, right in montage.parts_of(first, last)))


def assembled(montage, changes):
    """Parts of the source that the clip plays after these changes, all timed on the clip before them."""
    length, gone = montage.duration, [item.gone for item in changes if item.gone]
    edges = sorted({0.0, length, *(edge for span in gone for edge in span), *(item.at for item in changes if item.at is not None)})
    parts = []
    for left, right in zip(edges, [*edges[1:], length]):
        parts += [part for item in changes if item.at == left for part in item.parts]
        if right - left > 0.02 and not any(start <= left and right <= end for start, end in gone):
            parts += [(first, last) for _, first, last in montage.parts_of(left, right)]
    found = []
    for start, end in parts:
        if found and abs(found[-1][1] - start) < 0.002:  # They follow each other in the source: no join.
            start = found.pop()[0]
        found.append((start, end))
    if sum(end - start for start, end in found) < LEFT:
        raise _wrong(f"less than {LEFT:.0f} s of clip would stay")
    return found


def _removed(montage, words, start=None, end=None, pause=None):
    if pause is not None:
        if start is not None or end is not None:
            raise _wrong("« pause » goes alone, without start or end")
        first, last = _silence(words, pause)
    elif start is None and end is None:
        raise _wrong("give « start », « end » or « pause »")
    else:
        first = 0.0 if start is None else _first(montage, words, start)
        last = montage.duration if end is None else _last(montage, words, end, montage.duration)
    first, last = _on_the_shots(montage, words, max(0.0, first), min(montage.duration, last))
    return _long_enough(first, last)


def _copied(montage, words, start=None, end=None):
    """A passage to play elsewhere, with a breath on each side when it is given by its words."""
    length = montage.duration
    first, last = seconds_of(montage, start, 0.0), seconds_of(montage, end, length)
    if isinstance(start, dict) and "offset" not in start:
        first = max([0.0, first - LEAD, *(word["end"] for word in words if word["end"] <= first + 0.02)])
    if isinstance(end, dict) and "offset" not in end:
        last = min([length, last + TAIL, *(word["start"] for word in words if word["start"] >= last - 0.02)])
    first, last = max(0.0, first), min(length, last)
    edges, silent = _shots(montage), _silent(words)
    first = min((edge for edge in edges if first < edge < first + NEAR and edge < last and silent(first, edge)), default=first)
    last = max((edge for edge in edges if last - NEAR < edge < last and edge > first and silent(edge, last)), default=last)
    return _long_enough(first, last)


def _long_enough(first, last):
    if last - first < SHORTEST:
        raise _wrong(f"no passage between {first:.2f} and {last:.2f} s")
    return first, last


def _moment(montage, words, at):
    """Where a passage goes. Before a word, it leaves the one said just before whole."""
    if at == "end":
        return montage.duration
    if at is None:
        raise _wrong("« at » is a moment of the clip")
    time = seconds_of(montage, at, 0.0)
    if isinstance(at, dict) and "offset" not in at:
        time = max([0.0, time - LEAD, *(word["end"] for word in words if word["end"] <= time + 0.02)])
    if not 0 <= time <= montage.duration:
        raise _wrong(f"« at » goes from 0 to {montage.duration:.2f} s")
    near = [edge for edge in _shots(montage) if abs(edge - time) < NEAR and _silent(words)(min(edge, time), max(edge, time))]
    return min((*near, time), key=lambda edge: (edge == time, abs(edge - time)))


def _wrong(text):
    return EngineError("invalid_edit", text)


def _words(montage):
    """Words of the clip, on its own clock."""
    placed = montage.placed()
    return [{**word, "start": word["start"] - placed.start, "end": word["end"] - placed.start}
            for word in placed.words if word["end"] > placed.start and word["start"] < placed.start + placed.duration]


def _silence(words, name):
    rank = next((index for index, word in enumerate(words) if word["id"] == name), None)
    if rank is None or rank + 1 == len(words):
        raise EngineError("unknown_word", "No silence follows this word in the clip", word=str(name))
    return words[rank]["end"] + TAIL, words[rank + 1]["start"] - LEAD


def _first(montage, words, value):
    """Where the cut begins: right after the word said before the first one removed."""
    time = seconds_of(montage, value, 0.0)
    if not isinstance(value, dict) or "offset" in value:
        return time
    before = max((word["end"] for word in words if word["end"] <= time + 0.02), default=0.0)
    return max([min(time, before + TAIL) if before else 0.0, *(join for join in montage.joins if join <= time)])


def _last(montage, words, value, length):
    """Where the clip goes on: right before the word that follows the last one removed."""
    time = seconds_of(montage, value, length)
    if not isinstance(value, dict) or "offset" in value:
        return time
    after = min((word["start"] for word in words if word["start"] >= time - 0.02), default=None)
    return min([length if after is None else max(time, after - LEAD), *(join for join in montage.joins if join >= time)])


def _on_the_shots(montage, words, first, last):
    """Follow a change of shot that is very close, when no word stands between: a bit of another shot would flash."""
    edges, silent = _shots(montage), _silent(words)
    before = max((edge for edge in edges if first - NEAR < edge < first and silent(edge, first)), default=first)
    after = min((edge for edge in edges if last < edge < last + NEAR and silent(last, edge)), default=last)
    return before, after


def _shots(montage):
    """Changes of shot, in seconds of the clip."""
    return [shot[side] for shot in getattr(montage.placed().nodes[0], "shots", ()) for side in ("start", "end")]


def _silent(words):
    return lambda start, end: not any(word["start"] < end and word["end"] > start for word in words)
