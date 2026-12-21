"""Pure editing operations for shorty.project/v1. No media I/O."""
from dataclasses import dataclass
from fractions import Fraction
import json
import math


@dataclass(frozen=True)
class Span:
    start: Fraction
    end: Fraction

    def __post_init__(self):
        object.__setattr__(self, "start", Fraction(str(self.start)))
        object.__setattr__(self, "end", Fraction(str(self.end)))
        if not 0 <= self.start < self.end:
            raise ValueError("Invalid half-open interval")

    def samples(self, rate=48000):
        return tuple(int(t * rate + Fraction(1, 2)) for t in (self.start, self.end))


def visible(item, start, end):
    origin = float(item.get("start", 0))
    return max(origin, start) < min(origin + float(item["duration"]), end)


def window(project, start, length):
    """Preserve v1 seconds, phases, track order and independent nested values."""
    if not math.isfinite(start) or not math.isfinite(length) or start < 0 or length <= 0:
        raise ValueError("Fenêtre invalide")
    end = start + length
    selected = dict(project)
    if "tracks" in project:
        selected["tracks"] = [
            dict(t, items=[i for i in t.get("items", []) if visible(i, start, end)])
            for t in project["tracks"]
        ]
    result = json.loads(json.dumps(selected))
    for track in result.get("tracks", []):
        for item in track["items"]:
            origin = float(item.get("start", 0))
            duration = float(item["duration"])
            a = max(origin, start)
            b = min(origin + duration, end)
            item["_phase"] = float(item.get("_phase", 0)) + a - origin
            item["_full_duration"] = float(item.get("_full_duration", duration))
            if item["type"] in ("video", "framed_video", "audio"):
                item["source_start"] = float(item.get("source_start", 0)) + a - origin
            item["start"] = a - start
            item["duration"] = b - a
    return result


def words(p):
    out = []
    for t in p.get("tracks", []):
        for i in t.get("items", []):
            if i.get("type") not in ("video", "framed_video", "audio"):
                continue
            src = float(i.get("source_start", 0))
            end = src + float(i["duration"])
            dst = float(i.get("start", 0))
            for word in i.get("words", []):
                a = float(word["start"])
                b = float(word["end"])
                if a < end and b > src:
                    out.append(
                        {
                            **word,
                            "start": dst + max(a, src) - src,
                            "end": dst + min(b, end) - src,
                        }
                    )
    return sorted(out, key=lambda w: w["start"])
