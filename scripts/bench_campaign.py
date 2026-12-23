"""Compare actual campaign batch inputs and decoded output in isolated local folders."""
import argparse
import contextlib
import ctypes
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from bench_media import inspect_media
from tools import batch, cli
from tools.manifest import get_manifest_path
from tools.qa import audit_export_clip


def peak_mib():
    if not hasattr(ctypes, "windll"):
        return None
    counters = (ctypes.c_size_t * 12)()
    size = 80 if ctypes.sizeof(ctypes.c_size_t) == 8 else 40
    if ctypes.windll.psapi.GetProcessMemoryInfo(ctypes.c_void_p(-1), ctypes.byref(counters), size):
        return counters[1 if ctypes.sizeof(ctypes.c_size_t) == 8 else 2] / 2**20
    return None


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("source_dir", type=Path, help="Existing source_NN with approved curation")
    parser.add_argument("--index", type=int, default=1)
    parser.add_argument("--reference", type=Path, help="Previous benchmark folder for strict comparison")
    args = parser.parse_args()
    source = args.source_dir.resolve()
    plan = source / "curation/plan.json"
    video = json.loads(plan.read_text(encoding="utf8"))["source_path"]
    profile = source.parent / ".campaign-profile.json"
    parent = Path("output/engine-bench")
    parent.mkdir(exist_ok=True, parents=True)
    root = Path(tempfile.mkdtemp(dir=parent.resolve()))
    print(root, flush=True)
    command = ["batch", video, "--campaign", str(profile), "--clips", str(plan),
               "--clip-index", str(args.index), "--encoder", "cpu", "--workers", "1",
               "--skip-existing", "--out-dir", str(root)]
    stats = {}
    with (root / "run.log").open("w", encoding="utf8") as log, contextlib.redirect_stdout(log):
        for step in ("render", "resume"):
            options = batch.BatchRequest.read(cli.build_parser().parse_args(command))
            options.campaign_run = True
            options.prefix = source.name
            t = time.perf_counter()
            # Never clean the user's temp directory during a benchmark.
            with patch.object(batch, "check_and_clean_on_video_switch"), patch.object(
                batch, "cut_and_reframe", wraps=batch.cut_and_reframe
            ) as cutter:
                result = batch.render_batch(options)
            stats[step] = round(time.perf_counter() - t, 3)
            if result["render_errors"] or cutter.call_count != int(step == "render"):
                raise RuntimeError(f"Unexpected batch result. See {log.name}")
            if step == "render":
                params = dict(cutter.call_args.kwargs)
                params.pop("output_path")
                (root / "params.json").write_text(json.dumps(params, default=str), encoding="utf8")
                stats["peak_python_process_mib"] = peak_mib()
            record, = result["records"]
        out = Path(record["file"])
        qa = audit_export_clip(out, expected_mode=options.mode)
        stats["qa"] = [qa["passed"], qa["errors"], qa["warnings"]]
        stats["decoded"] = inspect_media(out)
        data = json.loads(get_manifest_path(out).read_text(encoding="utf8"))
        data["render_params"].pop("render_library_sha256", None)
        data["metadata"].pop("preparation_hash", None)
        stats["decisions"] = {k: data[k] for k in ("source", "clip", "render_params", "assets", "metadata")}
    (root / "result.json").write_text(json.dumps(stats), encoding="utf8")
    print({k: v for k, v in stats.items() if k != "decisions"}, flush=True)
    if args.reference:
        baseline = json.loads((args.reference / "result.json").read_text(encoding="utf8"))
        differences = [k for k in ("decisions", "decoded", "qa") if stats[k] != baseline[k]]
        def inputs(directory):
            return json.loads((directory / "params.json").read_text(encoding="utf8"))
        if inputs(root) != inputs(args.reference):
            differences.append("renderer inputs")
        if differences:
            raise RuntimeError("Regression in " + ", ".join(differences))
        print("Reference matched")


if __name__ == "__main__":
    main()
