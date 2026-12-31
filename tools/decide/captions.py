"""When the captions of a clip appear."""
import tempfile
from pathlib import Path

from tools.clip_files import prepare
from tools.podcast_sfx import ass_cue_starts


def starts(montage):
    """Moments when a caption appears, in seconds of the clip."""
    with tempfile.TemporaryDirectory() as folder:
        _, files = prepare(montage, Path(folder), "starts")
        return [time for file in files if file.is_file() for time in ass_cue_starts(file)]
