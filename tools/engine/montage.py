"""The only value that goes from decisions to rendering. Same montage and files, same clip."""
import json
from dataclasses import dataclass, fields
from math import isfinite
from typing import Any, Optional

from .capabilities import node, thaw
from .graph import SOURCE_AUDIO_FILTER, Graph


@dataclass(frozen=True)
class Montage:
    source: str
    start: float
    duration: float
    nodes: tuple                     # Framing first, then the effects in the order they are applied.
    captions: Optional[Any] = None   # Captions drawn picture by picture, in a second encoding.
    encoder: str = "auto"
    fps: Optional[float] = None      # Rate of the source, used to draw captions.
    output_fps: Optional[float] = None  # Rate of the clip, when it must be imposed.
    planned: bool = False            # Shots chosen one by one need more memory: fewer threads.

    def __post_init__(self):
        if not isfinite(self.start) or not isfinite(self.duration) or self.duration <= 0:
            raise ValueError("Invalid montage bounds")

    def graph(self):
        """Write the FFmpeg graph. No file is opened and nothing is analysed."""
        graph = Graph(self.source)
        graph.sound(f"[0:a]{SOURCE_AUDIO_FILTER}", "a_clean")
        for item in self.nodes:
            item.compile(graph)
        return graph

    def to_json(self):
        return json.dumps({field.name: thaw(getattr(self, field.name)) for field in fields(self)},
                          ensure_ascii=False, indent=1)

    @classmethod
    def from_json(cls, text):
        data = json.loads(text)
        captions = data.pop("captions")
        return cls(**{**data, "nodes": tuple(_read(item) for item in data["nodes"])},
                   captions=captions and _read(captions))


def _read(data):
    settings = {key: _read(value) if isinstance(value, dict) and "type" in value and key == "base" else value
                for key, value in data.items() if key != "type"}
    return node(data["type"], **settings)
