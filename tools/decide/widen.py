"""Lengthen a clip past what was analysed. Only the added piece is analysed, what was chosen before stays."""
import json
from dataclasses import replace
from pathlib import Path

from tools.decide import framing, sound
from tools.decide.words import MARGIN, heard
from tools.engine.capabilities import freeze, node, thaw
from tools.engine.corrections import add
from tools.engine.errors import EngineError
from tools.ffmpeg import get_video_metadata
from tools.manifest import get_cached_file_digest

SHOWN = ("start", "end", "frame", "x", "second_x", "seam", "track", "y", "zoom", "shape", "top", "bottom")
FAR = 60.0      # Seconds: further than this, what is said between the clip and an added part is not read.
SHORTEST = 1.0  # Seconds that the detectors need.
NEAR = 0.5      # Seconds: a shot that stops this close to a limit stops on it.
WHOLE = ("frame.stream", "frame.blur", "frame.vertical", "frame.window")  # Decided once for the whole source.


def widen(montage, start, end, choices):
    """Return the montage ready for the longer cut, the choices to keep with it, and what the author must know."""
    size = get_video_metadata(montage.source)
    if not 0 <= start < end or end > size["duration"] + 0.01:
        raise EngineError("invalid_cut", f"The source lasts {size['duration']:.3f} s, the cut goes from {start:.3f} "
                          f"to {end:.3f} s", allowed=[0, size["duration"]])
    if any(item.type == "audio.replace" for item in montage.nodes):
        raise EngineError("not_analysed", "The sound of this clip comes from another file, made for this cut. It cannot be lengthened",
                          allowed=list(montage.known))
    end, warnings = min(end, size["duration"]), []
    transcript = _transcript(choices)
    montage, choices = _more_words(montage, start, end, choices, transcript)
    for piece in _never_seen(montage.seen, start, end):
        print(f"[Shorty] Analyse du morceau ajouté : {piece[0]:.2f} s -> {piece[1]:.2f} s")
        montage = _framed(montage, piece, choices, size, warnings)
        montage = _hidden(montage, piece, choices)
        montage = _with_seen(montage, piece)
    return montage, choices, warnings


def _never_seen(seen, start, end):
    """Parts of [start, end] that no range of `seen` holds."""
    found = []
    for left, right in seen:
        if start < min(left, end):
            found.append((start, min(left, end)))
        start = max(start, right)
    return [*found, (start, end)] if start < end else found


def _with_seen(montage, piece):
    """Add a part to what was analysed. Parts that touch become one, and « known » is the one of the first cut."""
    ranges = []
    for left, right in sorted((*montage.seen, piece)):
        if ranges and left <= ranges[-1][1] + 1e-6:
            ranges[-1] = (ranges[-1][0], max(ranges[-1][1], right))
        else:
            ranges.append((left, right))
    known = next(item for item in ranges if item[0] <= montage.known[0] and montage.known[1] <= item[1])
    return replace(montage, known=known, apart=tuple(item for item in ranges if item != known) or None)


def _transcript(choices):
    """Path of the transcript, when it is still the same."""
    saved = choices.get("transcript")
    path = Path(saved["path"]) if saved else None
    return path if path and path.is_file() and get_cached_file_digest(path) == saved["sha256"] else None


def _origin(montage):
    """Start of the passage, from which what was seen is timed."""
    return (montage.passage or (montage.start,))[0]


def _more_words(montage, start, end, choices, transcript):
    if "heard" not in choices:  # No effect of this clip listens to the words.
        return montage, choices
    first, last = choices["heard"]
    apart = not montage.covers(start, end) and (end < first - FAR or start > last + FAR)  # Too far to listen to all that is said between.
    if any(left - 0.001 <= start and end <= right + 0.001 for left, right in (choices["heard"], *choices.get("heard_apart", ()))):
        added = ()
    elif transcript is None:
        raise EngineError("not_analysed", "The words of the added part are unknown: the transcript was moved or changed: "
                          f"{choices['transcript']['path']}", allowed=[max(0.0, first), last])
    else:
        # Everything up to the cut, so that no part of the analysed passage is left without its words.
        around = heard(transcript, *((start, end) if apart else (min(start, montage.known[0]), max(end, montage.known[1]))))[0]
        limits = (min(word["start"] for word in montage.words), max(word["end"] for word in montage.words)) \
            if montage.words else (start, start)
        ids = {word["id"] for word in montage.words}
        added = tuple(word for word in around if word["id"] not in ids
                      and (apart or montage.apart or word["start"] < limits[0] or word["end"] > limits[1] or not ids))
        choices = {**choices, "heard_apart": [*choices.get("heard_apart", ()), [start - MARGIN, end + MARGIN]]} if apart else {
            **choices, "heard": [min(first, start - MARGIN), max(last, end + MARGIN)]}
    words = tuple(sorted((*montage.words, *freeze(added)), key=lambda word: int(word["id"][1:])))
    montage = replace(montage, words=words)
    return (_more_sounds(montage, added, start, end, choices) if added else montage), choices


def _more_sounds(montage, added, start, end, choices):
    """Mute and underline the new words like the others. An effect that was removed does not come back."""
    def underlined(words):
        found = sound.voice(words, montage.language, start, end, end - start, bleep=choices["bleep"],
                            bleep_sound=choices["bleep_sound"], money_sfx=choices["money_sfx"], loudnorm=False)
        return {item.type: item for item in found}

    already, nodes = underlined([word for word in montage.words if word not in added]), list(montage.nodes)
    found = underlined(added)
    for name, setting in (("audio.bleep", "words"), ("audio.money", "times")):
        if name not in found:
            continue
        index = next((i for i, item in enumerate(nodes) if item.type == name), None)
        if index is not None:
            nodes[index] = replace(nodes[index], **{setting: (*getattr(nodes[index], setting), *getattr(found[name], setting))})
        elif name not in already:
            nodes = list(add(nodes, found[name]))
    return replace(montage, nodes=tuple(nodes))


def _hidden(montage, piece, choices):
    """Hide the captions where the source shows its own in the added piece."""
    if not choices.get("source_captions"):
        return montage
    from tools.subtitles_detector import detect_caption_intervals

    looked = _long_enough(piece, get_video_metadata(montage.source)["duration"])
    spans = _inside([(looked[0] + left, looked[0] + right) for left, right in
                     detect_caption_intervals(montage.source, *looked)], piece)
    spans = tuple((left - _origin(montage), right - _origin(montage)) for left, right in spans)

    def more(item):
        return replace(item, hidden=tuple(sorted((*item.hidden, *spans)))) if spans and hasattr(item, "hidden") else item

    return replace(montage, nodes=tuple(map(more, montage.nodes)))


def _long_enough(piece, duration):
    missing = max(0.0, SHORTEST - (piece[1] - piece[0]))
    start = max(0.0, piece[0] - missing / 2)
    return start, min(duration, max(piece[1], start + SHORTEST))


def _inside(spans, piece):
    return [(max(left, piece[0]), min(right, piece[1])) for left, right in spans if min(right, piece[1]) > max(left, piece[0])]


def _framed(montage, piece, choices, size, warnings):
    """Frame the added piece, then put it beside the framing that was already chosen."""
    old, dimensions = montage.nodes[0], (size["width"], size["height"])
    if old.type != "frame.shots":
        if framing.format_of(choices["mode"]) is None or old.type in WHOLE:  # It holds wherever the cut goes.
            if old.type == "frame.window":
                warnings.append("The window keeps the place that it has at the end of the clip. Move it with « reframe » or « set-effect ».")
            return montage
        if getattr(old, "size", None) not in (None, (1080, 1920)) and old.type != "frame.split" and old.type != "frame.solo_duo":
            warnings.append("The added part suits another framing than the clip. The framing of the clip was kept.")
            return montage
        old = node("frame.shots", shots=[{"start": 0, "end": 1, "frame": "wide"}], source_size=dimensions, fps=montage.fps or 30, base=old)
        return _more_shots(montage, old, (), piece, choices, dimensions)
    if old.base and old.base.type in (*WHOLE, "frame.shots"):
        return montage
    return _more_shots(montage, old, thaw(old.shots), piece, choices, dimensions)


def _more_shots(montage, old, chosen, piece, choices, size):
    """Shots of the added piece, chosen like those of any clip. `chosen` are those of the clip, laid over « old.base » when it has one."""
    looked, origin = _long_enough(piece, get_video_metadata(montage.source)["duration"]), _origin(montage)
    camera = framing.Camera(montage.source, size, choices["mode"], choices["duo_mode"])
    if choices.get("framing_focus") == "scene" or camera.whole:
        if old.base and choices.get("framing_focus") != "scene":  # A vertical source is already shown whole.
            return montage
        found = [{"start": 0.0, "end": looked[1] - looked[0], "frame": "wide"}]
    else:
        found = camera.choose(*looked)
    shift, shots = looked[0] - origin, []
    for item in found:
        shot = {key: value for key, value in item.items() if key in SHOWN}
        left, right = max(piece[0] - origin, item["start"] + shift), min(piece[1] - origin, item["end"] + shift)
        if left < right:
            if "track" in shot:
                shot["track"] = [(time + shift, x) for time, x in shot["track"]]
            shots.append({**shot, "start": left, "end": right})
    # The shots follow each other without a hole, up to those that were already there.
    touched = [any(abs(seen[1 - side] - piece[side]) < 1e-6 for seen in montage.seen) for side in (0, 1)]
    for side, edge, other, touching in ((0, "start", "end", 0), (1, "end", "start", -1)):
        limit = piece[side] - origin
        near = [shot for shot in chosen if (shot[other] < limit + NEAR if side == 0 else shot[other] > limit - NEAR)] if touched[side] else []
        beside = (min if side else max)(near, key=lambda shot: shot[other], default=None)
        # The camera shot goes on past the old limit of the clip: a wide view or two chosen areas do not turn into a close-up in the middle of it.
        if beside and beside["frame"] in ("wide", "areas") and abs(beside[other] - limit) < 0.01:
            shots[touching] = {**thaw(beside), "start": shots[touching]["start"], "end": shots[touching]["end"]}
        # Where the clip has no shot, its base framing shows: that part was chosen too.
        shots[touching][edge] = beside[other] if beside and not old.base else limit
    every = sorted((*chosen, *shots), key=lambda shot: shot["start"])
    framed = node("frame.shots", **{**{key: getattr(old, key) for key in old.kinds}, "shots": every})
    return replace(montage, nodes=(framed, *montage.nodes[1:]))
