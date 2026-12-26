"""Turn a montage into a clip. Every decision is already taken."""
import os
import time
from dataclasses import replace
from pathlib import Path
from uuid import uuid4

from tools.clip_files import prepare
from tools.engine.montage import Montage
from tools.ffmpeg import encode, get_optimal_encoder, run_ffmpeg


def render(montage: Montage, output: Path, workspace: Path, keep_intermediates: bool = False) -> None:
    """Write the clip beside its destination, then put it in place only when it is complete."""
    name = uuid4().hex
    part = output.with_name(f".{output.stem}.{name}.part.mp4")
    files, base = [], None
    try:
        montage, files = prepare(montage, workspace, f"{output.stem}_{name}")
        base = workspace / f"base_{output.stem}_{name}.mp4" if montage.captions else None
        _encode(montage, base or part)
        if montage.captions:
            _draw_captions(montage, base, part)
        if not part.is_file() or part.stat().st_size == 0:
            raise RuntimeError("Le moteur n’a pas produit de vidéo exploitable.")
        deliver(part, output)
    finally:
        part.unlink(missing_ok=True)
        if not keep_intermediates:
            for path in (*files, *([base] if base else [])):
                path.unlink(missing_ok=True)


def deliver(part, output):
    """Put a finished clip in place. On Windows another program can hold a new file for a moment: wait up to 15 s."""
    for attempt in range(31):
        try:
            return os.replace(part, output)
        except PermissionError:
            if attempt == 30:
                raise
            time.sleep(0.5)


def preview(montage: Montage, folder: Path, moments=(), excerpt=None) -> list[Path]:
    """Look at a clip without rendering it whole: pictures at some moments, or an excerpt (start, duration).

    The effects are those of the clip, computed from its start, so what is shown is what will be rendered.
    """
    last = sum(excerpt) if excerpt else max(moments) + 0.2
    name, base, files = uuid4().hex, None, []
    try:
        montage, files = prepare(montage, folder, name)
        if montage.captions:  # They are drawn over an encoded clip, which can stop after the last picture.
            base, drawn = folder / f"base_{name}.mp4", folder / f"drawn_{name}.mp4"
            files += [base, drawn]
            montage = replace(montage, duration=min(montage.duration, last), encoder="cpu")
            _encode(montage, base)
            _draw_captions(montage, base, drawn)
            before, picture, sound = ["-i", drawn], "[0:v]", "0:a?"
        else:
            graph = montage.graph()
            picture, sound = graph.video, graph.audio
            before = ["-ss", f"{montage.start:.3f}", "-t", f"{montage.duration:.3f}", *graph.inputs]
        filters = [] if montage.captions else [graph.text]
        if excerpt:
            output = folder / "excerpt.mp4"
            filters.append(f"{picture}scale=540:-2,format=yuv420p[small]")
            encode(["-y", *before, "-filter_complex", ";".join(filters), "-map", "[small]", "-map", sound],
                   ("libx264", ["-preset", "ultrafast", "-crf", "23"]),
                   ["-ss", f"{excerpt[0]:.3f}", "-t", f"{excerpt[1]:.3f}", "-c:a", "aac", "-movflags", "+faststart", output])
            return [output]
        found = "+".join(f"gte(t,{time:.3f})*lt(prev_selected_t,{time:.3f})" for time in moments[1:])
        first = f"isnan(prev_selected_t)*gte(t,{moments[0]:.3f})"
        filters.append(f"{picture}select='{first}{'+' + found if found else ''}',scale=540:-2[small]")
        silent = [] if montage.captions else ["-map", sound, "-t", f"{last:.3f}", "-f", "null", "-"]
        run_ffmpeg(["-y", *before, "-filter_complex", ";".join(filters), "-map", "[small]", "-fps_mode", "passthrough",
                    "-frames:v", len(moments), "-q:v", "3", folder / "picture_%02d.jpg", *silent])
        return [_named(folder / f"picture_{number:02d}.jpg", time) for number, time in enumerate(moments, 1)
                if (folder / f"picture_{number:02d}.jpg").is_file()]
    finally:
        for path in files:
            path.unlink(missing_ok=True)


def _named(picture, time):
    return picture.replace(picture.with_name(f"{picture.stem}_{time:.2f}s.jpg"))


def _draw_captions(montage, base, output):
    from tools.drawn_captions import burn_montage

    style = montage.captions.style
    print(f"[Shorty] Incrustation des sous-titres ({style})", flush=True)
    try:
        burn_montage(montage, str(base.resolve()), str(output.resolve()))
    except Exception as error:
        print(f"[Shorty] {error}", flush=True)
        raise RuntimeError(f"Échec du rendu des sous-titres {style}.") from error


def _encode(montage, target):
    graph, duration = montage.graph(), f"{montage.duration:.3f}"
    graph.picture(f"{graph.video}format=yuv420p", "v")
    if montage.captions:  # Nearly lossless: the clip is encoded again with its captions.
        encoder = "libx264", ["-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p"]
    else:
        encoder = get_optimal_encoder(montage.encoder)
    print(f"[Shorty] ⚡ Encodeur : {encoder[0]}")
    encode(["-y", "-ss", f"{montage.start:.3f}", "-t", duration, *graph.inputs,
            *(["-filter_complex_threads", "2"] if montage.planned else []), "-filter_complex", graph.text,
            "-map", graph.video, "-map", graph.audio, "-t", duration],
           encoder,
           [*(["-r", montage.output_fps] if montage.output_fps else []), "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest", str(target.resolve())],
           spare=["-preset", "veryfast", "-crf", "20"], cpu_threads=3 if montage.planned else None)
