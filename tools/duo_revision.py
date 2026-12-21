"""Explicit two-panel composition, with a verified parent mix and corrected ASS."""
import json
from pathlib import Path
import os
import subprocess
import tempfile
import re

from tools.engine.render_plan import DuoRevision

from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata
from tools.manifest import compute_file_digest, get_cached_file_digest, get_manifest_path, verify_export_manifest


def rectangle(values, width, height):
    if (not isinstance(values, (list, tuple)) or len(values) != 4
            or any(type(v) is not int or v < 0 or v % 2 for v in values)):
        raise ValueError("Duo crops require even nonnegative [x,y,width,height]")
    x, y, w, h = values
    if not w or not h or x + w > width or y + h > height:
        raise ValueError("Duo crop outside source")
    return tuple(values)


def resolve(spec, base, plan, destination):
    try:
        return _resolve(spec, base, plan, destination)
    except (TypeError, KeyError, AttributeError) as exc:
        raise ValueError("Invalid duo configuration or parent manifest") from exc


def _resolve(spec, base, plan, destination):
    if not isinstance(spec, dict) or set(spec) != {
        "parent", "captions", "top", "bottom", "gap", "background"
    }:
        raise ValueError("Invalid duo_revision keys")
    opts = plan.options
    if (opts["mode"] != "split" or opts["encoder"] not in ("auto", "cpu")
            or opts["enable_title"] or not opts["enable_subtitles"] or opts["sub_template"] != "simple"
            or plan.edit_plan or plan.editorial_plan or plan.preparation.micro_snap
            or any(opts[k] for k in ("watermark_path", "end_cta", "sharpen", "exposure",
                                       "video_filter", "money_sfx", "podcast_sfx", "bleep"))
            or opts["intro"] != "none" or opts["text_sfx"] != "none"):
        raise ValueError("Duo revision requires split, simple captions, no title or additional effects")
    gap, color = spec["gap"], spec["background"]
    if (type(gap) is not int or not 0 <= gap < 1920 or gap % 4
            or not isinstance(color, str) or not re.fullmatch("[0-9A-Fa-f]{6}", color)):
        raise ValueError("Invalid gap or RGB background")
    if not all(isinstance(spec[key], str) and spec[key] for key in ("parent", "captions")):
        raise ValueError("Expected paths to a parent and ASS file")
    parent = (base / spec["parent"]).resolve()
    captions = (base / spec["captions"]).resolve()
    if not parent.is_file():
        raise ValueError("Missing parent mix")
    if parent == Path(destination).resolve() or captions.suffix.lower() != ".ass":
        raise ValueError("Keep the parent export separate and supply corrected ASS")
    saved = json.loads(get_manifest_path(parent, create=False).read_text(encoding="utf8"))
    ok, reason = verify_export_manifest(parent, saved)
    if not ok:
        raise ValueError(reason)
    if not saved.get("identity_hash") or saved["source"]["sha256"] != get_cached_file_digest(plan.video):
        raise ValueError("Parent source mismatch")
    if opts["loudnorm"] != saved["render_params"].get("loudnorm", True):
        raise ValueError("Parent mix loudness policy mismatch")
    origin = saved["clip"]
    offset = round(plan.start - origin["start"], 3)
    if offset < 0 or plan.end > origin["end"] + .0005:
        raise ValueError("Requested clip outside parent mix")
    audio_meta = get_video_metadata(parent)
    if audio_meta["duration"] + .05 < offset + plan.end - plan.start:
        raise ValueError("Parent mix too short")
    if not audio_meta["has_audio"]:
        raise ValueError("Parent has no audio")
    meta = get_video_metadata(plan.video)
    size = meta["width"], meta["height"]
    return DuoRevision(str(parent), saved["export"]["sha256"], offset, str(captions),
                       compute_file_digest(captions), rectangle(spec["top"], *size),
                       rectangle(spec["bottom"], *size), gap, color)


def render(plan, destination):
    """Keep filter syntax internal. Only a fixed, local filename enters the graph."""
    duo = plan.duo
    height = (1920 - duo.gap) // 2

    def panel(rect):
        x, y, w, h = rect
        return f"crop={w}:{h}:{x}:{y},scale=1080:{height}:flags=bicubic,setsar=1"

    graph = (
        f"[0:v]split=2[l][r];[l]{panel(duo.top)},"
        f"pad=1080:{height + duo.gap}:0:0:color=0x{duo.background}[u];"
        f"[r]{panel(duo.bottom)}[d];[u][d]vstack,ass=captions.ass[v]"
    )
    destination = Path(destination).resolve()
    destination.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.TemporaryDirectory(dir=destination.parent) as folder:
        stage = Path(folder) / "clip.mp4"
        sub = Path(folder) / "captions.ass"
        sub.write_bytes(Path(duo.captions).read_bytes())
        if compute_file_digest(sub) != duo.captions_hash:
            raise ValueError("ASS changed during render preparation")
        args = [
            str(Path(get_ffmpeg_exe()).resolve()), "-nostdin", "-hide_banner", "-loglevel", "error",
            "-ss", str(plan.start), "-i", str(Path(plan.video).resolve()),
            "-ss", str(duo.audio_start), "-i", duo.parent, "-t", str(plan.end - plan.start),
            "-filter_complex", graph, "-map", "[v]", "-map", "1:a:0", "-c:v", "libx264",
            "-preset", "veryfast", "-crf", "19", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-b:a", "192k", "-movflags", "+faststart", str(stage),
        ]
        proc = subprocess.run(args, cwd=folder, capture_output=True)
        if proc.returncode:
            raise RuntimeError(proc.stderr.decode("utf8", errors="replace")[-1500:])
        if compute_file_digest(duo.parent) != duo.parent_hash:
            raise ValueError("Parent changed during rendering")
        os.replace(stage, destination)
