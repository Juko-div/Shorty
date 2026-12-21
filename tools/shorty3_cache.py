"""Conservative scene cache: lossless intermediates and one final encode."""

import hashlib
import json
import math
import os
import subprocess
import tempfile
from pathlib import Path

from filelock import FileLock, Timeout

from tools.ffmpeg import get_ffmpeg_exe, get_optimal_encoder


def _boundaries(project, duration):
    """Return safe, contiguous scene boundaries or None for the normal renderer."""
    fps = project["output"]["fps"]
    if 48000 % fps:
        return None
    scenes = project.get("scenes") or []
    if scenes and all(
        isinstance(s, dict) and "start" in s and "duration" in s for s in scenes
    ):
        ranges = [(float(s["start"]), float(s["duration"])) for s in scenes]
    elif scenes:
        return None
    else:
        candidates = []
        for track in project.get("tracks", []):
            videos = [i for i in track.get("items", []) if i.get("type") == "video"]
            if videos:
                candidates.append(videos)
        if len(candidates) != 1:
            return None
        ranges = [
            (float(i.get("start", 0)), float(i["duration"])) for i in candidates[0]
        ]
    ranges.sort()
    if len(ranges) < 2 or len(ranges) > 100:
        return None
    edges = [0.0]
    for start, length in ranges:
        end = start + length
        if not all(math.isfinite(x) for x in (start, length, end)) or length <= 0:
            return None
        if abs(start - edges[-1]) > 1e-8:
            return None
        # Whole frames, samples and milliseconds prevent audio delay rounding at a cut.
        if any(
            abs(v * factor - round(v * factor)) > 1e-7
            for v in (start, end)
            for factor in (fps, 1000)
        ):
            return None
        edges.append(end)
    if abs(edges[-1] - duration) > 1e-7:
        return None
    for track in project.get("tracks", []):
        for item in track.get("items", []):
            start = float(item.get("start", 0))
            end = start + float(item["duration"])
            if any(start + 1e-8 < boundary < end - 1e-8 for boundary in edges[1:-1]):
                return None
    return edges


def _cancelled(cancel_file):
    if cancel_file and Path(cancel_file).exists():
        raise RuntimeError("Rendu annulé")


def _run(cmd, cancel_file):
    child = subprocess.Popen(
        cmd,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace",
    )
    while True:
        try:
            _, stderr = child.communicate(timeout=0.5)
            return child.returncode, stderr
        except subprocess.TimeoutExpired:
            if cancel_file and Path(cancel_file).exists():
                child.terminate()
                child.communicate()
                raise RuntimeError("Rendu annulé")


def _hash(path):
    digest = hashlib.sha256()
    with Path(path).open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def _scene(project, start, end, api):
    cut = api.window(project, start, end - start)
    # Prevent recursive caching; pad the duration without changing visible pixels.
    cut["output"].pop("scene_cache", None)
    cut["tracks"].insert(
        0,
        {
            "items": [
                {
                    "type": "shape",
                    "start": 0,
                    "duration": end - start,
                    "x": -2,
                    "y": -2,
                    "width": 1,
                    "height": 1,
                    "color": "black",
                }
            ]
        },
    )
    ids = {i.get("media") for t in cut["tracks"] for i in t.get("items", [])}
    cut["media"] = [m for m in cut.get("media", []) if m["id"] in ids]
    cut.pop("scenes", None)
    cut.pop("revision", None)
    cut.pop("last_change", None)
    cut.pop("brief", None)
    cut.pop("decisions", None)
    return cut


def _key(scene, root, common, hashes):
    refs = []

    def ref(path):
        path = Path(path).resolve()
        if path not in hashes:
            hashes[path] = _hash(path)
        return [str(path), hashes[path]]

    for media in scene.get("media", []):
        refs.append(ref(root / media["path"]))
    for track in scene.get("tracks", []):
        for item in track.get("items", []):
            if item.get("type") == "text":
                default = (
                    "C:/Windows/Fonts/arial.ttf"
                    if os.name == "nt"
                    else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
                )
                refs.append(ref(item.get("font") or default))
    raw = json.dumps(
        [common, scene, refs], sort_keys=True, ensure_ascii=False, allow_nan=False
    ).encode("utf-8")
    return hashlib.sha256(raw).hexdigest()


def render_cached(project, path, destination, duration, cancel_file=None):
    """Return rendered output, or None when scene splitting is unsafe."""
    from tools import shorty3 as api

    edges = _boundaries(project, duration)
    if edges is None:
        return None
    root = Path(path).resolve().parent
    cache = root / ".shorty3-scenes"
    cache.mkdir(parents=True, exist_ok=True)
    ffmpeg = Path(get_ffmpeg_exe()).resolve()
    hashes = {}
    common = {
        "cache_version": 1,
        "renderer": _hash(api.__file__),
        "cache_engine": _hash(__file__),
        "ffmpeg": _hash(ffmpeg),
    }
    clips = []
    for start, end in zip(edges, edges[1:]):
        _cancelled(cancel_file)
        scene = _scene(project, start, end, api)
        key = _key(scene, root, common, hashes)
        cached = cache / (key + ".nut")
        lock = FileLock(str(cache / (key + ".lock")))
        while True:
            _cancelled(cancel_file)
            try:
                lock.acquire(timeout=0.5)
                break
            except Timeout:
                continue
        try:
            checksum = cache / (key + ".sha256")
            valid = (
                cached.is_file() and cached.stat().st_size > 0 and checksum.is_file()
            )
            if valid:
                try:
                    valid = checksum.read_text(encoding="ascii").strip() == _hash(
                        cached
                    )
                except (OSError, UnicodeError):
                    valid = False
            if not valid:
                with tempfile.TemporaryDirectory(prefix="scene-", dir=cache) as scratch:
                    tmp = Path(scratch) / "scene.nut"
                    api.render(
                        scene, path, tmp, cancel_file=cancel_file, _lossless=True
                    )
                    digest = _hash(tmp)
                    check_tmp = Path(scratch) / "scene.sha256"
                    check_tmp.write_text(digest, encoding="ascii")
                    os.replace(tmp, cached)
                    os.replace(check_tmp, checksum)
            clips.append(cached)
        finally:
            lock.release()
    _cancelled(cancel_file)
    dest = Path(destination).resolve()
    partial = dest.with_name(dest.stem + ".partial" + dest.suffix)
    if dest.exists() or partial.exists():
        raise FileExistsError(str(dest if dest.exists() else partial))
    dest.parent.mkdir(parents=True, exist_ok=True)
    cmd = [
        str(ffmpeg),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-n",
        "-filter_complex_threads",
        "1",
    ]
    for clip in clips:
        cmd += ["-threads", "2", "-i", str(clip)]
    filters = []
    for n in range(len(clips)):
        filters += [
            f"[{n}:v]setpts=PTS-STARTPTS[v{n}]",
            f"[{n}:a]asetpts=PTS-STARTPTS[a{n}]",
        ]
    inputs = "".join(f"[v{n}][a{n}]" for n in range(len(clips)))
    filters.append(inputs + f"concat=n={len(clips)}:v=1:a=1[v][a]")
    encoder, args = get_optimal_encoder(project["output"].get("encoder", "cpu"))
    cmd += [
        "-filter_complex",
        ";".join(filters),
        "-map",
        "[v]",
        "-map",
        "[a]",
        "-t",
        api.num(duration),
        "-r",
        str(project["output"]["fps"]),
        "-c:v",
        encoder,
        *args,
        "-pix_fmt",
        "yuv420p",
        "-c:a",
        "aac",
        "-threads",
        "2",
        str(partial),
    ]
    try:
        code, error = _run(cmd, cancel_file)
        if code and encoder != "libx264":
            partial.unlink(missing_ok=True)
            pos = cmd.index("-c:v")
            end = cmd.index("-pix_fmt", pos)
            cmd[pos + 1 : end] = ["libx264", "-preset", "veryfast", "-crf", "20"]
            code, error = _run(cmd, cancel_file)
        if code:
            raise RuntimeError("FFmpeg : " + error[-4000:])
        os.replace(partial, dest)
    finally:
        partial.unlink(missing_ok=True)
    return str(dest)
