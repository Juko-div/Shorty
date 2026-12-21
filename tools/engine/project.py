"""Non-destructive edits of v1 projects. No imports from rendering or storage."""
from dataclasses import dataclass
from copy import deepcopy
from typing import Protocol

from .timeline import Span, visible, window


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
        self._data = document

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

    def set_text(self, target, text, revision):
        if revision != self.revision:
            raise ValueError("REVISION_CONFLICT")
        if not isinstance(text, str) or not text.strip() or len(text) > 2000:
            raise ValueError("INVALID_TEXT")
        new = Project(deepcopy(self._data))
        matches = [item for key, item in new._items() if key == target]
        if len(matches) != 1 or matches[0]["type"] != "text":
            raise ValueError("UNKNOWN_OR_AMBIGUOUS_TITLE")
        title = matches[0]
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
