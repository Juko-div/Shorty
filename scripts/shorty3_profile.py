"""Report observed wall time and sampled parent + child RSS for a five-second edit."""

import json
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter, sleep

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "temp/shorty3-tools"))
import psutil


def measure(plan, action, start=31.0, out=None):
    cmd = [
        sys.executable,
        "-X",
        "utf8",
        "shorty.py",
        "project",
        action,
        str(plan),
        "--start",
        str(start),
        "--duration",
        "5",
    ]
    if out:
        cmd += ["--output", str(out)]
    begin = perf_counter()
    p = subprocess.Popen(cmd, cwd=ROOT, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    root = psutil.Process(p.pid)
    rss = 0
    while p.poll() is None:
        try:
            sample = 0
            for child in [root, *root.children(recursive=True)]:
                try:
                    sample += child.memory_info().rss
                except psutil.NoSuchProcess:
                    continue
            rss = max(rss, sample)
        except psutil.NoSuchProcess:
            break
        sleep(0.1)
    raw, err = p.communicate()
    if p.returncode:
        raise RuntimeError((raw + err).decode("utf8", errors="replace")[-1400:])
    data = json.loads(raw)
    return {
        "requested_encoder": json.loads(plan.read_text("utf-8"))["output"]["encoder"],
        "mode": action,
        "cache_hit": data.get("cached"),
        "seconds": round(perf_counter() - begin, 3),
        "sampled_rss_mib": round(rss / 2**20, 1),
    }


if __name__ == "__main__":
    home = ROOT / "output/shorty3_validation"
    path = home / "pilote/projet.json"
    project = json.loads(path.read_text("utf-8"))
    results = []
    with tempfile.TemporaryDirectory(dir=home) as scratch:
        for m in project["media"]:
            m["path"] = str(path.parent / m["path"])
        plan = Path(scratch) / "bench.json"
        for encoder in ["qsv", "cpu"]:
            project["output"]["encoder"] = encoder
            plan.write_text(json.dumps(project), encoding="utf8")
            results.append(
                measure(plan, "render", out=Path(scratch) / (encoder + ".mp4"))
            )
            if encoder == "qsv":
                for _ in range(3):
                    results.append(measure(plan, "review"))
    print(json.dumps(results))
    (home / "performances.json").write_text(
        json.dumps(results, indent=2), encoding="utf8"
    )
