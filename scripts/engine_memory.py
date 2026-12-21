"""Profile allocations traced by Python, independently of the FFmpeg process."""
import argparse
import json
from pathlib import Path
import tempfile
import time
import tracemalloc

from engine_bench import inspect_media
from tools.kinetic_subtitles import KineticSubtitleRenderer, KineticPlanner


def main():
    cli = argparse.ArgumentParser()
    cli.add_argument("source", type=Path)
    args = cli.parse_args()
    root = Path("output/engine-bench")
    root.mkdir(parents=True, exist_ok=True)
    dest = Path(tempfile.mkdtemp(dir=root.resolve())) / "kinetic.mp4"
    text = "Le temps passe et chaque seconde compte pour cette dernière chanson"
    words = [dict(word=w, start=i * .4, end=i * .4 + .35) for i, w in enumerate(text.split())]
    plan = KineticPlanner().plan_from_words_deterministic(words)
    renderer = KineticSubtitleRenderer(fps=24, layout_mode="full")
    tracemalloc.start()
    t = time.perf_counter()
    ok = renderer.render_overlay(str(args.source), str(dest), plan, duration=5,
                                 preferred_encoder="cpu")
    elapsed = time.perf_counter() - t
    peak = tracemalloc.get_traced_memory()[1]
    tracemalloc.stop()
    if not ok:
        raise RuntimeError("Overlay failed")
    stats = dict(seconds=elapsed, peak_python_mib=peak / 2**20, decoded=inspect_media(dest))
    print(dest, stats)
    dest.with_suffix(".json").write_text(json.dumps(stats), encoding="utf-8")


if __name__ == "__main__":
    main()
