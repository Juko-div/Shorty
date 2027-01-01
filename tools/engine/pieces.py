"""Take a passage out of a clip. Only the list of pieces changes: the decisions of the montage stay whole."""
from .errors import EngineError
from .reframing import seconds_of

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


def without(montage, start=None, end=None, pause=None):
    """The clip without a passage, as a Recut, then the moment of the join and what the author must know."""
    words, length = _words(montage), montage.duration
    if pause is not None:
        if start is not None or end is not None:
            raise _wrong("« pause » goes alone, without start or end")
        first, last = _silence(words, pause)
    elif start is None and end is None:
        raise _wrong("give « start », « end » or « pause »")
    else:
        first = 0.0 if start is None else _first(montage, words, start)
        last = length if end is None else _last(montage, words, end, length)
    first, last = _on_the_shots(montage, words, max(0.0, first), min(length, last))
    if last - first < SHORTEST:
        raise _wrong(f"nothing to remove between {first:.2f} and {last:.2f} s")
    if length - (last - first) < LEFT:
        raise _wrong(f"less than {LEFT:.0f} s of clip would stay")
    kept = [(left, right) for begin, finish in ((0.0, first), (last, length)) if finish - begin > 0.02
            for _, left, right in montage.parts_of(begin, finish)]
    broken = [word["text"] for word in words for edge in (first, last) if word["start"] + 0.04 < edge < word["end"] - 0.04]
    return montage.in_pieces(kept), first, [f"remove-passage: the cut falls inside « {text} »" for text in broken]


def _wrong(text):
    return EngineError("invalid_edit", f"remove-passage: {text}")


def _words(montage):
    """Words of the clip, on its own clock."""
    placed = montage.placed()
    return [{**word, "start": word["start"] - placed.start, "end": word["end"] - placed.start}
            for word in placed.words if word["end"] > placed.start and word["start"] < placed.start + placed.duration]


def _silence(words, name):
    rank = next((index for index, word in enumerate(words) if word["id"] == name), None)
    if rank is None or rank + 1 == len(words):
        raise EngineError("unknown_word", "remove-passage: no silence follows this word in the clip", word=str(name))
    return words[rank]["end"] + TAIL, words[rank + 1]["start"] - LEAD


def _first(montage, words, value):
    """Where the cut begins: right after the word said before the first one removed."""
    time = seconds_of(montage, value, 0.0)
    if not isinstance(value, dict) or "offset" in value:
        return time
    before = max((word["end"] for word in words if word["end"] <= time + 0.02), default=0.0)
    return min(time, before + TAIL) if before else 0.0


def _last(montage, words, value, length):
    """Where the clip goes on: right before the word that follows the last one removed."""
    time = seconds_of(montage, value, length)
    if not isinstance(value, dict) or "offset" in value:
        return time
    after = min((word["start"] for word in words if word["start"] >= time - 0.02), default=None)
    return length if after is None else max(time, after - LEAD)


def _on_the_shots(montage, words, first, last):
    """Follow a change of shot that is very close, when no word stands between: a bit of another shot would flash."""
    edges = [shot[side] for shot in getattr(montage.placed().nodes[0], "shots", ()) for side in ("start", "end")]

    def silent(start, end):
        return not any(word["start"] < end and word["end"] > start for word in words)

    before = max((edge for edge in edges if first - NEAR < edge < first and silent(edge, first)), default=first)
    after = min((edge for edge in edges if last < edge < last + NEAR and silent(last, edge)), default=last)
    return before, after
