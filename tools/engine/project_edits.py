"""Bounded, in-memory corrections for an existing project revision."""

from math import isfinite

from .subtitles import subtitle_track


MAX_EDITS = 32
TARGET = {"target": "string"}
INTERVAL = {"start": "number", "end": "number"}
SUBTITLE_STYLE = {
    "font": "string", "size": "integer", "color": "string", "outline_color": "string",
    "outline": "integer", "position": "string", "animation": "string", "preset": "string",
}
# Each action only calls an existing immutable Project method.
# Required fields and optional fields use the same names as the individual tools.
ACTIONS = {
    "set-text": ("update_title", TARGET | {"text": "string"}, {}),
    "update-title": ("update_title", TARGET, {"text": "string", "duration": "number"}),
    "subtitles-generate": ("with_subtitles", {}, {}),
    "subtitles-edit": ("update_subtitle", TARGET, {"text": "string"} | INTERVAL),
    "subtitles-style": ("style_subtitles", {}, SUBTITLE_STYLE),
    "subtitles-hide": ("style_subtitles", {}, {}),
    "subtitles-show": ("style_subtitles", {}, {}),
    "framing-layout": ("edit_framing", {"mode": "string"}, TARGET | INTERVAL),
    "framing-lock": (
        "edit_framing", {"subject": "string", "x": "number", "y": "number"}, TARGET | INTERVAL
    ),
    "framing-unlock": ("edit_framing", {"subject": "string"}, TARGET | INTERVAL),
}
NEEDS_CHANGE = {"update-title", "subtitles-edit", "subtitles-style"}
SCALAR_TYPES = {"string": (str,), "integer": (int,), "number": (int, float)}


def _action_schema(name, required, optional):
    schema = {
        "type": "object",
        "properties": {
            "op": {"const": name},
            **{key: {"type": kind} for key, kind in (required | optional).items()},
        },
        "required": ["op", *required],
        "additionalProperties": False,
    }
    if name in NEEDS_CHANGE:
        schema["anyOf"] = [{"required": [field]} for field in optional]
    return schema


EDITS_SCHEMA = {
    "type": "array",
    "minItems": 1,
    "maxItems": MAX_EDITS,
    "items": {"oneOf": [
        _action_schema(name, required, optional)
        for name, (_, required, optional) in ACTIONS.items()
    ]},
}


def validate_fields(params, required, fields):
    missing = set(required) - params.keys()
    if missing:
        raise ValueError("Missing arguments: " + ", ".join(sorted(missing)))
    unknown = params.keys() - fields.keys()
    if unknown:
        raise ValueError("Unknown arguments: " + ", ".join(sorted(unknown)))
    for key, value in params.items():
        kind = fields[key]
        if type(value) not in SCALAR_TYPES[kind]:
            raise ValueError(f"{key} must be of type {kind}")
        if isinstance(value, float) and not isfinite(value):
            raise ValueError(f"{key} must be finite")


def _apply_edit(project, edit):
    if not isinstance(edit, dict) or type(edit.get("op")) is not str:
        raise ValueError("Expected an edit object with an op")
    name = edit["op"]
    if name not in ACTIONS:
        raise ValueError(f"Unknown edit operation: {name}")
    method, required, optional = ACTIONS[name]
    params = {key: value for key, value in edit.items() if key != "op"}
    validate_fields(params, required, required | optional)
    if name in NEEDS_CHANGE and params.keys().isdisjoint(optional):
        raise ValueError(f"Specify at least one change for {name}")
    if method == "edit_framing":
        params.setdefault("target", "cut")
    if name in ("subtitles-hide", "subtitles-show"):
        params["enabled"] = name == "subtitles-show"
    return getattr(project, method)(**params)


def apply_edits(project, edits):
    """Return the complete candidate only if every correction succeeds."""
    if not isinstance(edits, list) or not 1 <= len(edits) <= MAX_EDITS:
        raise ValueError(f"Expected a list of 1 to {MAX_EDITS} edits")
    for index, edit in enumerate(edits, 1):
        try:
            project = _apply_edit(project, edit)
        except (ValueError, KeyError, TypeError, OverflowError) as exc:
            raise ValueError(f"Edit {index}: {exc}") from exc
    return project


def _changed_cues(before, after):
    prior = subtitle_track(before) or {}
    current = subtitle_track(after) or {}
    old_cues = {item["id"]: item for item in prior.get("items", [])}
    new_cues = {item["id"]: item for item in current.get("items", [])}
    style_changed = prior.get("style") != current.get("style")
    for target in old_cues.keys() | new_cues.keys():
        old, new = old_cues.get(target), new_cues.get(target)
        if style_changed or old != new:
            if old is not None:
                yield old
            if new is not None:
                yield new


def visual_diff(before, after):
    """Summarize the final change as a project-time bounding interval."""
    changed = before != after
    video = []
    if changed:
        affected = list(_changed_cues(before, after))
        # These actions preserve positions of existing non-subtitle tracks and items.
        for old_track, new_track in zip(before["tracks"], after["tracks"]):
            if old_track.get("type") == "subtitles" or old_track == new_track:
                continue
            for old, new in zip(old_track.get("items", []), new_track.get("items", [])):
                if old != new:
                    # A framing change conservatively covers the whole tracked cut.
                    affected.extend((old, new))
        if affected:
            starts = [float(item.get("start", 0)) for item in affected]
            ends = [start + float(item["duration"]) for start, item in zip(starts, affected)]
            video = [min(starts), max(ends)]
    return {
        "changed": changed, "video": video, "audio": False, "analysis": False,
        "full_encode_on_export": bool(video),
    }
