"""Face observations shared by the clip tracker and podcast analysis."""
from typing import NamedTuple


class Face(NamedTuple):
    """Source-relative center and area in the detector's reference pixels."""

    x: float
    y: float
    reference_area: float


class FaceObservation(NamedTuple):
    """One sample in seconds from the start of the requested clip."""

    time: float
    faces: tuple[Face, ...]


def normalize_faces(valid_faces, width, height):
    """Normalize and sort centers before the caller applies its own framing policy."""
    return tuple(sorted(
        Face(float(face["cx"]) / width, float(face["cy"]) / height, float(face["area"]))
        for face in valid_faces
    ))
