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
SHORTEST = 1.0  # Seconds that the detectors need.
WHOLE = ("frame.stream", "frame.blur", "frame.vertical", "frame.window")  # Decided once for the whole source.
WRITTEN = ("panels", "typography")  # Shots that show larger captions.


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
    first, last = montage.known
    for piece in ((start, first), (last, end)):
        if piece[0] < piece[1]:
            print(f"[Shorty] Analyse du morceau ajouté : {piece[0]:.2f} s -> {piece[1]:.2f} s")
            montage = _framed(montage, piece, choices, transcript, size, warnings)
            montage = _hidden(montage, piece, choices)
            montage = replace(montage, known=(min(montage.known[0], piece[0]), max(montage.known[1], piece[1])))
    if montage.captions and montage.captions.plan:
        warnings.append("The scenes of captions.drawn were written for the first cut: the added part has no caption. "
                        "Complete its setting « plan », in seconds from the first start.")
    return montage, choices, warnings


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
    if first - 0.001 <= start and end <= last + 0.001:
        added = ()
    elif transcript is None:
        raise EngineError("not_analysed", "The words of the added part are unknown: the transcript was moved or changed: "
                          f"{choices['transcript']['path']}", allowed=[max(0.0, first), last])
    else:
        # Everything up to the cut, so that no part of the analysed passage is left without its words.
        around = heard(transcript, min(start, montage.known[0]), max(end, montage.known[1]))[0]
        limits = (min(word["start"] for word in montage.words), max(word["end"] for word in montage.words)) \
            if montage.words else (start, start)
        ids = {word["id"] for word in montage.words}
        added = tuple(word for word in around if word["id"] not in ids
                      and (word["start"] < limits[0] or word["end"] > limits[1] or not ids))
        choices = {**choices, "heard": [min(first, start - MARGIN), max(last, end + MARGIN)]}
    words = tuple(sorted((*montage.words, *freeze(added)), key=lambda word: int(word["id"][1:])))
    nodes = []
    for item in montage.nodes:
        if item.type == "captions.written":
            if item.corrected is not None:  # These words stop at the limits of the first cut.
                spoken = {word["id"] for word in item.corrected}
                outside = [word for word in words if word["id"] not in spoken
                           and (word["end"] <= montage.known[0] or word["start"] >= montage.known[1])]
                item = replace(item, corrected=tuple(sorted((*item.corrected, *outside), key=lambda word: word["start"])))
            item = replace(item, until=None)
        nodes.append(item)
    montage = replace(montage, words=words, nodes=tuple(nodes))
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

    return replace(montage, nodes=tuple(map(more, montage.nodes)), captions=montage.captions and more(montage.captions))


def _long_enough(piece, duration):
    missing = max(0.0, SHORTEST - (piece[1] - piece[0]))
    start = max(0.0, piece[0] - missing / 2)
    return start, min(duration, max(piece[1], start + SHORTEST))


def _inside(spans, piece):
    return [(max(left, piece[0]), min(right, piece[1])) for left, right in spans if min(right, piece[1]) > max(left, piece[0])]


def _framed(montage, piece, choices, transcript, size, warnings):
    """Frame the added piece, then put it beside the framing that was already chosen."""
    old, width, height = montage.nodes[0], size["width"], size["height"]
    looked, origin = _long_enough(piece, size["duration"]), _origin(montage)
    if old.type == "frame.shots" and old.base and (old.base.type in WHOLE or choices.get("framer") == "people"):  # It holds wherever the cut goes.
        return montage
    if old.type == "frame.shots":
        return _more_shots(montage, piece, looked, choices, transcript, width, height)
    new, strategy = framing.choose(montage.source, *looked, width, height, mode=choices["mode"],
                                   is_podcast=choices["is_podcast"], duo_mode=choices["duo_mode"],
                                   square_bg=choices["square_bg"], former=choices.get("framer") != "people")
    if strategy in framing.FIXED:
        return montage
    before = _Region(montage.known[0] - origin, montage.known[1] - origin)
    after = _Region(piece[0] - origin, piece[1] - origin, looked[0] - origin)
    joined = _joined(old, new, before, after)
    if joined is None:
        warnings.append("The added part suits another framing than the clip. The framing of the clip was kept.")
        return montage
    return replace(montage, nodes=(joined, *montage.nodes[1:]))


class _Region:
    """Where a framing applies, in seconds of the passage. `shift` places the times of a new analysis."""

    def __init__(self, start, end, shift=None):
        self.start, self.end, self.shift = start, end, shift

    def spread(self, value):
        """A position as shots that stay in the region."""
        if not isinstance(value, tuple):
            return [(self.start, self.end, value)]
        if self.shift is None:  # What was already chosen stays exactly the same.
            return _held(value, self.end)
        shots = [(shot[0] + self.shift, shot[1] + self.shift, *shot[2:]) for shot in value]
        inside = [shot for shot in shots if shot[0] < self.end and shot[1] > self.start]
        if not inside:  # The nearest position.
            return [(self.start, self.end, shots[0][2] if shots[0][0] >= self.end else shots[-1][-1])]
        return _held([_cut(shot, self.start, self.end) for shot in inside], self.end)

    def spans(self, value):
        shift = self.shift or 0.0
        return _inside([(left + shift, right + shift) for left, right in value], (self.start, self.end))


def _held(shots, end):
    """The last position lasts until the end of the region: the next one belongs to the other framing."""
    shots, last = list(shots), shots[-1]
    if len(last) == 3:
        shots[-1] = (last[0], end, last[2])
    elif end - last[1] > 0.01:
        shots.append((last[1], end, last[3]))
    return shots


def _cut(shot, start, end):
    """Part of a shot. A slide keeps its speed."""
    left, right = max(shot[0], start), min(shot[1], end)
    if len(shot) == 3 or (left, right) == shot[:2]:
        return (left, right, *shot[2:])

    def at(time):
        return round(shot[2] + (shot[3] - shot[2]) * (time - shot[0]) / (shot[1] - shot[0]))

    return left, right, at(left), at(right)


def _joined(old, new, before, after):
    """One framing for both regions, or None when they cannot share an effect."""
    if old.type == new.type and old.type in ("frame.crop", "frame.card"):
        fixed = [key for key in old.kinds if key not in ("x", "y", "mask")]
        if all(getattr(old, key) == getattr(new, key) for key in fixed):
            return replace(old, **{axis: _merged(getattr(old, axis), getattr(new, axis), before, after) for axis in "xy"})
        return None
    parts = [_solo_duo(item, region) for item, region in ((old, before), (new, after))]
    if None in parts:
        return None
    if before.start > after.start:
        parts.reverse()
    first, second = parts
    for size in ("solo_size", "duo_size"):
        if first[size] and second[size] and first[size] != second[size]:
            return None
    merged = {"solo_size": first["solo_size"] or second["solo_size"], "duo_size": first["duo_size"] or second["duo_size"],
              **{key: first[key] + second[key] for key in ("solo_x", "duo")},
              **{side: [first[side][axis] + second[side][axis] for axis in (0, 1)] for side in ("top", "bottom")}}
    if not merged["solo_size"]:
        return node("frame.split", size=merged["duo_size"], top=merged["top"], bottom=merged["bottom"])
    return node("frame.solo_duo", **merged)


def _merged(old, new, before, after):
    if old == new and not isinstance(old, tuple):
        return old
    parts = [(before.start, before.spread(old)), (after.start, after.spread(new))]
    return freeze([shot for _, shots in sorted(parts, key=lambda part: part[0]) for shot in shots])


def _solo_duo(item, region):
    """Any vertical framing, written like « frame.solo_duo »."""
    empty = {"solo_size": None, "duo_size": None, "solo_x": [], "duo": [], "top": ([], []), "bottom": ([], [])}
    if item.type == "frame.crop" and not item.bars and item.y == 0 and item.size == (1080, 1920):
        return {**empty, "solo_size": (item.width, item.height), "solo_x": region.spread(item.x)}
    if item.type not in ("frame.split", "frame.solo_duo"):
        return None
    sides = {side: tuple(region.spread(axis) for axis in getattr(item, side)) for side in ("top", "bottom")}
    if item.type == "frame.split":
        return {**empty, **sides, "duo_size": item.size, "duo": [(region.start, region.end)]}
    return {**sides, "solo_size": item.solo_size, "duo_size": item.duo_size, "solo_x": region.spread(item.solo_x),
            "duo": region.spans(item.duo)}


def _more_shots(montage, piece, looked, choices, transcript, width, height):
    """Shots of the added piece, chosen like those of a podcast."""
    from tools.podcast import plan_podcast

    old, origin = montage.nodes[0], _origin(montage)
    if "people" in (choices.get("framer"), choices.get("framing_focus")):
        found = framing.Camera(montage.source, (width, height), choices["mode"]).choose(*looked)
    elif choices.get("framing_focus") == "scene" or width / height <= 0.65:
        if old.base and choices.get("framing_focus") != "scene":  # A vertical source is already shown whole.
            return montage
        found = [{"start": 0.0, "end": looked[1] - looked[0], "frame": "wide"}]
    else:
        spoken = json.loads(transcript.read_text(encoding="utf-8")) if transcript else {}
        has_captions = any(item.type == "captions.written" for item in montage.nodes)
        found = plan_podcast(montage.source, *looked, spoken, captions=has_captions,
                             preserve_illustrations=choices["preserve_illustrations"],
                             framing_focus=choices.get("framing_focus"), duo_mode=choices["duo_mode"])["intervals"]
    shift, shots = looked[0] - origin, []
    for item in found:
        shot = {key: value for key, value in item.items() if key in SHOWN}
        left, right = max(piece[0] - origin, item["start"] + shift), min(piece[1] - origin, item["end"] + shift)
        if left < right:
            if "track" in shot:
                shot["track"] = [(time + shift, x) for time, x in shot["track"]]
            shots.append({**shot, "start": left, "end": right})
    # The shots follow each other without a hole, up to the one that was already there.
    before = piece[0] < montage.known[0]
    # The camera shot goes on past the old limit of the clip: a wide view or two chosen areas do not turn into a close-up in the middle of it.
    beside = min(old.shots, key=lambda shot: shot["start"]) if before else max(old.shots, key=lambda shot: shot["end"])
    touching = -1 if before else 0
    if beside["frame"] in ("wide", "areas") and abs((beside["start"] if before else beside["end"]) - (montage.known[0 if before else 1] - origin)) < 0.01:
        shots[touching] = {**thaw(beside), "start": shots[touching]["start"], "end": shots[touching]["end"]}
    # Where the clip has no shot, its base framing shows: that part was chosen too.
    shots[0]["start"] = piece[0] - origin if before or old.base else max(shot["end"] for shot in old.shots)
    shots[-1]["end"] = piece[1] - origin if old.base or not before else min(shot["start"] for shot in old.shots)
    every = (*shots, *thaw(old.shots)) if before else (*thaw(old.shots), *shots)
    nodes = [node("frame.shots", **{**{key: getattr(old, key) for key in old.kinds}, "shots": every}), *montage.nodes[1:]]
    special = [{key: shot[key] for key in ("start", "end", "frame")} for shot in shots if shot["frame"] in WRITTEN]
    if special:
        nodes = [replace(item, special=freeze(sorted((*item.special, *special), key=lambda shot: shot["start"])))
                 if item.type == "captions.written" else item for item in nodes]
    return replace(montage, nodes=tuple(nodes))
