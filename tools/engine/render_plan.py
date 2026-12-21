"""Serializable clip decisions. Never open a media file from this module."""
from dataclasses import asdict, dataclass, replace
from math import isfinite
from typing import Optional


@dataclass(frozen=True)
class Preparation:
    source_caption_policy: Optional[str]
    podcast: bool
    preview_legacy: bool
    micro_snap: bool
    visual_only: bool
    min_duration: Optional[float]
    max_duration: Optional[float]
    preserve_illustrations: bool
    face_framing_version: int = 6


@dataclass(frozen=True)
class DuoRevision:
    parent: str
    parent_hash: str
    audio_start: float
    captions: str
    captions_hash: str
    top: tuple
    bottom: tuple
    gap: int
    background: str

    def manifest(self):
        return {"schema": "shorty.duo/v1", **asdict(self)}


@dataclass(frozen=True)
class RenderPlan:
    """One decision snapshot shared by the manifest and the legacy encoder adapter."""
    video: str
    transcript: Optional[str]
    start: float
    end: float
    hook_title: Optional[str]
    preparation: Preparation
    options: dict
    transcript_sha256: Optional[str]
    render_library_sha256: str
    approved_bounds: tuple
    edit_plan: Optional[dict] = None
    editorial_plan: Optional[dict] = None
    duo: Optional[DuoRevision] = None

    def __post_init__(self):
        if not 0 <= self.start < self.end or not isfinite(self.end):
            raise ValueError("Invalid clip bounds")

    def prepared(self, start, end, edit_plan):
        return replace(self, start=start, end=end, edit_plan=edit_plan)

    def manifest_params(self):
        preparation = asdict(self.preparation)
        if self.duo:
            preparation["duo_revision"] = self.duo.manifest()
        return {**self.options, "preparation": preparation,
                "transcript_sha256": self.transcript_sha256,
                "render_library_sha256": self.render_library_sha256}
