"""Bring the files of the person into the folders of Shorty: a video to edit, a short sound to place on a word, or music.

The original stays where it is. A copy appears whole, under its own name, or not at all. A file that is already there is
not copied twice, and another file with the same name gets a number. Files are copied one after the other, in the background.
"""
import filecmp
import json
import os
import re
import shutil
import unicodedata
from concurrent.futures import ThreadPoolExecutor
from itertools import count
from pathlib import Path

from tools.source_files import VIDEO_SUFFIXES

AUDIO_SUFFIXES = frozenset({".mp3", ".m4a", ".wav", ".flac", ".ogg"})
SUFFIXES = {"video": VIDEO_SUFFIXES, "sound": AUDIO_SUFFIXES, "music": AUDIO_SUFFIXES}
LONGEST_SOUND = 30  # Seconds. Beyond, it is music: a montage places a sound on one word.
SPARE = 500_000_000  # Bytes that stay free on the disk.
PIECE = 8_000_000


class Refused(Exception):
    """Why a file cannot come in: format, long, room or copy."""


def check(file, kind):
    """Open the file: its name is not enough to know that Shorty will read it."""
    import av

    if file.suffix.lower() not in SUFFIXES[kind]:
        raise Refused("format")
    try:
        with av.open(str(file)) as media:
            readable = media.streams.video if kind == "video" else media.streams.audio
            seconds = (media.duration or 0) / av.time_base
    except (av.error.FFmpegError, OSError):
        raise Refused("format") from None
    if not readable:
        raise Refused("format")
    if kind == "sound" and seconds > LONGEST_SOUND:
        raise Refused("long")


def plain(name):
    """A sound is called by its file name in a montage: small letters without accents."""
    name = unicodedata.normalize("NFKD", re.sub(r"\(.*?\)", "", name)).encode("ascii", "ignore").decode().lower()
    return re.sub(r"[^a-z0-9]+", "_", name).strip("_") or "sound"


def copy(file, kind, folder, told=lambda size: None):
    """The file in the folder, and whether it is new there."""
    folder.mkdir(parents=True, exist_ok=True)
    stem, space = (plain(file.stem), "_") if kind == "sound" else (file.stem, " ")
    for rank in count(1):
        name = stem if rank == 1 else f"{stem}{space}{rank}"
        twins = [other for other in folder.iterdir() if other.suffix.lower() in SUFFIXES[kind] and other.stem.lower() == name.lower()]
        same = next((twin for twin in twins if filecmp.cmp(file, twin, shallow=False)), None)
        if same:
            return same, False
        if not twins:
            break
    if shutil.disk_usage(folder).free < file.stat().st_size + SPARE:
        raise Refused("room")
    target = folder / f"{name}{file.suffix.lower()}"
    draft = folder / f".{target.name}.part"  # Neither the lists nor the application look at it.
    try:
        with open(file, "rb") as origin, open(draft, "wb") as written:
            while piece := origin.read(PIECE):
                written.write(piece)
                told(len(piece))
        os.replace(draft, target)
    finally:
        draft.unlink(missing_ok=True)
    return target, True


def catalogue(file, audio):
    """Measure a sound and write it in the list of the sounds that only this computer has."""
    from tools import sound_catalogue

    listed = audio / "sounds.local.json"
    known = json.loads(listed.read_text(encoding="utf-8")) if listed.is_file() else {}
    name = sound_catalogue.identifier(file, audio)
    if name not in known:
        sound_catalogue.write(listed, {**known, name: sound_catalogue.measure(file, audio)})


def bring(file, kind, home, told=lambda size: None):
    """Bring one file in. Its path from the folder of Shorty, and whether it is new."""
    from tools.engine import library

    folder = {"video": home / "input", "sound": library.AUDIO / "local", "music": home / "assets" / "music"}[kind]
    check(file, kind)
    target, new = copy(file, kind, folder, told)
    if kind == "sound":
        try:
            catalogue(target, library.AUDIO)
        except Exception:
            if new:  # A sound outside the list would never be seen.
                target.unlink(missing_ok=True)
            raise
        return f"assets/audio/local/{target.name}", new
    return target.relative_to(home).as_posix(), new


_worker, _batches = ThreadPoolExecutor(1), []


def start(kind, files, home):
    """Bring files in, in the background. The number of the batch lets the application follow it."""
    if kind not in SUFFIXES:
        raise ValueError(f"Unknown kind of file: {kind}")
    files = [Path(file) for file in files]
    batch = {"size": sum(file.stat().st_size for file in files if file.is_file()), "copied": 0, "added": [], "known": [], "refused": [], "over": False}
    _batches.append(batch)
    _worker.submit(_run, batch, kind, files, home)
    return len(_batches) - 1


def _run(batch, kind, files, home):
    def told(size):
        batch["copied"] += size

    for file in files:
        try:
            place, new = bring(file, kind, home, told)
            batch["added" if new else "known"].append(place)
        except Exception as error:  # One bad file does not stop the others.
            batch["refused"].append({"name": file.name, "why": str(error) if isinstance(error, Refused) else "copy"})
    batch["over"] = True


def progress(number):
    return _batches[number]
