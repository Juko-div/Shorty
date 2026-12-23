"""Exercise campaign batch resume with real CPU renders and a local JSON3 fixture."""
import argparse
from contextlib import redirect_stderr, redirect_stdout
import hashlib
import json
from pathlib import Path
import re
import shutil
import tempfile
import time
from unittest.mock import patch

from bench_campaign import batch, cli, peak_mib
from tools import campaign_render, cutter
from tools.manifest import get_manifest_path
from tools.qa import audit_export_clip
from tools.transcriber import parse_youtube_json3


class BenchmarkInterruption(Exception):
    pass


def write_json(path, data):
    path.write_text(json.dumps(data, indent=2), encoding="utf-8")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fixture(root, original, captions):
    video = root / original.name
    shutil.copyfile(original, video)
    transcript = root / "transcript.json"
    track = re.search(r"\.([a-z]{2,3})(?:-[a-z0-9]+)*-orig\.json3$", captions.name, re.IGNORECASE)
    data = parse_youtube_json3(captions, language=track[1].lower() if track else None)
    write_json(transcript, data)
    clips = [
        {"start": start, "end": start + 3, "title": f"Resume test {index}",
         "caption": f"Caption for clip {index}"}
        for index, start in enumerate((10, 30, 50), 1)
    ]
    return video, transcript, clips


def snapshot(exports):
    return {
        export.name: {"mp4": digest(export), "manifest": digest(get_manifest_path(export)),
                      "mtime_ns": export.stat().st_mtime_ns}
        for export in sorted(exports.glob("*.mp4"))
    }


def run_phase(command, exports, interrupt=False):
    calls = []
    real_cut = batch.cut_and_reframe
    real_prepare = campaign_render.prepare

    def track_cut(**kwargs):
        output = Path(kwargs["output_path"]).name
        started = time.perf_counter()
        result = real_cut(**kwargs)
        calls.append({"file": output, "seconds": round(time.perf_counter() - started, 3)})
        return result

    def track_prepare(*args, **kwargs):
        if interrupt and len(calls) == 2:
            raise BenchmarkInterruption
        return real_prepare(*args, **kwargs)

    options = batch.BatchRequest.read(cli.build_parser().parse_args(command))
    options.campaign_run = True
    started = time.perf_counter()
    result = None
    with patch.object(batch, "check_and_clean_on_video_switch"), patch.object(
        cutter, "DEFAULT_TEMP_DIR", exports.parent
    ), patch.object(batch, "cut_and_reframe", track_cut), patch.object(
        campaign_render, "prepare", side_effect=track_prepare
    ) as preparation:
        try:
            result = batch.render_batch(options)
        except BenchmarkInterruption:
            if not interrupt:
                raise
    return dict(seconds=round(time.perf_counter() - started, 3), cutter_calls=calls,
                preparation_attempts=preparation.call_count, batch=result, exports=snapshot(exports))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("video", type=Path)
    parser.add_argument("json3", type=Path)
    args = parser.parse_args()
    previews = batch.DEFAULT_PREVIEWS_DIR.resolve()
    previews.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="shorty-resume-", dir=previews))
    print(root, flush=True)
    video, transcript, plan = fixture(root, args.video, args.json3)
    plan_path = root / "plan.json"
    write_json(plan_path, plan)
    exports = root / "exports"
    command = ["batch", str(video), "--clips", str(plan_path), "--out-dir", str(exports),
               "--preview-legacy", "--transcript", str(transcript), "--skip-existing", "--encoder", "cpu", "--workers", "1",
               "--mode", "crop_card_title", "--no-subs", "--no-loudnorm"]
    phases = {}
    with (root / "run.log").open("w", encoding="utf-8") as log, redirect_stdout(log), redirect_stderr(log):
        for phase in ("interrupted", "resumed", "identical", "title_changed", "caption_changed", "damaged"):
            print(phase, flush=True)
            if phase == "title_changed":
                plan[1]["title"] = "Revised test title"
                write_json(plan_path, plan)
            if phase == "caption_changed":
                plan[1]["caption"] = "Revised publication caption"
                write_json(plan_path, plan)
            if phase == "damaged":
                # Corrupt only the benchmark's copy, leaving the valid manifest in place.
                damaged = exports / "exports_003.mp4"
                with damaged.open("r+b") as stream:
                    stream.truncate(damaged.stat().st_size // 2)
            phases[phase] = run_phase(command, exports, interrupt=phase == "interrupted")
            write_json(root / "result.json", phases)
        qa = {path.name: audit_export_clip(path, expected_mode="crop_card_title")
              for path in sorted(exports.glob("*.mp4"))}

    interrupted, resumed, identical, revised, captioned, repaired = phases.values()
    first, second, third = (f"exports_{i:03d}.mp4" for i in range(1, 4))
    report = dict(source=str(args.video.resolve()), json3=str(args.json3.resolve()),
                  phases=phases, peak_python_process_mib=peak_mib(), qa=qa)
    expected = [[first, second], [third], [], [second], [], [third]]
    actual = [[call["file"] for call in step["cutter_calls"]] for step in phases.values()]
    checks = {
        "cutter_calls": actual == expected,
        "interrupted": interrupted["batch"] is None and set(interrupted["exports"]) == {first, second},
        "intact_on_resume": all(interrupted["exports"][name] == resumed["exports"][name] for name in (first, second)),
        "identical_exports": resumed["exports"] == identical["exports"],
        "title_only_replaces_second": (
            all(identical["exports"][name] == revised["exports"][name] for name in (first, third))
            and identical["exports"][second]["mp4"] != revised["exports"][second]["mp4"]
        ),
        "caption_changes_metadata_only": (
            revised["exports"] == captioned["exports"]
            and captioned["batch"]["records"][1]["caption"] == "Revised publication caption"
        ),
        "damaged_export_replaced": (
            all(captioned["exports"][name] == repaired["exports"][name] for name in (first, second))
            and captioned["exports"][third]["mp4"] == repaired["exports"][third]["mp4"]
        ),
        "batch_complete": all(not step["batch"]["render_errors"] and len(step["batch"]["records"]) == 3
                              for step in (resumed, identical, revised, captioned, repaired)),
        "qa": len(qa) == 3 and all(item["passed"] for item in qa.values()),
    }
    report["checks"] = checks
    write_json(root / "result.json", report)
    print(json.dumps({"checks": checks, "cutter_calls": actual}))
    return int(not all(checks.values()))


if __name__ == "__main__":
    raise SystemExit(main())
