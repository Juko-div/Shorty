"""Turn a montage into a clip. Every decision is already taken."""
import os
import time
from pathlib import Path
from uuid import uuid4

from tools.clip_files import prepare
from tools.engine.montage import Montage
from tools.ffmpeg import encode, get_optimal_encoder, run_ffmpeg


def render(montage: Montage, output: Path, workspace: Path, keep_intermediates: bool = False) -> None:
    """Write the clip beside its destination, then put it in place only when it is complete."""
    name = uuid4().hex
    part = output.with_name(f".{output.stem}.{name}.part.mp4")
    files = []
    try:
        montage, files = prepare(montage, workspace, f"{output.stem}_{name}")
        _encode(montage, part)
        if not part.is_file() or part.stat().st_size == 0:
            raise RuntimeError("Le moteur n’a pas produit de vidéo exploitable.")
        deliver(part, output)
    finally:
        part.unlink(missing_ok=True)
        if not keep_intermediates:
            for path in files:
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
    files = []
    try:
        montage, files = prepare(montage, folder, uuid4().hex)
        graph = montage.graph()
        picture, sound, filters = graph.video, graph.audio, [graph.text]
        before = ["-ss", f"{montage.start:.3f}", "-t", f"{montage.duration:.3f}", *graph.inputs]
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
        run_ffmpeg(["-y", *before, "-filter_complex", ";".join(filters), "-map", "[small]", "-fps_mode", "passthrough",
                    "-frames:v", len(moments), "-q:v", "3", folder / "picture_%02d.jpg",
                    "-map", sound, "-t", f"{last:.3f}", "-f", "null", "-"])
        return [_named(folder / f"picture_{number:02d}.jpg", time) for number, time in enumerate(moments, 1)
                if (folder / f"picture_{number:02d}.jpg").is_file()]
    finally:
        for path in files:
            path.unlink(missing_ok=True)


def _named(picture, time):
    return picture.replace(picture.with_name(f"{picture.stem}_{time:.2f}s.jpg"))


def _encode(montage, target):
    graph, duration = montage.graph(), f"{montage.duration:.3f}"
    graph.picture(f"{graph.video}format=yuv420p", "v")
    encoder = get_optimal_encoder(montage.encoder)
    print(f"[Shorty] ⚡ Encodeur : {encoder[0]}")
    encode(["-y", "-ss", f"{montage.start:.3f}", "-t", duration, *graph.inputs,
            *(["-filter_complex_threads", "2"] if montage.planned else []), "-filter_complex", graph.text,
            "-map", graph.video, "-map", graph.audio, "-t", duration],
           encoder,
           [*(["-r", montage.output_fps] if montage.output_fps else []), "-c:a", "aac", "-b:a", "192k",
            "-movflags", "+faststart", "-shortest", str(target.resolve())],
           spare=["-preset", "veryfast", "-crf", "20"], cpu_threads=3 if montage.planned else None)
