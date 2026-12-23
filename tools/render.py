"""Turn a montage into a clip. Every decision is already taken."""
import os
from pathlib import Path
from uuid import uuid4

from tools.clip_files import prepare
from tools.engine.montage import Montage
from tools.ffmpeg import encode, get_optimal_encoder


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
            from tools.drawn_captions import burn_montage

            style = montage.captions.style
            print(f"[Shorty] Incrustation des sous-titres ({style})", flush=True)
            try:
                burn_montage(montage, str(base.resolve()), str(part.resolve()))
            except Exception as error:
                print(f"[Shorty] {error}", flush=True)
                raise RuntimeError(f"Échec du rendu des sous-titres {style}.") from error
        if not part.is_file() or part.stat().st_size == 0:
            raise RuntimeError("Le moteur n’a pas produit de vidéo exploitable.")
        os.replace(part, output)
    finally:
        part.unlink(missing_ok=True)
        if not keep_intermediates:
            for path in (*files, *([base] if base else [])):
                path.unlink(missing_ok=True)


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
