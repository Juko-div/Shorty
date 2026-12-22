"""Bounded, local review of a sequence. Only selected elements enter the cache key."""

import hashlib
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path

from filelock import FileLock

from tools import shorty3 as project_api
from tools.ffmpeg import get_ffmpeg_exe
from tools import shorty3_preview_seek

MODES = {"preview": ".mp4", "audio": ".wav", "frame": ".png", "words": None}


def _selection(plan, start, duration):
    cut = project_api.window(plan, start, duration)
    cut["tracks"] = [t for t in cut["tracks"] if t.get("items")]
    ids = {i.get("media") for t in cut["tracks"] for i in t["items"]}
    cut["media"] = [m for m in cut.get("media", []) if m["id"] in ids]
    if not cut["tracks"]:
        raise ValueError("Plage vide")
    return cut


def _fingerprint(cut, root, *, seek_preview=False):
    # Cache decoded work, never the transcript or the full project. File identity
    # avoids re-reading gigabytes of original footage on every editing gesture.
    def stamp(name):
        p = (root / name).resolve()
        stat = p.stat()
        return [str(p), stat.st_size, stat.st_mtime_ns, stat.st_ctime_ns]

    refs = [stamp(m["path"]) for m in cut["media"]]
    refs += [
        stamp(i["font"])
        for track in cut["tracks"]
        for i in track["items"]
        if i.get("font")
    ]
    plan = {key: cut[key] for key in ("output", "tracks", "media", "schema")}
    refs += [stamp(Path(project_api.__file__)), stamp(Path(__file__))]
    if any(track.get("type") == "subtitles" for track in cut["tracks"]):
        refs.append(stamp(Path(__file__).with_name("shorty3_subtitles.py")))
    if any(i["type"] == "framed_video" for t in cut["tracks"] for i in t["items"]):
        refs.append(stamp(Path(__file__).with_name("shorty3_framing.py")))
    full_titles = [
        str(item.get("text", "")) for track in cut["tracks"] for item in track["items"]
        if item.get("title_layout") == "full"
    ]
    if full_titles:
        from tools.shorty3_title import dependencies_for_titles

        refs.extend(
            stamp(path) if path.is_file() else [str(path), None]
            for path in dependencies_for_titles(full_titles)
        )
    if seek_preview:
        refs.append(stamp(Path(shorty3_preview_seek.__file__)))
    dependencies = [plan, refs]
    if seek_preview:
        dependencies.append("preview_input_seek")
    key = json.dumps(dependencies, sort_keys=True, ensure_ascii=False, allow_nan=False)
    return hashlib.sha256(key.encode()).hexdigest()


def _audio_dependencies(cut):
    """Only audible elements plus the duration of the entire composition."""
    items = [
        item for track in cut["tracks"] for item in track["items"]
        if item["type"] != "subtitle"
    ]
    length = max(float(i["start"]) + float(i["duration"]) for i in items)
    sounds = [i for i in items if i["type"] == "audio"
              or (i["type"] in ("video", "framed_video") and i.get("audio"))]
    ids = {i["media"] for i in sounds}
    # Moving the virtual camera must not invalidate a cached audio-only review.
    sounds = [dict({k: v for k, v in item.items() if k != "framing"}, type="video")
              if item["type"] == "framed_video" else item for item in sounds]
    return dict(cut, tracks=[{"items": sounds, "mix_duration": length}],
                media=[m for m in cut["media"] if m["id"] in ids])


def _extract(clip, dest, mode, work):
    suffix = MODES[mode]
    stage = work / ("extract" + suffix)
    if mode == "audio":
        args = ["-vn", "-ac", "2", "-c:a", "pcm_s16le"]
    else:
        args = ["-frames:v", "1", "-an"]
    subprocess.run(
        [
            get_ffmpeg_exe(),
            "-nostdin",
            "-v",
            "error",
            "-i",
            str(clip),
            *args,
            str(stage),
        ],
        check=True,
        capture_output=True,
    )
    os.replace(stage, dest)


def review(project, start, duration, mode="preview"):
    """Return only the requested output or timed words, never raw source bytes."""
    path = Path(project).resolve()
    if mode not in MODES or not (
        math.isfinite(start) and start >= 0 and 0 < duration <= 30
    ):
        raise ValueError(
            "Indiquer une plage de revue positive, de 30 secondes au maximum"
        )
    p = project_api.load(path)
    if mode == "words":
        words = [
            w
            for w in project_api.words(p)
            if w["start"] < start + duration and w["end"] > start
        ]
        return project_api.result(path, p, words=words, start=start, duration=duration)
    if mode == "frame":
        duration = min(duration, 1 / p["output"]["fps"])
    cut = _selection(p, start, duration)
    cache = path.parent / ".shorty3-review"
    cache.mkdir(exist_ok=True)
    seek_preview = mode == "preview" and shorty3_preview_seek.enabled()
    key = _fingerprint(
        _audio_dependencies(cut) if mode == "audio" else cut, path.parent,
        seek_preview=seek_preview,
    )
    target = cache / (key + MODES[mode])
    with FileLock(str(cache / (key + ".lock")), timeout=40):
        hit = target.exists() and target.stat().st_size > 0
        if not hit:
            with tempfile.TemporaryDirectory(dir=cache) as tmp:
                local = Path(tmp) / "review.mp4"
                project_api.render(
                    cut, path, local, preview=True, _audio_only=mode == "audio",
                    _preview_seek=seek_preview,
                )
                if mode == "preview":
                    os.replace(local, target)
                else:
                    _extract(local, target, mode, Path(tmp))
    return project_api.result(
        path,
        p,
        "completed",
        outputs=[str(target)],
        mode=mode,
        start=start,
        duration=duration,
        cached=hit,
    )
