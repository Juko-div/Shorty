"""Answer the desktop application: one JSON request per line, one JSON answer per line. It stays open between requests.

Every answer comes from the code and the folders of Shorty. A style added to tools/caption_styles, a video added to input
or a clip added to output appears here without any change. The service only writes small pictures in temp/app.
"""
import hashlib
import json
import os
import re
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache
from pathlib import Path

HOME = Path(os.environ.get("SHORTY_HOME") or Path(__file__).resolve().parents[1])
TRIALS = "Essais"

PACE, SPOKEN = 0.34, 0.3  # Seconds from one word to the next, and seconds to say one, in a preview.
SIZE = (1080, 1920)
LONGEST = 200  # Letters of a sentence to preview.


@lru_cache(maxsize=1)
def _files():
    from tools import caption_styles as drawing

    """Name of each font for the subtitle engine, and its file."""
    found = {}
    for path in sorted(drawing.FONTS.iterdir()):
        if path.suffix.lower() in (".ttf", ".otf"):
            found.setdefault(drawing.font((path.name,)).name, path.name)
    return found


def styles():
    """The animated caption styles, in the words of their files."""
    from tools.engine import caption_styles

    return [{"name": name, "description": caption_styles.description(name)} for name in caption_styles.names()]


def captions(style, text, strong=()):
    """The real subtitle file of a style for a sentence, with the fonts that it needs."""
    from tools import caption_styles as drawing
    from tools.engine import caption_styles
    from tools.engine.capabilities import node
    from tools.engine.errors import EngineError

    if style not in caption_styles.names():
        raise EngineError("invalid_setting", f"No animated caption style is named « {style} »", setting="style")
    said = str(text)[:LONGEST].split()
    words = [drawing.Word(f"w{rank}", word, rank * PACE, rank * PACE + SPOKEN) for rank, word in enumerate(said)]
    duration = len(words) * PACE + 1.0
    effect = node("captions.animated", style=style, strong=tuple(f"w{rank}" for rank in strong if rank in range(len(words))))
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "preview.ass"
        inverted = file.with_name("inverted.ass")
        drawing.write(file, inverted, effect, words, SIZE, duration)
        content = file.read_text(encoding="utf-8")
        if inverted.is_file():  # Letters that invert the picture in the clip. The preview shows them in their plain colour.
            content += "".join(line for line in inverted.read_text(encoding="utf-8").splitlines(True) if line.startswith("Dialogue: "))
    names = dict.fromkeys(re.findall(r"\\fn([^\\}]+)", content))
    return {"ass": content, "duration": duration, "fonts": [_files()[name] for name in names if name in _files()]}


def _json(file, otherwise):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # Absent, or being written.
        return otherwise


def _campaign(folder):
    """Name of the campaign of a folder of output, or None when it holds trials."""
    profile = _json(folder / ".campaign-profile.json", {})
    run = _json(folder / ".campaign.json", {})
    if not profile and run.get("profile"):
        profile = _json(Path(run["profile"]), {}) or {"name": Path(run["profile"]).stem.replace("_", " ").capitalize()}
    if not profile or str(profile.get("id", "")).startswith("test-"):
        return None
    return profile.get("name") or folder.name


def _hidden(file, folder):
    """Copies, sources, leftovers of the tests and renders in progress are not clips."""
    return file.name.startswith(".") or any(part.startswith((".", "tmp", "preview-")) or part in ("media", "temp", "maquette_studio")
               for part in file.relative_to(folder.parent).parts[:-1])


def _listed(folder):
    """Titles and captions to post, by clip."""
    entries = _json(folder / ".manifests" / "captions_ready_to_post.json", [])
    return {item.get("slug"): item for item in entries if isinstance(item, dict)}


def _family(file):
    """The original clip of a corrected version, and its number. See tools/commands/clip.py."""
    found = re.fullmatch(r"(.+)_v(\d+)", file.stem)
    if file.parent.name == "corrections" and found:
        return file.parent.parent / f"{found[1]}.mp4", int(found[2])
    return file, 1


def _correctable(file):
    """Whether « clip edit » can start from the montage of a clip: it is there, and its effects still exist."""
    from tools.manifest import get_montage_path

    try:
        path = get_montage_path(file)
        return _readable(path, path.stat().st_mtime_ns)
    except OSError:
        return False


@lru_cache(maxsize=None)
def _readable(path, _changed):
    from tools.engine.errors import EngineError
    from tools.engine.montage import Montage

    try:
        Montage.from_json(json.dumps(_json(path, {})["montage"]))
        return True
    except (EngineError, KeyError, TypeError, ValueError):
        return False


def outputs(output=None):
    """Every clip of output, the newest first. The versions of a clip are together, and so are the campaigns."""
    output, clips, seen = Path(output or HOME / "output"), {}, set()
    folders = [(folder, _campaign(folder)) for folder in sorted(output.iterdir()) if folder.is_dir()] if output.is_dir() else []
    for folder, campaign in sorted(folders, key=lambda item: item[1] is None):  # The campaigns first: a copy keeps their titles.
        pattern = "source_*/clips/**/*.mp4" if campaign else "**/*.mp4"
        titles = {}
        for file in sorted(folder.glob(pattern)):
            if _hidden(file, folder):
                continue
            try:
                state = file.stat()
            except OSError:  # Removed since.
                continue
            if (state.st_dev, state.st_ino) in seen:  # A delivery folder holds links to the same files.
                continue
            seen.add((state.st_dev, state.st_ino))
            first, number = _family(file)
            for place in (file.parent, first.parent):
                titles.setdefault(place, _listed(place))
            entry = titles[file.parent].get(file.stem) or titles[first.parent].get(first.stem) or {}
            clip = clips.setdefault(first, {"campaign": campaign or TRIALS, "trial": campaign is None, "versions": []})
            clip["versions"].append({
                "number": number, "file": file.relative_to(output.parent).as_posix(), "date": state.st_mtime,
                "title": entry.get("title") or file.stem.replace("_", " "), "caption": entry.get("caption") or "",
                "montage": _correctable(file),
                **_picture(file, state)})
    for first, clip in clips.items():
        clip["versions"].sort(key=lambda version: -version["number"])
        clip["id"] = hashlib.sha1(first.relative_to(output.parent).as_posix().encode()).hexdigest()[:12]
    return sorted(clips.values(), key=lambda clip: -max(version["date"] for version in clip["versions"]))


def sources():
    """Every video to edit, the newest first, with its folder or its campaign: those of « shorty.py list », and those that
    a campaign keeps beside its profile."""
    from tools.source_files import iter_local_videos

    found, roots = [], {HOME / "input": "", HOME / "experiments" / "inputs": ""}
    for profile in sorted((HOME / "campaigns").glob("*/profile.json")):
        roots[profile.parent / "input"] = _json(profile, {}).get("name") or profile.parent.name
    for root, campaign in roots.items():
        for file in iter_local_videos(root) if root.is_dir() else ():
            if re.search(r"\.f\d+$", file.stem):  # Half of a download: the image or the sound alone.
                continue
            try:
                state = file.stat()
            except OSError:  # Removed since.
                continue
            inside = file.relative_to(root).parts[:-1]
            found.append({
                "id": hashlib.sha1(file.relative_to(HOME).as_posix().encode()).hexdigest()[:12],
                "file": file.relative_to(HOME).as_posix(), "title": re.sub(r"[_\s]+", " ", file.stem).strip(),
                "folder": campaign or (inside[0] if inside else ""), "trial": root.name == "inputs", "date": state.st_mtime,
                "bytes": state.st_size, **_picture(file, state, whole=True)})
    return sorted(found, key=lambda source: -source["date"])


_workers, _asked = ThreadPoolExecutor(2), set()


def _picture(file, state, whole=False):
    """The small picture of a video, its duration, colour and size. They are prepared once, in the background."""
    key = hashlib.sha1(f"{file.resolve()}|{state.st_size}|{state.st_mtime_ns}".encode()).hexdigest()[:20]
    place = HOME / "temp" / "app"
    known = _json(place / f"{key}.json", None)
    if known:
        return {**known, "picture": f"temp/app/{key}.webp"}
    if key not in _asked:
        _asked.add(key)
        _workers.submit(_prepare, file, place, key, whole)
    return {"picture": None, "duration": None, "tint": [70, 70, 70]}


def _prepare(file, place, key, whole=False):
    """A clip fills a vertical picture, a source keeps its shape. An unfinished video cannot be read: its file changes when it ends, and it is asked again."""
    import av
    from PIL import Image, ImageOps

    try:
        with av.open(str(file)) as video:
            duration = float(video.duration / av.time_base)
            video.streams.video[0].thread_type = "SLICE"
            video.seek(int(min(20.0 if whole else 4.0, duration * 0.3) * av.time_base))
            frame = next(video.decode(video=0))
            picture = frame.to_image()
            if frame.rotation % 360:  # A phone films upright and writes the angle beside the image.
                picture = picture.rotate(frame.rotation, expand=True)
    except (av.error.FFmpegError, StopIteration, TypeError, OSError):
        return
    data = picture.convert("RGB").resize((24, 42)).tobytes()
    pixels = sorted((pixel for pixel in zip(*[iter(data)] * 3) if max(pixel) > 40), key=lambda pixel: min(pixel) - max(pixel))
    vivid = pixels[:max(1, len(pixels) // 3)] or [(70, 70, 70)]
    place.mkdir(parents=True, exist_ok=True)
    draft = place / f"{key}.draft"
    small = ImageOps.contain(picture, (640, 480)) if whole else ImageOps.fit(picture, (360, 640))
    small.save(draft, "WEBP", quality=80)
    draft.replace(place / f"{key}.webp")
    draft.write_text(json.dumps({"duration": round(duration, 1), "size": picture.size, "tint": [sum(pixel[side] for pixel in vivid) // len(vivid)
                                                                           for side in range(3)]}), encoding="utf-8")
    draft.replace(place / f"{key}.json")


REQUESTS = {"styles": styles, "captions": captions, "outputs": outputs, "sources": sources}


def answer(line):
    try:
        request = json.loads(line)
        return {"resultat": REQUESTS[request.pop("demande")](**request)}
    except Exception as error:  # The application shows the reason, and the service stays open.
        return {"erreur": f"{type(error).__name__} : {error}"}


def main():
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        print(json.dumps(answer(line), ensure_ascii=False), flush=True)
    _workers.shutdown(cancel_futures=True)


if __name__ == "__main__":
    main()
