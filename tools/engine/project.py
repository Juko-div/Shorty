"""Non-destructive edits of v1 projects. No imports from rendering or storage."""
from dataclasses import dataclass
from copy import deepcopy
from fractions import Fraction
from math import isfinite
import re
from typing import Protocol

from .clipping import ExportSettings, SourceClip
from .subtitles import (
    subtitle_items, subtitle_seconds, subtitle_style, subtitle_track, transcript_cues,
    validate_subtitles,
)
from .timeline import Span, visible, window
from .validation import valid_title_text


class ProjectStore(Protocol):
    def load(self) -> dict: ...
    def commit(self, candidate: dict, expected: int, summary: str) -> dict: ...


@dataclass(frozen=True)
class Clip:
    target: str
    kind: str
    span: Span
    text: str = ""


class Project:
    def __init__(self, document):
        if document.get("schema") != "shorty.project/v1":
            raise ValueError("Unknown project schema")
        self._data = deepcopy(document)

    @classmethod
    def from_clip(cls, clip: SourceClip, output=ExportSettings(), words=()):
        return cls(clip.project(output, words))

    def to_document(self):
        return deepcopy(self._data)

    @property
    def revision(self):
        return self._data.get("revision", 0)

    def _items(self):
        for t, track in enumerate(self._data["tracks"]):
            for n, item in enumerate(track.get("items", [])):
                # Older documents have no item IDs. These locators require a base revision.
                yield str(item.get("id") or f"@{t}.{n}"), item

    def inspect(self, start, duration, offset=0):
        if not (0 <= start and 0 < duration <= 30 and offset >= 0):
            raise ValueError("Invalid window or offset")
        end = start + duration
        page = []
        for key, item in self._items():
            if not visible(item, start, end):
                continue
            if offset:
                offset -= 1
                continue
            origin = item.get("start", 0)
            page.append(Clip(key, item["type"], Span(origin, origin + item["duration"]),
                             str(item.get("text", ""))[:100]))
            if len(page) == 13:
                break
        return page[:12], len(page) > 12

    def cut(self, start, duration):
        return window(self._data, start, duration)

    @staticmethod
    def _validate_text(text):
        if not valid_title_text(text):
            raise ValueError("INVALID_TEXT")

    @staticmethod
    def _interval(start, duration):
        try:
            if isinstance(start, bool) or isinstance(duration, bool):
                raise ValueError()
            start, duration = float(start), float(duration)
        except (TypeError, ValueError, OverflowError):
            raise ValueError("INVALID_TITLE_INTERVAL") from None
        if start < 0 or duration <= 0 or not isfinite(start + duration):
            raise ValueError("INVALID_TITLE_INTERVAL")
        end = Fraction(str(start)) + Fraction(str(duration))
        return start, duration, end

    def _title_interval(self, start, duration):
        start, duration, end = self._interval(start, duration)
        cut_end = max(
            (self._interval(item.get("start", 0), item["duration"])[2]
             for _, item in self._items() if item["type"] in ("video", "framed_video")),
            default=0,
        )
        if end > cut_end:
            raise ValueError("TITLE_OUTSIDE_CUT")
        return start, duration

    def _title(self, target):
        matches = [item for key, item in self._items() if key == target]
        if len(matches) != 1 or matches[0]["type"] != "text":
            raise ValueError("UNKNOWN_OR_AMBIGUOUS_TITLE")
        return matches[0]

    def with_title(self, target, text, *, start=0, duration=3, title_layout=None):
        if (
            not isinstance(target, str)
            or not target.strip()
            or re.fullmatch(r"@\d+\.\d+", target)
        ):
            raise ValueError("INVALID_TITLE_ID")
        if any(key == target for key, _ in self._items()):
            raise ValueError("DUPLICATE_TITLE_ID")
        self._validate_text(text)
        start, duration = self._title_interval(start, duration)
        new = Project(self._data)
        item = dict(id=target, type="text", text=text, start=start, duration=duration)
        new._data["tracks"].append({"items": [item]})
        if title_layout is not None:
            from .validation import validate_document

            item["title_layout"] = title_layout
            errors = validate_document(new._data).errors
            if errors:
                raise ValueError(". ".join(errors))
        return new

    def update_title(self, target, *, text=None, duration=None):
        new = Project(self._data)
        title = new._title(target)
        if text is not None:
            self._validate_text(text)
            title["text"] = text
        if duration is not None:
            _, duration = self._title_interval(title.get("start", 0), duration)
            if duration != float(title["duration"]):
                if any(key in title for key in ("move", "_phase", "_full_duration")) or any(
                    float(title.get(key, 0)) != 0 for key in ("fade_in", "fade_out")
                ):
                    raise ValueError("UNSUPPORTED_TITLE_DURATION")
                title["duration"] = duration
        return new

    def with_framing(self, target, plan):
        from .framing import attach, video
        new = Project(self._data)
        attach(video(new._data, target), plan)
        return new

    def edit_framing(self, target, **changes):
        from .framing import modify, video
        new = Project(self._data)
        modify(video(new._data, target), **changes)
        return new

    def with_subtitles(self, cues=None, *, style=None):
        new = Project(self._data)
        track = subtitle_track(new._data)
        if track is None:
            track = {"type": "subtitles", "items": []}
            new._data["tracks"].append(track)
            if cues is None:
                cues = transcript_cues(new._data)
        if cues is not None:
            track["items"] = subtitle_items(new._data, cues)
        track["style"] = subtitle_style(track.get("style"), {} if style is None else style)
        validate_subtitles(new._data)
        return new

    def update_subtitle(self, target, *, text=None, start=None, end=None):
        new = Project(self._data)
        validate_subtitles(new._data)
        track = subtitle_track(new._data)
        items = track["items"] if track is not None else []
        item = next((item for item in items if item["id"] == target), None)
        if item is None:
            raise ValueError("Unknown subtitle ID")
        if text is not None:
            item["text"] = text
        if start is not None or end is not None:
            original_start = item["start"]
            original_end = original_start + item["duration"]
            begin = original_start if start is None else subtitle_seconds(start)
            finish = original_end if end is None else subtitle_seconds(end)
            if begin != original_start or finish != original_end:
                item.update(start=begin, duration=finish - begin)
                item.pop("_phase", None)
                item.pop("_full_duration", None)
                items.sort(key=lambda item: item["start"])
        validate_subtitles(new._data)
        return new

    def style_subtitles(self, **changes):
        if subtitle_track(self._data) is None:
            raise ValueError("Project has no subtitle track")
        return self.with_subtitles(style=changes)

    def without_subtitles(self):
        new = Project(self._data)
        new._data["tracks"] = [track for track in new._data["tracks"]
                               if track.get("type") != "subtitles"]
        return new

    def set_text(self, target, text, revision):
        if revision != self.revision:
            raise ValueError("REVISION_CONFLICT")
        self._validate_text(text)
        new = Project(self._data)
        title = new._title(target)
        start = title.get("start", 0)
        changed = title.get("text") != text
        title["text"] = text
        return new._data, {"target": target, "changed": changed,
                           "video": [start, start + title["duration"]] if changed else [],
                           "audio": False, "analysis": False,
                           "full_encode_on_export": True}


def edit_title(store: ProjectStore, target, text, revision, *, dry_run=False):
    project = Project(store.load())
    candidate, diff = project.set_text(target, text, revision)
    if not dry_run and diff["changed"]:
        return store.commit(candidate, revision, f"Title {target}"), diff
    return candidate, diff
