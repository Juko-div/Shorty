"""Moteur local de projet multipiste Shorty 3."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path

from filelock import FileLock, Timeout

from tools.engine.timeline import Span, window, words
from tools.engine.validation import SCHEMA, validate_document

CONTRACT = "shorty.api/v1"


def load(path):
    return json.loads(Path(path).read_text(encoding="utf-8"))


def save(path, data):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, suffix=".tmp")
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
            f.flush()
            os.fsync(f.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1048576), b""):
            h.update(chunk)
    return h.hexdigest()


def _validate(p, path):
    from tools.manifest import get_cached_file_digest

    document = validate_document(p)
    errors = list(document.errors)
    sources = {}
    probes = {}
    for media in document.media:
        source = (Path(path).resolve().parent / media.path).resolve()
        if not source.is_file():
            errors.append(f"Média introuvable : {source}")
            continue
        sources[media.id] = source
        if media.sha256 and get_cached_file_digest(source) != media.sha256:
            errors.append(f"Empreinte différente : {media.id}")
    for use in document.media_uses:
        source = sources.get(use.id)
        if source is None:
            continue
        try:
            if source not in probes:
                import av

                with av.open(str(source)) as container:
                    probes[source] = (
                        float(container.duration / av.time_base)
                        if container.duration
                        else None,
                        {stream.type for stream in container.streams},
                    )
            length, streams = probes[source]
            if use.stream not in streams or (
                use.stream == "video" and use.audio and "audio" not in streams
            ):
                errors.append(f"Piste {use.stream} absente : {source}")
            fps = p.get("output", {}).get("fps")
            if length is not None and use.source_end > length + 1 / max(fps or 1, 1):
                errors.append(f"Plage hors média : {source}")
        except (OSError, ValueError, TypeError, ImportError, RuntimeError) as exc:
            errors.append(f"Média illisible : {source} ({exc})")
    return errors, document.duration


def validate(p, path):
    try:
        return _validate(p, path)
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError) as exc:
        return ([f"Projet mal formé : {exc}"], 0)


def num(x):
    return format(float(x), ".9f").rstrip("0").rstrip(".") or "0"


def render(
    p, path, destination, preview=False, cancel_file=None, _lossless=False,
    *, _audio_only=False, _preview_seek=None,
):
    import re

    from tools.ffmpeg import get_ffmpeg_exe, get_optimal_encoder
    from tools.shorty3_preview_seek import enabled, supports_input_seek

    seek_preview = preview and not _audio_only and (enabled() if _preview_seek is None else _preview_seek)
    seekable = {}
    errors, duration = validate(p, path)
    if errors:
        raise ValueError("; ".join(errors))
    dest = Path(destination).resolve()
    if dest.exists():
        raise FileExistsError(f"Export existant : {dest}")
    o = p["output"]
    subtitle_track = next(
        (track for track in p.get("tracks", []) if track.get("type") == "subtitles"),
        None,
    )
    if (
        o.get("scene_cache") is True
        and subtitle_track is None
        and not any(
            i["type"] == "framed_video" or i.get("title_layout") == "full"
            for t in p["tracks"] for i in t.get("items", [])
        )
        and not preview
        and not _lossless
        and not _audio_only
    ):
        from tools.shorty3_cache import render_cached

        cached = render_cached(p, path, dest, duration, cancel_file)
        if cached is not None:
            return cached
    w = o["width"]
    h = o["height"]
    fps = o["fps"]
    factor = 1.0
    if preview:
        factor = min(1, 360 / min(w, h))
        w = max(2, int(w * factor) // 2 * 2)
        h = max(2, int(h * factor) // 2 * 2)
    media = {
        m["id"]: (Path(path).resolve().parent / m["path"]).resolve()
        for m in p.get("media", [])
    }
    cmd = [
        get_ffmpeg_exe(),
        "-hide_banner",
        "-loglevel",
        "error",
        "-nostdin",
        "-n",
        "-filter_complex_threads",
        "1",
    ]
    if not _audio_only:
        cmd += ["-f", "lavfi", "-i", f"color=black:s={w}x{h}:r={fps}:d={num(duration)}"]
    cmd += ["-f", "lavfi", "-i", f"anullsrc=r=48000:cl=stereo:d={num(duration)}"]
    filters = []
    base = "0:v"
    sounds = ["0:a" if _audio_only else "1:a"]
    index = 1 if _audio_only else 2
    n = 0
    with tempfile.TemporaryDirectory(prefix="shorty3-") as scratch:
        for track in p.get("tracks", []):
            for i in track.get("items", []):
                kind = "video" if i["type"] == "framed_video" else i["type"]
                if kind == "subtitle":
                    continue
                if _audio_only:
                    if kind == "video" and i.get("audio"):
                        kind = "audio"
                    if kind != "audio":
                        continue
                start = float(i.get("start", 0))
                length = float(i["duration"])
                offset = float(i.get("source_start", 0))
                trim_start = num(offset)
                st = num(start)
                dur = num(length)
                if kind == "text":
                    file = Path(scratch) / f"{n}.png"
                    if i.get("title_layout") == "full":
                        from tools.shorty3_title import render_full_title

                        render_full_title(str(i.get("text", "")), file, (w, h))
                    else:
                        from PIL import Image, ImageDraw, ImageFont

                        img = Image.new("RGBA", (w, h))
                        font = i.get("font") or (
                            "C:/Windows/Fonts/arial.ttf"
                            if os.name == "nt"
                            else "/usr/share/fonts/truetype/dejavu/DejaVuSans.ttf"
                        )
                        ImageDraw.Draw(img).multiline_text(
                            (int(i.get("x", 0) * factor), int(i.get("y", 0) * factor)),
                            str(i.get("text", "")),
                            font=ImageFont.truetype(
                                font, max(1, int(i.get("font_size", 48) * factor))
                            ),
                            fill=(
                                "#" + i["color"][2:]
                                if str(i.get("color", "")).startswith("0x")
                                else i.get("color", "white")
                            ),
                        )
                        img.save(file)
                    cmd += ["-loop", "1", "-framerate", str(fps), "-i", str(file)]
                    current = index
                    index += 1
                elif kind in ("video", "audio", "image"):
                    if kind == "image":
                        cmd += ["-loop", "1", "-framerate", str(fps)]
                    source = media[i["media"]]
                    seek = None
                    if seek_preview and kind == "video" and offset >= 10:
                        if source not in seekable:
                            seekable[source] = supports_input_seek(source)
                        if seekable[source]:
                            # Leave at least two seconds of decoded preroll before the trim.
                            seek = int(offset) - 2
                            cmd += ["-ss", str(seek)]
                            whole, point, fraction = trim_start.partition(".")
                            trim_start = f"{int(whole) - seek}{point}{fraction}"
                    if seek is not None:
                        cmd += ["-an"]
                    cmd += ["-threads", "2", "-i", str(source)]
                    current = index
                    index += 1
                    audio_input = current
                    if seek is not None and i.get("audio", False):
                        # AAC decoding after a seek does not reliably reproduce linear PCM.
                        cmd += ["-vn", "-threads", "2", "-i", str(source)]
                        audio_input = index
                        index += 1
                phase = float(i.get("_phase", 0))
                full = float(i.get("_full_duration", length))
                fade_in = float(i.get("fade_in", 0))
                fade_out = float(i.get("fade_out", 0))
                if kind in ("video", "image", "text"):
                    if i["type"] == "framed_video":
                        from tools.shorty3_framing import compose
                        transform = compose(i["framing"], w, h, n)
                    elif kind == "video":
                        transform = f"scale={w}:{h}:force_original_aspect_ratio=decrease,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2:color=black,setsar=1,format=rgba"
                    elif kind == "image":
                        iw = (
                            max(1, int(float(i.get("width", 0)) * factor))
                            if "width" in i
                            else -1
                        )
                        ih = (
                            max(1, int(float(i.get("height", 0)) * factor))
                            if "height" in i
                            else -1
                        )
                        transform = (
                            f"scale={iw}:{ih},"
                            if iw > 0 or ih > 0
                            else (f"scale=iw*{factor}:ih*{factor}," if preview else "")
                        ) + "format=rgba"
                    else:
                        transform = "format=rgba"
                    fades = ""
                    if fade_in:
                        fades += f",fade=t=in:st=0:d={num(fade_in)}:alpha=1"
                    if fade_out:
                        fades += f",fade=t=out:st={num(max(0, full - fade_out))}:d={num(fade_out)}:alpha=1"
                    filters.append(
                        f"[{current}:v]trim=start={trim_start}:duration={dur},setpts=PTS-STARTPTS+{num(phase)}/TB,{transform}{fades},setpts=PTS-{num(phase)}/TB+{st}/TB,fps={fps}[v{n}]"
                    )
                    move = i.get("move", {})
                    move_duration = float(move.get("duration", full))
                    origin_x = float(i.get("x", 0))
                    origin_y = float(i.get("y", 0))
                    # Text is painted at its initial coordinates on a full canvas.
                    base_x = 0 if kind in ("video", "text") else origin_x * factor
                    base_y = 0 if kind in ("video", "text") else origin_y * factor
                    dx = (float(move.get("x", origin_x)) - origin_x) * factor
                    dy = (float(move.get("y", origin_y)) - origin_y) * factor
                    progress = (
                        f"min(max((t-{st}+{num(phase)})/{num(move_duration)},0),1)"
                    )
                    xpos = f"{num(base_x)}+{num(dx)}*{progress}"
                    ypos = f"{num(base_y)}+{num(dy)}*{progress}"
                    filters.append(
                        f"[{base}][v{n}]overlay=x='{xpos}':y='{ypos}':eof_action=pass:enable='gte(t,{st})*lt(t,{num(start + length)})'[b{n}]"
                    )
                    base = f"b{n}"
                if kind == "audio" or (kind == "video" and i.get("audio", False)):
                    afades = ""
                    if fade_in:
                        afades += f",afade=t=in:st=0:d={num(fade_in)}"
                    if fade_out:
                        afades += f",afade=t=out:st={num(max(0, full - fade_out))}:d={num(fade_out)}"
                    filters.append(
                        f"[{audio_input}:a]atrim=start={num(offset)}:duration={dur},asetpts=PTS-STARTPTS+{num(phase)}/TB,aresample=48000,volume={num(i.get('volume', 1))}{afades},asetpts=PTS-STARTPTS,adelay={round(start * 1000)}:all=1[a{n}]"
                    )
                    sounds.append(f"a{n}")
                elif kind == "shape":
                    filters.append(
                        f"[{base}]drawbox=x={num(i.get('x', 0) * factor)}:y={num(i.get('y', 0) * factor)}:w={num(i.get('width', w / factor) * factor)}:h={num(i.get('height', h / factor) * factor)}:color={i.get('color', 'white')}:t=fill:enable='gte(t,{st})*lt(t,{num(start + length)})'[b{n}]"
                    )
                    base = f"b{n}"
                n += 1
        render_cwd = None
        if (
            not _audio_only
            and subtitle_track
            and subtitle_track["style"]["enabled"]
            and subtitle_track["items"]
        ):
            from tools.shorty3_subtitles import overlay

            ass = overlay(subtitle_track, scratch, o["width"], o["height"])
            filters.append(f"[{base}]{ass}[captions]")
            base = "captions"
            render_cwd = scratch
            cmd[0] = str(Path(cmd[0]).resolve())

        filters.append(
            "".join(f"[{a}]" for a in sounds)
            + f"amix=inputs={len(sounds)}:duration=first:normalize=0,atrim=duration={num(duration)}[mix]"
        )
        dest.parent.mkdir(parents=True, exist_ok=True)
        partial = dest.with_name(dest.stem + ".partial" + dest.suffix)
        if partial.exists():
            raise FileExistsError(str(partial))
        graph = ";".join(filters)
        graph_option = len(cmd)
        cmd += ["-filter_complex", graph]
        encoder = None
        if not _audio_only:
            encoder, enc_args = (
                ("ffv1", []) if _lossless else get_optimal_encoder(o.get("encoder", "cpu"))
            )
            cmd += ["-map", f"[{base}]"]
        cmd += ["-map", "[mix]", "-t", num(duration)]
        if encoder:
            cmd += ["-r", str(fps), "-c:v", encoder, *enc_args, "-pix_fmt", "yuv420p"]
        cmd += ["-c:a", "pcm_f32le" if _lossless else "aac", "-threads", "2", str(partial)]

        def command_units(command):
            return len(subprocess.list2cmdline(command).encode("utf-16-le")) // 2

        graph_in_file = len(graph) > 16000 or (os.name == "nt" and command_units(cmd) > 30000)
        if graph_in_file:
            script = Path(scratch).resolve() / "render.ffgraph"
            script.write_text(graph, encoding="utf-8")
            cmd[graph_option:graph_option + 2] = ["-/filter_complex", str(script)]
        try:

            def run_command(command):
                if os.name == "nt" and command_units(command) >= 32767:
                    raise ValueError("Commande FFmpeg trop longue pour Windows")
                child = subprocess.Popen(
                    command,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE,
                    cwd=render_cwd,
                    text=True,
                    encoding="utf-8",
                    errors="replace",
                )
                while True:
                    try:
                        _, stderr = child.communicate(timeout=0.5)
                        return subprocess.CompletedProcess(
                            command, child.returncode, stderr=stderr
                        )
                    except subprocess.TimeoutExpired:
                        if cancel_file and Path(cancel_file).exists():
                            child.terminate()
                            child.communicate()
                            raise RuntimeError("Rendu annulé")

            proc = run_command(cmd)
            if graph_in_file and proc.returncode and re.search(
                r"(?m)^(?:\[.*?\] )?Unrecognized option '/filter_complex'\.?\s*$",
                proc.stderr,
            ):
                # FFmpeg before option-file syntax used a dedicated script flag.
                partial.unlink(missing_ok=True)
                cmd[graph_option] = "-filter_complex_script"
                proc = run_command(cmd)
            if proc.returncode and encoder and encoder not in ("libx264", "ffv1"):
                partial.unlink(missing_ok=True)
                pos = cmd.index("-c:v")
                end = cmd.index("-pix_fmt", pos)
                cmd[pos + 1 : end] = ["libx264", "-preset", "veryfast", "-crf", "20"]
                proc = run_command(cmd)
            if proc.returncode:
                raise RuntimeError("FFmpeg : " + proc.stderr[-4000:])
            os.replace(partial, dest)
        finally:
            partial.unlink(missing_ok=True)
    return str(dest)


def exclusive(path, message):
    """Hold a lock that the system releases when its process stops, even after a crash."""
    lock = FileLock(str(path), timeout=0)
    try:
        lock.acquire()
    except Timeout:
        raise ValueError(message) from None
    return lock


def apply(path, new, expected, summary):
    path = Path(path).resolve()
    lock = exclusive(path.with_suffix(path.suffix + ".lock"), "Projet verrouillé")
    try:
        old = load(path)
        if old.get("revision", 0) != expected:
            raise ValueError("Conflit de révision")
        errors, _ = validate(new, path)
        if errors:
            raise ValueError("; ".join(errors))
        history = path.parent / (path.stem + ".history")
        history.mkdir(exist_ok=True)
        snapshot = history / f"{expected:08d}.json"
        if not snapshot.exists():
            save(snapshot, old)
        new["revision"] = expected + 1
        new["last_change"] = summary
        save(path, new)
        return new
    finally:
        lock.release()


def result(path, obj, state="ready", **extra):
    return {
        "contract": CONTRACT,
        "project": str(Path(path).resolve()),
        "revision": obj.get("revision", 0),
        "state": state,
        "outputs": [],
        "next_action": None,
        **extra,
    }


def main(argv=None):
    parser = argparse.ArgumentParser(prog="shorty.py project")
    sub = parser.add_subparsers(dest="action", required=True)
    q = sub.add_parser("create")
    q.add_argument("project")
    q.add_argument("--width", type=int, default=1080)
    q.add_argument("--height", type=int, default=1920)
    q.add_argument("--fps", type=int, default=30)
    for action in ("open", "validate", "words", "history"):
        q = sub.add_parser(action)
        q.add_argument("project")
    for action in ("render", "preview"):
        q = sub.add_parser(action)
        q.add_argument("project")
        q.add_argument("--output", required=True)
        q.add_argument("--preview", action="store_true")
        q.add_argument("--start", type=float)
        q.add_argument("--duration", type=float)
    q = sub.add_parser("apply")
    q.add_argument("project")
    q.add_argument("plan")
    q.add_argument("--revision", type=int, required=True)
    q.add_argument("--summary", default="Modification")
    q = sub.add_parser("restore")
    q.add_argument("project")
    q.add_argument("version", type=int)
    q.add_argument("--revision", type=int, required=True)
    q = sub.add_parser("start")
    q.add_argument("project")
    q.add_argument("--output", required=True)
    q.add_argument("--preview", action="store_true")
    q.add_argument("--start", type=float)
    q.add_argument("--duration", type=float)
    for action in ("status", "cancel", "resume"):
        q = sub.add_parser(action)
        q.add_argument("job")
    q = sub.add_parser("review")
    q.add_argument("project")
    q.add_argument("--start", type=float, required=True)
    q.add_argument("--duration", type=float, required=True)
    q.add_argument(
        "--mode", choices=["preview", "audio", "frame", "words"], default="preview"
    )
    q = sub.add_parser("import-selection", help="Rough cut only, without campaign styling")
    q.add_argument("plan")
    q.add_argument("index", type=int)
    q.add_argument("project")
    q = sub.add_parser("inspect")
    q.add_argument("project")
    q.add_argument("--start", type=float, required=True)
    q.add_argument("--duration", type=float, required=True)
    q.add_argument("--offset", type=int, default=0)
    q = sub.add_parser("bleep", help="Auditer les mots fournis sans écouter ni censurer le son")
    q.add_argument("project")
    q.add_argument("--start", type=float, required=True)
    q.add_argument("--duration", type=float, required=True)
    q.add_argument("--offset", type=int, default=0)
    q.add_argument("--limit", type=int, default=20)
    q.add_argument("--lang", choices=("fr", "en", "es"))
    q = sub.add_parser("set-text")
    q.add_argument("project")
    q.add_argument("--target", required=True)
    q.add_argument("--text", required=True)
    q.add_argument("--revision", type=int, required=True)
    q.add_argument("--dry-run", action="store_true")
    q = sub.add_parser("edit", help="Apply a JSON list of corrections in one revision")
    q.add_argument("project")
    q.add_argument("--revision", type=int, required=True)
    q.add_argument("--edits", required=True, help="JSON file containing the list of corrections")
    q.add_argument("--dry-run", action="store_true")
    q = sub.add_parser("from-clip")
    q.add_argument("project")
    q.add_argument("source")
    q.add_argument("--start", type=float, required=True)
    q.add_argument("--end", type=float, required=True)
    q.add_argument("--title")
    q.add_argument("--title-duration", type=float)
    q = sub.add_parser("update-title")
    q.add_argument("project")
    q.add_argument("--target", required=True)
    q.add_argument("--revision", type=int, required=True)
    q.add_argument("--text")
    q.add_argument("--duration", type=float)
    q = sub.add_parser("framing")
    framing = q.add_subparsers(dest="framing_action", required=True)
    for action in ("list", "track", "layout", "lock", "unlock", "restore"):
        q = framing.add_parser(action)
        q.add_argument("project")
        q.add_argument("--target", default="cut")
        if action != "list":
            q.add_argument("--revision", type=int, required=True)
        if action == "track":
            q.add_argument("--mode", choices=("solo", "duo"), required=True)
            q.add_argument("--replace", action="store_true")
        elif action == "restore":
            q.add_argument("version", type=int)
        elif action != "list":
            q.add_argument("--start", type=float, default=0)
            q.add_argument("--end", type=float)
            if action == "layout":
                q.add_argument("--mode", choices=("duo", "left", "right", "solo"), required=True)
            else:
                q.add_argument("--subject", choices=("left", "right", "solo"), required=True)
                if action == "lock":
                    q.add_argument("--x", type=float, required=True)
                    q.add_argument("--y", type=float, required=True)
    q = sub.add_parser("subtitles")
    subtitles = q.add_subparsers(dest="subtitle_action", required=True)
    for action in ("list", "generate", "replace", "edit", "style", "hide", "show", "restore"):
        q = subtitles.add_parser(action)
        q.add_argument("project")
        if action == "list":
            q.add_argument("--offset", type=int, default=0)
            q.add_argument("--limit", type=int, default=20)
        else:
            q.add_argument("--revision", type=int, required=True)
        if action == "replace":
            q.add_argument("cues")
        elif action == "edit":
            q.add_argument("--target", required=True)
            q.add_argument("--text")
            q.add_argument("--start", type=float)
            q.add_argument("--end", type=float)
        elif action == "style":
            q.add_argument("--font")
            q.add_argument("--size", type=int)
            q.add_argument("--color")
            q.add_argument("--outline-color")
            q.add_argument("--outline", type=int)
            q.add_argument("--position", choices=("top", "center", "bottom"))
            q.add_argument("--animation", choices=("none", "fade", "pop"))
            q.add_argument("--preset", choices=("simple", "bold"))
        elif action == "restore":
            q.add_argument("version", type=int)
    sub.add_parser("capabilities")
    a = parser.parse_args(argv)
    try:
        if a.action == "import-selection":
            from tools.shorty_sdk import import_selection

            response = import_selection(a.plan, a.index, a.project)
        elif a.action in ("inspect", "set-text", "bleep"):
            from tools.shorty_sdk import dispatch

            response = dispatch(**vars(a))
        elif a.action == "edit":
            from tools.shorty_sdk import LocalProject

            response = LocalProject(a.project).edit(
                load(a.edits), revision=a.revision, dry_run=a.dry_run
            )
        elif a.action in ("from-clip", "update-title"):
            from tools.shorty_sdk import LocalProject

            local = LocalProject(a.project)
            if a.action == "from-clip":
                if a.title is None and a.title_duration is not None:
                    raise ValueError("--title-duration exige --title")
                project = LocalProject.from_source(a.source, a.start, a.end)
                if a.title is not None:
                    duration = a.title_duration
                    if duration is None:
                        cut = Span(a.start, a.end)
                        duration = min(3.0, float(cut.end - cut.start))
                    project = project.with_title("title", a.title, duration=duration)
                updated = local.create(project)
            else:
                if a.text is None and a.duration is None:
                    raise ValueError("--text ou --duration est requis")
                updated = local.update_title(
                    a.target, revision=a.revision, text=a.text, duration=a.duration
                )
            response = result(local.path, updated.to_document())
        elif a.action == "framing":
            from tools.shorty_sdk import LocalProject
            local = LocalProject(a.project)
            action = a.framing_action
            if action == "track":
                local.track_faces(a.target, revision=a.revision, duo=a.mode == "duo", replace=a.replace)
            elif action == "restore":
                local.restore_framing(a.version, a.target, revision=a.revision)
            elif action != "list":
                changes = {k: getattr(a, k) for k in ("mode", "subject", "x", "y") if hasattr(a, k)}
                local.edit_framing(a.target, revision=a.revision, start=a.start, end=a.end, **changes)
            response = local.framing(a.target)
        elif a.action == "subtitles":
            from tools.shorty_sdk import LocalProject

            local = LocalProject(a.project)
            action = a.subtitle_action
            if action == "list":
                response = local.list_subtitles(offset=a.offset, limit=a.limit)
            else:
                revision = a.revision
                if action == "generate":
                    updated = local.generate_subtitles(revision=revision)
                elif action == "replace":
                    updated = local.replace_subtitles(load(a.cues), revision=revision)
                elif action == "edit":
                    updated = local.update_subtitle(
                        a.target, revision=revision, text=a.text, start=a.start, end=a.end
                    )
                elif action == "style":
                    keys = ("font", "size", "color", "outline_color", "outline",
                            "position", "animation", "preset")
                    changes = {key: getattr(a, key) for key in keys if getattr(a, key) is not None}
                    updated = local.style_subtitles(revision=revision, **changes)
                elif action == "restore":
                    updated = local.restore_subtitles(a.version, revision=revision)
                else:
                    updated = local.set_subtitles_enabled(action == "show", revision=revision)
                response = result(local.path, updated.to_document())
        elif a.action == "capabilities":
            response = {
                "contract": CONTRACT,
                "schema": SCHEMA,
                "operations": [
                    "inspect", "set-text", "edit", "import-selection",
                    "from-clip",
                    "update-title",
                    "framing list", "framing track", "framing layout",
                    "framing lock", "framing unlock", "framing restore",
                    "subtitles list",
                    "subtitles generate",
                    "subtitles replace",
                    "subtitles edit",
                    "subtitles style",
                    "subtitles hide",
                    "subtitles show",
                    "subtitles restore",
                    "create",
                    "open",
                    "validate",
                    "words",
                    "bleep",
                    "render",
                    "preview",
                    "apply",
                    "history",
                    "restore",
                    "start",
                    "status",
                    "cancel",
                    "resume",
                    "review",
                ],
                "local_only": True,
            }
        elif a.action in ("status", "cancel", "resume"):
            from tools.shorty3_jobs import control

            response = control(a.action, a.job)
        elif a.action == "start":
            from tools.shorty3_jobs import start

            response = start(a.project, a.output, a.preview, a.start, a.duration)
        elif a.action == "review":
            from tools.shorty3_review import review

            response = review(
                str(Path(a.project).resolve()), a.start, a.duration, a.mode
            )
        elif a.action == "create":
            path = Path(a.project)
            if path.exists():
                raise FileExistsError(str(path))
            obj = {
                "schema": SCHEMA,
                "revision": 0,
                "brief": {},
                "output": {"width": a.width, "height": a.height, "fps": a.fps},
                "media": [],
                "scenes": [],
                "tracks": [],
                "decisions": [],
            }
            save(path, obj)
            response = result(path, obj)
        else:
            path = Path(a.project)
            obj = load(path)
            if not isinstance(obj, dict) or obj.get("schema") != SCHEMA:
                raise ValueError("Projet shorty.project/v1 requis")
            if a.action == "open":
                response = result(path, obj, project_data=obj)
            elif a.action == "validate":
                errors, duration = validate(obj, path)
                response = result(
                    path,
                    obj,
                    "invalid" if errors else "valid",
                    errors=errors,
                    duration=duration,
                )
            elif a.action == "words":
                response = result(path, obj, words=words(obj))
            elif a.action in ("render", "preview"):
                if (a.start is None) != (a.duration is None):
                    raise ValueError(
                        "--start et --duration doivent être fournis ensemble"
                    )
                selected = (
                    window(obj, a.start, a.duration) if a.start is not None else obj
                )
                output = render(
                    selected, path, a.output, a.action == "preview" or a.preview
                )
                response = result(path, obj, "completed")
                response["outputs"] = [output]
            elif a.action == "history":
                h = path.parent / (path.stem + ".history")
                response = result(
                    path,
                    obj,
                    versions=sorted(int(x.stem) for x in h.glob("*.json"))
                    if h.exists()
                    else [],
                )
            else:
                candidate = (
                    load(a.plan)
                    if a.action == "apply"
                    else load(
                        path.parent / (path.stem + ".history") / f"{a.version:08d}.json"
                    )
                )
                obj = apply(
                    path,
                    candidate,
                    a.revision,
                    a.summary if a.action == "apply" else f"Restauration {a.version}",
                )
                response = result(path, obj)
        print(json.dumps(response, ensure_ascii=False))
        return 2 if response.get("state") == "invalid" else 0
    except (
        OSError,
        ValueError,
        KeyError,
        TypeError,
        RuntimeError,
        AttributeError,
        OverflowError,
    ) as e:
        print(
            json.dumps(
                {"contract": CONTRACT, "state": "failed", "error": str(e)},
                ensure_ascii=False,
            )
        )
        return 2


if __name__ == "__main__":
    sys.exit(main())
