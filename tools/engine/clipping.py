"""Build a non-destructive rough cut. Visual policy stays in campaign production."""
from dataclasses import dataclass
from math import isfinite

from .timeline import Span


@dataclass(frozen=True)
class MediaAsset:
    location: str
    digest: str
    has_audio: bool

    def extract(self, start, end):
        return SourceClip(self, Span(start, end))


@dataclass(frozen=True)
class ExportSettings:
    width: int = 1080
    height: int = 1920
    fps: int = 30
    encoder: str = "cpu"

    def as_v1(self):
        if any(type(n) is not int or n <= 0 for n in (self.width, self.height, self.fps)):
            raise ValueError("Invalid dimensions or frame rate")
        if self.width % 2 or self.height % 2 or self.encoder not in ("cpu", "qsv", "auto"):
            raise ValueError("Unsupported output")
        return dict(width=self.width, height=self.height, fps=self.fps, encoder=self.encoder)


@dataclass(frozen=True)
class SourceClip:
    source: MediaAsset
    span: Span

    def project(self, output=ExportSettings(), words=()):
        try:
            start, end = float(self.span.start), float(self.span.end)
            duration = float(self.span.end - self.span.start)
        except OverflowError:
            raise ValueError("Invalid source interval") from None
        if not (isfinite(start) and isfinite(end) and start < end and duration > 0):
            raise ValueError("Invalid source interval")
        item = dict(id="cut", type="video", media="source", source_start=start,
                    start=0, duration=duration, audio=self.source.has_audio)
        item["words"] = [dict(w) for w in words if w["start"] < end and w["end"] > start]
        return dict(schema="shorty.project/v1", revision=0, output=output.as_v1(),
                    media=[dict(id="source", path=self.source.location, sha256=self.source.digest)],
                    tracks=[dict(id="main", items=[item])])
