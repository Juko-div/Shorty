"""Serializable clip decisions. Never open a media file from this module."""
from dataclasses import asdict, dataclass, replace
from math import isfinite
from typing import Optional


def effective_title(
    mode: str, enabled: bool, duration: Optional[float]
) -> tuple[bool, Optional[float]]:
    """Apply the layout policy. An enabled title with no duration is permanent."""
    mode_lower = mode.lower()
    if mode_lower in [
        "card", "rounded", "rounded_corners", "podcast_card",
        "crop_card_1to1", "card_1to1", "rounded_card_1to1"
    ]:
        return False, None
    if mode_lower in [
        "tri-zone", "smart", "1:1", "square", "square_blur", "square_black", "square_blackbars",
        "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
    ]:
        return enabled, None
    return enabled, duration


def audio_fades(duration: float) -> tuple[float, float]:
    """Return the entry and exit fade lengths for a clip."""
    if duration >= 0.3:
        return min(0.035, duration * 0.1), min(0.06, duration * 0.15)
    return 0.0, 0.0


@dataclass(frozen=True)
class Preparation:
    source_caption_policy: Optional[str]
    podcast: bool
    preview_legacy: bool
    micro_snap: bool
    visual_only: bool
    min_duration: Optional[float]
    max_duration: Optional[float]
    people: Optional[str] = None     # Who comes first, see tools/decide/people.py.
    face_framing_version: int = 7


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
