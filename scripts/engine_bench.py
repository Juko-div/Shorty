"""Local real-media benchmark. Each run gets a new directory, never the original project."""
import argparse
import hashlib
import json
import sys
import time
import tempfile
from pathlib import Path

import av

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from tools import shorty3 as api
from tools.shorty3_review import review


def inspect_media(path):
    result = {}
    for kind in ("video", "audio"):
        digest = hashlib.sha256()
        count = 0
        with av.open(str(path)) as src:
            for frame in src.decode(**{kind: 0}):
                digest.update(str(frame.pts * frame.time_base).encode())
                digest.update(frame.to_ndarray().tobytes())
                count += getattr(frame, "samples", 1)
        result[kind] = [count, digest.hexdigest()]
    return result


def timed(fn, n):
    times = []
    for _ in range(n):
        start = time.perf_counter()
        fn()
        times.append(round(time.perf_counter() - start, 4))
    return times


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("--start", type=float, default=31)
    parser.add_argument("--runs", type=int, default=3)
    args = parser.parse_args()
    original = api.load(args.project)
    parent = Path("output/engine-bench")
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=parent)).resolve()
    print(root, flush=True)
    stats = {}
    stats["window_1000"] = timed(lambda: [api.window(original, args.start, 5) for _ in range(1000)], 3)
    cut = api.window(original, args.start, 5)
    for asset in cut["media"]:
        asset["path"] = str((args.project.resolve().parent / asset["path"]).resolve())
    cut["output"].update(encoder="cpu", scene_cache=False)
    cut["revision"] = 0
    cut.pop("scenes", None)
    cut["tracks"].append({"id": "titles", "items": [
        {"id": "t1", "type": "text", "text": "Le dernier 1 %", "x": 100, "y": 120,
         "font_size": 64, "start": 0, "duration": 2, "color": "white"}]})
    doc = root / "project.json"
    api.save(doc, cut)
    stats["preview"] = timed(lambda: review(doc, 0, 5), 4)
    stats["audio_review"] = timed(lambda: review(doc, 0, 5, "audio"), 2)
    stats["render"] = []
    for i in range(args.runs):
        out = root / f"render{i}.mp4"
        stats["render"].extend(timed(lambda: api.render(cut, doc, out), 1))
        observed = inspect_media(out)
        if observed != stats.setdefault("decoded", observed):
            raise RuntimeError("Non-deterministic decoded output")
    api.save(root / "metrics.json", stats)
    print(json.dumps(stats))


if __name__ == "__main__":
    main()
