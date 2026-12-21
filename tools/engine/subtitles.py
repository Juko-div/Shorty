"""Pure modeling of one independent subtitle track in a v1 project."""
from math import isfinite
import re

from .timeline import words


EPSILON = 1e-9
PRESETS = {
    "simple": {"size": 56, "outline": 3},
    "bold": {"size": 72, "outline": 5},
}
DEFAULT_STYLE = {
    "preset": "simple", "font": "Arial", "size": 56, "color": "#FFFFFF",
    "outline_color": "#000000", "outline": 3, "position": "bottom",
    "animation": "none", "enabled": True,
}


def _validate_style(style):
    if not isinstance(style, dict) or style.keys() != DEFAULT_STYLE.keys():
        raise ValueError("Subtitle style must contain exactly the supported properties")
    font = style["font"]
    if not isinstance(font, str) or not font.strip() or not all(
        char.isalnum() or char in " -_." for char in font
    ):
        raise ValueError("Invalid subtitle font family")
    if type(style["size"]) is not int or style["size"] <= 0:
        raise ValueError("Subtitle size must be a positive integer")
    if type(style["outline"]) is not int or style["outline"] < 0:
        raise ValueError("Subtitle outline must be a non-negative integer")
    for key in ("color", "outline_color"):
        if not isinstance(style[key], str) or not re.fullmatch(r"#[0-9a-fA-F]{6}", style[key]):
            raise ValueError(f"Invalid subtitle {key}: expected #RRGGBB")
    for key, options in (
        ("preset", tuple(PRESETS)),
        ("position", ("top", "center", "bottom")),
        ("animation", ("none", "fade", "pop")),
    ):
        if style[key] not in options:
            raise ValueError(f"Invalid subtitle {key}")
    if type(style["enabled"]) is not bool:
        raise ValueError("Subtitle enabled must be a boolean")


def subtitle_style(current, changes):
    if not isinstance(changes, dict) or changes.keys() - DEFAULT_STYLE.keys():
        raise ValueError("Unknown subtitle style properties")
    style = dict(current if current is not None else DEFAULT_STYLE)
    if "preset" in changes:
        preset = changes["preset"]
        if not isinstance(preset, str) or preset not in PRESETS:
            raise ValueError("Invalid subtitle preset")
        style.update(PRESETS[preset])
    style.update(changes)
    _validate_style(style)
    return style


def subtitle_track(document):
    tracks = [track for track in document.get("tracks", []) if track.get("type") == "subtitles"]
    if len(tracks) > 1:
        raise ValueError("A project supports one subtitle track")
    return tracks[0] if tracks else None


def subtitle_seconds(value):
    if type(value) in (int, float):
        try:
            value = float(value)
            if isfinite(value):
                return value
        except OverflowError:
            pass
    raise ValueError("Subtitle timing must use finite seconds")


def _validate_id(value):
    if not isinstance(value, str) or not value.strip() or re.fullmatch(r"@\d+\.\d+", value):
        raise ValueError("Invalid subtitle ID")


def _validate_text(value):
    if not isinstance(value, str) or not value.strip() or any(
        not char.isprintable() and char != "\n" for char in value
    ):
        raise ValueError("Invalid subtitle text")


def _other_items(document):
    for track in document.get("tracks", []):
        if track.get("type") != "subtitles":
            yield from track.get("items", [])


def validate_subtitles(document):
    track = subtitle_track(document)
    if track is None:
        return
    _validate_style(track.get("style"))
    items = track.get("items")
    if not isinstance(items, list):
        raise ValueError("Subtitle items must be a list")
    cut_end = 0
    used_ids = set()
    for item in _other_items(document):
        try:
            bound = float(item.get("start", 0)) + float(item["duration"])
        except (KeyError, TypeError, ValueError, OverflowError):
            raise ValueError("Invalid timeline item duration") from None
        if not isfinite(bound):
            raise ValueError("Invalid timeline item duration")
        cut_end = max(cut_end, bound)
        if item.get("id"):
            used_ids.add(str(item["id"]))
    previous_start = previous_end = 0
    for item in items:
        if not isinstance(item, dict) or item.get("type") != "subtitle":
            raise ValueError("Invalid subtitle item")
        target = item.get("id")
        _validate_id(target)
        if target in used_ids:
            raise ValueError(f"Duplicate subtitle ID: {target}")
        used_ids.add(target)
        _validate_text(item.get("text"))
        start = subtitle_seconds(item.get("start"))
        duration = subtitle_seconds(item.get("duration"))
        end = start + duration
        if start < 0 or duration <= 0 or not start < end <= cut_end + EPSILON:
            raise ValueError("Subtitle outside the cut or with invalid duration")
        if start < previous_start or start < previous_end - EPSILON:
            raise ValueError("Subtitles must be ordered and cannot overlap")
        previous_start, previous_end = start, max(previous_end, end)
        if "_phase" in item or "_full_duration" in item:
            phase = subtitle_seconds(item.get("_phase", 0))
            full = subtitle_seconds(item.get("_full_duration", duration))
            if phase < 0 or full <= 0 or phase + duration > full + EPSILON:
                raise ValueError("Invalid subtitle animation phase")


def subtitle_items(document, cues):
    if not isinstance(cues, list):
        raise ValueError("Subtitle cues must be a list")
    reserved = {str(item["id"]) for item in _other_items(document) if item.get("id")}
    for cue in cues:
        if not isinstance(cue, dict) or cue.keys() - {"id", "start", "end", "text"}:
            raise ValueError("Invalid subtitle cue")
        if "id" in cue:
            _validate_id(cue["id"])
            if cue["id"] in reserved:
                raise ValueError(f"Duplicate subtitle ID: {cue['id']}")
            reserved.add(cue["id"])
    items = []
    number = 1
    for cue in cues:
        target = cue.get("id")
        if target is None:
            while f"sub-{number}" in reserved:
                number += 1
            target = f"sub-{number}"
            number += 1
        start = subtitle_seconds(cue.get("start"))
        end = subtitle_seconds(cue.get("end"))
        items.append(dict(type="subtitle", id=target, start=start,
                          duration=end - start, text=cue.get("text")))
    return sorted(items, key=lambda item: item["start"])


def transcript_cues(document):
    cues = []
    group = []
    last_end = 0
    for word in words(document):
        value = word.get("word") or word.get("text")
        if not isinstance(value, str) or not value.strip():
            continue
        start = subtitle_seconds(word["start"])
        end = subtitle_seconds(word["end"])
        if start >= end:
            raise ValueError("Invalid timing in the project transcript")
        if group and start >= last_end and (
            len(group) >= 6 or start - last_end >= 0.5
            or end - group[0]["start"] > 2.5
        ):
            cues.append(_group_cue(group, last_end))
            group = []
        group.append(dict(start=start, text=" ".join(value.split())))
        last_end = max(last_end, end)
    if not group:
        raise ValueError("No usable words in the project transcript")
    cues.append(_group_cue(group, last_end))
    return cues


def _group_cue(group, end):
    return dict(start=group[0]["start"], end=end,
                text=" ".join(word["text"] for word in group))
