"""Local video inventory shared by the CLI's input lookup and list command."""

from pathlib import Path

VIDEO_SUFFIXES = frozenset({
    ".mp4", ".mov", ".mkv", ".webm", ".m4v", ".avi", ".mts", ".m2ts", ".ts", ".mpeg", ".mpg", ".mxf",
})


def iter_local_videos(root: Path):
    for path in root.rglob("*"):
        if path.suffix.lower() not in VIDEO_SUFFIXES or not path.is_file():
            continue
        if any(part.startswith(".") for part in path.relative_to(root).parts):
            continue
        if path.stat().st_size:
            yield path
