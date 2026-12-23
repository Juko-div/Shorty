"""Face observations read by the podcast analysis."""
from typing import NamedTuple


class Face(NamedTuple):
    """Source-relative center and area in the detector's reference pixels."""

    x: float
    y: float
    reference_area: float


def normalize_faces(valid_faces, width, height):
    """Normalize and sort centers before the caller applies its own framing policy."""
    return tuple(sorted(
        Face(float(face["cx"]) / width, float(face["cy"]) / height, float(face["area"]))
        for face in valid_faces
    ))
