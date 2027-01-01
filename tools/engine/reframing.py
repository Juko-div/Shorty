"""Change the framing of one passage. The rest of the clip stays exactly as it is."""
from dataclasses import replace

from .capabilities import node, thaw
from .capabilities.frame_shots import NEEDS
from .crops import position_at
from .errors import EngineError
from .settings import GONE, Instant

FRAMES = ("focus", "split", "areas", "wide", "auto")
SETTINGS = {"focus": ("x", "y", "zoom", "shape"), "split": ("x", "second_x"), "areas": ("top", "bottom"), "wide": (), "auto": ()}
NEAR = 0.3       # Seconds: a passage that ends this close to a change of shot ends on it.
SHORTEST = 0.2   # Seconds: less is a flash.


def reframe(montage, edit, camera):
    """Return the montage with one passage framed as asked, that passage in seconds of the clip, and what the author must know.

    `camera` knows the source: its `size`, and `choose(start, end)` for the shots that Shorty would take there, both
    in seconds of the source.
    """
    asked = {key: value for key, value in edit.items() if key not in ("start", "end")}
    if not asked:
        raise _wrong("say what changes in the passage")
    kind, old = asked.get("frame"), montage.nodes[0]
    if kind is not None and kind not in FRAMES:
        raise EngineError("invalid_edit", f"reframe: unknown frame, got {kind!r}", allowed=list(FRAMES))
    extra = [key for key in asked if key != "frame" and key not in (*SETTINGS[kind or "focus"], *(() if kind else ("move",)))]
    if extra:
        raise _wrong(f"{', '.join(extra)} does not go with {kind or 'the framing that is already there'}")
    if old.type == "frame.square":
        raise _wrong("the framing of a square clip cannot be changed by passage")

    start, end = (seconds_of(montage, edit.get(name), edge) for name, edge in (("start", 0.0), ("end", montage.duration)))
    if not -1e-6 <= start < end <= montage.duration + 0.01:
        raise EngineError("invalid_cut", f"reframe: the passage goes from {start:.2f} to {end:.2f} s, the clip lasts {montage.duration:.2f} s",
                          allowed=[0, montage.duration])
    shift = montage.start - (montage.passage or (montage.start,))[0]  # From the clip to what was seen in the passage.
    shots = thaw(old.shots) if old.type == "frame.shots" else []
    first, last = _on_the_cuts(start + shift, min(end, montage.duration) + shift, shots, shift, montage.duration + shift)
    if last - first < SHORTEST:
        raise _wrong(f"a passage lasts at least {SHORTEST} s")

    base = old.base if old.type == "frame.shots" else old
    inside = [{**shot, "start": max(first, shot["start"]), "end": min(last, shot["end"])}
              for shot in shots if shot["start"] < last - 1e-6 and shot["end"] > first + 1e-6]
    if kind == "auto":
        origin = montage.start - shift
        new = [] if base else _whole(camera.choose(origin + first, origin + last), first, last)
    elif kind:
        new = [{"start": first, "end": last, "frame": kind, **{key: value for key, value in asked.items() if key != "frame" and value is not None}}]
        _complete(new[0])
    else:
        if base and sum(shot["end"] - shot["start"] for shot in inside) < last - first - 1e-3:
            inside = _seen_as_shots(base, first, last, camera.size)
        effect = old if old.type == "frame.shots" else node("frame.shots", shots=[{"start": 0, "end": 1, "frame": "wide"}],
                                                            source_size=camera.size, base=base)
        new = [_changed(shot, asked, effect) for shot in inside]
    kept = [{**shot, "start": left, "end": right} for shot in shots
            for left, right in ((shot["start"], min(shot["end"], first)), (max(shot["start"], last), shot["end"])) if right - left > 1e-6]
    result = sorted((*kept, *new), key=lambda shot: shot["start"])
    if result:
        settings = {key: getattr(old, key) for key in old.kinds} if old.type == "frame.shots" else {
            "source_size": camera.size, "base": base, "fps": montage.fps or 30}
        frame = node("frame.shots", **{**settings, "shots": result})
    else:
        frame = base
    first, last = first - shift, last - shift
    moved = [f"reframe: the passage goes from {first:.2f} to {last:.2f} s, on the changes of shot"] \
        if abs(first - start) > 0.02 or abs(last - min(end, montage.duration)) > 0.02 else []
    return frame, (round(max(0.0, first), 3), round(last, 3)), moved


def reframe_pieces(montage, edit, camera):
    """The same, on a clip made of several pieces: each piece is a cut of its own, which shares the framing of the source."""
    start, end = (seconds_of(montage, edit.get(name), edge) for name, edge in (("start", 0.0), ("end", montage.duration)))
    if not -1e-6 <= start < end <= montage.duration + 0.01:
        raise EngineError("invalid_cut", f"reframe: the passage goes from {start:.2f} to {end:.2f} s, the clip lasts {montage.duration:.2f} s",
                          allowed=[0, montage.duration])
    seen, done, length = [], [], 0.0
    for left, right in montage.pieces:
        first, last = max(0.0, start - length), min(right - left, end - length)
        for begin, finish in _without(done, left + first, left + last):  # A passage heard twice is framed once.
            if finish - begin < SHORTEST:
                continue
            alone = replace(montage, start=left, duration=round(right - left, 6), pieces=None)
            frame, passage, _ = reframe(alone, {**edit, "start": begin - left, "end": finish - left}, camera)
            montage = replace(montage, nodes=(frame, *montage.nodes[1:]))
            seen.append((length + passage[0], length + passage[1]))
            done.append((left + passage[0], left + passage[1]))
        length += right - left
    if not seen:
        raise _wrong(f"a passage lasts at least {SHORTEST} s")
    found = round(seen[0][0], 3), round(seen[-1][1], 3)
    moved = abs(found[0] - start) > 0.02 or abs(found[1] - min(end, montage.duration)) > 0.02
    return montage.nodes[0], found, ([f"reframe: the passage goes from {found[0]:.2f} to {found[1]:.2f} s, on the changes of shot"] if moved else []) + _elsewhere(montage, done, start, end)


def _without(done, start, end):
    """Parts of [start, end] that are not in `done`."""
    for left, right in sorted(done):
        if left < end and right > start:
            if start < left:
                yield start, left
            start = max(start, right)
    if start < end:
        yield start, end


def _elsewhere(montage, done, start, end):
    """The framing belongs to the source: say where else the same passage plays."""
    length, found = 0.0, []
    for left, right in montage.pieces:
        for first, last in done:
            begin, finish = length + max(left, first) - left, length + min(right, last) - left
            if finish - begin > SHORTEST and (finish < start + SHORTEST or begin > end - SHORTEST):
                found.append(f"reframe: the same passage also plays at {begin:.1f} s, its framing changed there too")
        length += right - left
    return found


def _wrong(text):
    return EngineError("invalid_edit", f"reframe: {text}")


def seconds_of(montage, value, edge):
    """A moment of the clip, given in seconds or by a word."""
    if value is None:
        return edge
    if isinstance(value, dict) and "word" in value and "edge" not in value:
        value = {**value, "edge": "end" if edge else "start"}
    if isinstance(value, dict) and str(value.get("word")).partition("~")[0] not in {word["id"] for word in montage.words}:
        raise EngineError("unknown_word", "No word has this id. « show » lists them", word=value.get("word"))
    try:
        found = montage.clock.instant(Instant().read(value))
    except ValueError as error:
        raise _wrong(str(error)) from None
    if found is GONE:
        raise EngineError("unknown_word", "This word is not in the clip", word=value["word"])
    return found


def _on_the_cuts(first, last, shots, start, end):
    """Follow the changes of shot that are already there, so that no shot of a few pictures is left between two."""
    limits = [start, end, *(shot[edge] for shot in shots for edge in ("start", "end"))]

    def nearest(time):
        limit = min(limits, key=lambda limit: abs(limit - time))
        return limit if abs(limit - time) <= NEAR else time

    near = nearest(first), nearest(last)
    return near if near[1] - near[0] >= SHORTEST else (first, last)


def _whole(shots, first, last):
    """The shots chosen by Shorty, made to cover exactly the passage. Their times count from its start."""
    placed = [{**shot, "start": shot["start"] + first, "end": shot["end"] + first,
               **({"track": [[time + first, x] for time, x in shot["track"]]} if shot.get("track") else {})} for shot in shots]
    placed[0]["start"], placed[-1]["end"] = first, last
    return placed


def _complete(shot):
    missing = [name for name in NEEDS[shot["frame"]] if name not in shot]
    if missing:
        raise _wrong(f"{shot['frame']} needs {', '.join(missing)}")


def _seen_as_shots(base, first, last, size):
    """What the framing of the clip shows in the passage, written as shots of one person."""
    whole = {"start": first, "end": last, "frame": "focus", "x": 0.5}
    if base.type == "frame.vertical":
        return [whole]
    if base.type != "frame.crop" or base.bars or base.size != (1080, 1920):
        raise _wrong("this framing has no person to move. Give a frame: focus with x, split, areas or wide")

    def centre(time):
        return round((position_at(base.x, time) + base.width / 2) / size[0], 5)

    if not isinstance(base.x, tuple):
        return [{**whole, "x": centre(first)}]
    pieces = [(max(first, shot[0]), min(last, shot[1])) for shot in base.x if shot[0] < last and shot[1] > first] or [(first, last)]
    pieces[0], pieces[-1] = (first, pieces[0][1]), (pieces[-1][0], last)
    found = []
    for left, right in pieces:
        shot = {**whole, "start": left, "end": right, "x": centre(left)}
        if abs(centre(right - 1e-4) - shot["x"]) > 1e-4:
            shot["track"] = [[left, shot["x"]], [right, centre(right - 1e-4)]]
        found.append(shot)
    return found


def _changed(shot, asked, effect):
    """One shot with only what was asked changed."""
    if shot["frame"] != "focus":
        if "x" not in asked:
            raise _wrong(f"the passage holds a « {shot['frame']} » from {shot['start']:.2f} to {shot['end']:.2f} s, which has no "
                         "person to move. Give x, or another frame")
        shot = {"start": shot["start"], "end": shot["end"], "frame": "focus", "x": 0.5}
    shot = dict(shot)
    for name in ("x", "y", "zoom", "shape"):
        if name in asked:
            shot.pop(name, None)
            if asked[name] is not None:
                shot[name] = asked[name]
    if "x" in asked:
        shot.pop("track", None)
        _complete(shot)
    if "move" in asked:
        _moved(shot, asked["move"], effect)
    return shot


def _moved(shot, move, effect):
    """Slide from what is really shown: near an edge of the source, the centre asked is not the centre seen."""
    if not isinstance(move, (int, float)) or isinstance(move, bool) or not -1 <= move <= 1:
        raise _wrong("move is a part of the width of the source, from -1 to 1. Positive goes to the right")
    checked = node("frame.shots", shots=[shot], source_size=effect.source_size, size=effect.size, base=effect.base)
    half = checked.shown(checked.shots[0], shot["start"])[0][2] / effect.source_size[0] / 2

    def slid(x):
        return round(max(half, min(1 - half, max(half, min(1 - half, x)) + move)), 5)

    shot["x"] = slid(shot["x"])
    if shot.get("track"):
        shot["track"] = [[time, slid(x)] for time, x in shot["track"]]
