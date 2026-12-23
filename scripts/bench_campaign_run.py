"""Real campaign resume benchmark using only a synthetic local MP4 and transcript."""
import argparse
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import tempfile
import time
from unittest.mock import patch

from bench_resume import digest, write_json
from tools import batch as batches, campaign_render, cli, cutter, downloader
from tools.commands import campaign_run, curate
from tools.curation import autofix_curated_plan, load_curated_plan
from tools.ffmpeg import run_ffmpeg
from tools.manifest import get_manifest_path, verify_export_manifest

NAMES = tuple(f"source_01_{i:03d}.mp4" for i in (1, 2, 3))
FIRST, SECOND, THIRD = NAMES
BOUNDS = ((0.5, 2.5), (3, 5), (5.5, 7.5))
TITLE = "Prisme violet revise"
CAPTION = "TEST Legende corrigee uniquement"
FAULT = "TEST panne locale de publication du manifeste"


class InterruptedAfterTwo(BaseException):
    """Simulate a process interruption outside campaign exception handling."""


def read(path, default=None):
    return json.loads(path.read_text(encoding="utf-8")) if path.is_file() else default


def fixture(root):
    source, transcript, profile = (root / name for name in ("fixture.mp4", "provided.json", "profile.json"))
    run_ffmpeg(["-v", "error", "-f", "lavfi", "-i", "testsrc2=size=270x480:rate=24:duration=8",
                "-f", "lavfi", "-i", "sine=frequency=440:sample_rate=48000:duration=8",
                "-c:v", "libx264", "-preset", "ultrafast", "-pix_fmt", "yuv420p",
                "-c:a", "aac", "-shortest", source])
    segments = []
    for (start, end), color in zip(BOUNDS, ("vert", "violet", "jaune")):
        text = f"Voici un prisme {color}."
        words = [{"word": word, "start": round(start + 0.02 + index * 0.45, 3),
                  "end": round(start + 0.42 + index * 0.45, 3)}
                 for index, word in enumerate(text.split())]
        segments.append(dict(start=start, end=end, text=text, words=words))
    write_json(transcript, dict(language="fr", timebase="source", duration=8, segments=segments,
                                text=" ".join(segment["text"] for segment in segments)))
    write_json(profile, dict(id="test-campaign-resume", name="TEST Shorty Campaign",
                             genre="auto", default_mode="crop_card_title", framing_focus="scene",
                             sub_template="simple", min_duration=1.5, max_duration=2.5,
                             caption_lines=["TEST publication locale"]))
    return source, transcript, profile


def approve_fixture(path):
    request = read(path.parent / "request.json")
    plan = {k: request[k] for k in ("source_path", "source_sha256", "transcript_path",
                                    "transcript_sha256", "timebase")}
    plan.update(schema_version="shorty.curation/v1", status="approved",
                reviewer={"role": "shortform-curator", "name": "TEST synthetic fixture only"},
                clips=[dict(start=start, end=end, hook_title=f"Prisme {color}", title_duration=1,
                            selection_method="semantic_subagent", closure_kind="complete",
                            requires_external_context=False, cuts_required_response=False,
                            title_reason="TEST", local_idea="TEST", payoff="TEST", ending_reason="TEST")
                       for (start, end), color in zip(BOUNDS, ("vert", "violet", "jaune"))])
    write_json(path, plan)
    validation = autofix_curated_plan(path, request["source_path"], write_back=True)
    if not validation["valid_after_fix"]:
        raise RuntimeError(f"Invalid synthetic plan: {validation['remaining_diagnostics']}")
    load_curated_plan(path, request["source_path"])


def snapshot(exports):
    files = {}
    for export in sorted(exports.glob("*.mp4")):
        manifest = get_manifest_path(export, create=False)
        proof = read(manifest)
        files[export.name] = dict(mp4=digest(export), manifest=digest(manifest) if proof else None,
                                  mtime_ns=export.stat().st_mtime_ns,
                                  proved=bool(proof and verify_export_manifest(export, proof)[0]))
    records = read(exports / ".manifests" / "captions_ready_to_post.json", [])
    posts = exports / "POSTS.md"
    return dict(files=files, records={Path(row["file"]).name: row for row in records},
                posts=posts.read_text(encoding="utf-8") if posts.is_file() else "")


def run_phase(args, exports, phase):
    calls, failures, results = [], [], []
    real_cut, real_prepare = batches.cut_and_reframe, campaign_render.prepare
    real_replace, real_qa = Path.replace, campaign_run.audit_exports_folder
    proof_path = get_manifest_path(exports / THIRD, create=False)

    def cut(**kwargs):
        output = Path(kwargs["output_path"]).resolve()
        if output.parent != exports or output.name not in NAMES:
            raise AssertionError(f"Out-of-scope export: {output}")
        start = time.perf_counter()
        try:
            return real_cut(**kwargs)
        finally:
            calls.append(dict(file=output.name, seconds=round(time.perf_counter() - start, 3)))

    def prepare(*args, **kwargs):
        if phase == "interrupted" and len(calls) == 2:
            raise InterruptedAfterTwo
        return real_prepare(*args, **kwargs)

    def replace(staging, target):
        if phase == "manifest_failed" and Path(target) == proof_path:
            failures.append(dict(staged_exists=staging.is_file(), export_exists=(exports / THIRD).is_file()))
            raise OSError(FAULT)
        return real_replace(staging, target)

    def qa(*args, **kwargs):
        result = real_qa(*args, **kwargs)
        results.extend(result["clips"])
        return result

    stdout = io.StringIO()
    start, code = time.perf_counter(), 0
    with (redirect_stdout(stdout), patch.object(batches, "cut_and_reframe", cut),
          patch.object(campaign_render, "prepare", prepare), patch.object(Path, "replace", replace),
          patch.object(campaign_run, "audit_exports_folder", qa)):
        try:
            args.func(args)
        except InterruptedAfterTwo:
            code = None
        except SystemExit as error:
            code = error.code
    return dict(seconds=round(time.perf_counter() - start, 3), calls=calls, failure=failures, qa=results,
                code=code, result=json.loads(stdout.getvalue()) if stdout.getvalue().strip() else None,
                state=read(exports.parents[1] / ".campaign.json"), **snapshot(exports))


def checks(phases, frozen):
    stop, resumed, same, title, caption, repaired, failed, recovered = phases.values()
    complete = resumed, same, title, caption, repaired, recovered

    def published(step, names):
        return (set(step["records"]) == set(names)
                and {name for name in NAMES if name in step["posts"]} == set(names)
                and all(step["records"][name]["caption"] in step["posts"] for name in names))

    def ready(step):
        return {Path(name).name for name in step["result"]["exports"]}

    return {
        "expected_render_calls": [[c["file"] for c in p["calls"]] for p in phases.values()]
        == [[FIRST, SECOND], [THIRD], [], [SECOND], [], [THIRD], [THIRD], [THIRD]],
        "interrupted_after_two": (
            stop["code"] is None and set(stop["files"]) == {FIRST, SECOND}
            and all(file["proved"] for file in stop["files"].values()) and published(stop, ())
            and stop["state"]["jobs"][0]["result"] == dict(status="in_progress", stage="render")
        ),
        "resume_preserves_two_exports": all(stop["files"][n] == resumed["files"][n] for n in (FIRST, SECOND)),
        "identical_resume": resumed["files"] == same["files"],
        "title_replaces_only_second": (
            all(same["files"][n] == title["files"][n] for n in (FIRST, THIRD))
            and same["files"][SECOND]["mp4"] != title["files"][SECOND]["mp4"]
            and title["records"].get(SECOND, {}).get("title") == TITLE
        ),
        "caption_updates_publication_only": (
            title["files"] == caption["files"]
            and CAPTION in caption["records"].get(SECOND, {}).get("caption", "") and CAPTION in caption["posts"]
        ),
        "damaged_export_repaired": (
            all(caption["files"][n] == repaired["files"][n] for n in (FIRST, SECOND))
            and repaired["files"][THIRD]["proved"]
            and caption["files"][THIRD]["mp4"] == repaired["files"][THIRD]["mp4"]
        ),
        "no_delivery_without_manifest": (
            failed["code"] == 1 and failed["result"]["status"] == "failed"
            and failed["failure"] == [dict(staged_exists=True, export_exists=True)]
            and not failed["files"][THIRD]["proved"] and failed["files"][THIRD]["manifest"] is None
            and failed["result"]["sources"][0]["missing_or_invalid"] == [THIRD]
            and FAULT in json.dumps(failed["result"]["sources"][0]["render_errors"])
            and ready(failed) == {FIRST, SECOND} and published(failed, (FIRST, SECOND))
        ),
        "safe_recovery_after_manifest_failure": (
            all(repaired["files"][n] == failed["files"][n] == recovered["files"][n] for n in (FIRST, SECOND))
            and recovered["files"][THIRD]["proved"]
        ),
        "frozen_profile_preserved": frozen["name"] == "TEST Shorty Campaign"
        and all("TEST Shorty Campaign" in p["posts"] for p in complete),
        "qa_and_publication_complete": all(
            step["code"] == 0 and step["result"]["status"] == "completed"
            and step["result"]["ready"] == step["result"]["target"] == 3
            and ready(step) == set(NAMES) and published(step, NAMES)
            and {row["name"] for row in step["qa"] if row["passed"]} == set(NAMES)
            and all(file["proved"] for file in step["files"].values())
            for step in complete
        ),
    }


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare-only", action="store_true",
                        help="Prepare and validate the fixture without rendering campaign clips")
    options = parser.parse_args(argv)
    parent = Path("output").resolve()
    parent.mkdir(exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix="shorty-campaign-run-", dir=parent))
    print(root, flush=True)
    work, exports = root / "temp", root / "source_01" / "clips"
    work.mkdir()
    source, transcript, profile = fixture(root)
    source_digest, transcript_digest = digest(source), digest(transcript)
    real_batch = batches.render_batch

    def supplied(*, video_path, output_json, **kwargs):
        if Path(video_path).resolve() != source or Path(output_json).resolve().parent != work:
            raise AssertionError("Out-of-scope transcription request")
        data = read(transcript)
        write_json(output_json, data)
        return data

    def batch(args):
        if options.prepare_only:
            raise AssertionError("No campaign renders in prepare-only mode")
        args.encoder = "cpu"
        return real_batch(args)

    def blocked_download(*args, **kwargs):
        raise AssertionError("The benchmark must never download media")

    def phase(name, *extra):
        arguments = cli.build_parser().parse_args(["campaign", "run", str(profile), root.name, *extra])
        return run_phase(arguments, exports, name)

    with (patch.object(cli, "check_and_clean_on_video_switch"),
          patch.object(cutter, "DEFAULT_TEMP_DIR", work), patch.object(cli, "DEFAULT_TEMP_DIR", work), patch.object(batches, "DEFAULT_TEMP_DIR", work),
          patch.object(curate, "DEFAULT_TEMP_DIR", work), patch.object(cli, "process_video_to_transcript", supplied),
          patch.object(downloader, "download_youtube_video", blocked_download),
          patch.object(cli, "download_youtube_video", blocked_download), patch.object(batches, "render_batch", batch), patch.object(batches, "check_and_clean_on_video_switch")):
        handoff = phase("handoff", "--source", str(source), "--count", "3")
        response = handoff["result"]
        if not response or response["status"] != "awaiting_decisions":
            raise RuntimeError(f"Expected a curation handoff: {response}")
        plan_path = Path(response["sources"][0]["plan"]).resolve()
        if plan_path.parent != root / "source_01" / "curation":
            raise AssertionError(f"Out-of-scope plan: {plan_path}")
        approve_fixture(plan_path)
        frozen = root / ".campaign-profile.json"
        report_path = root / "result.json"
        phases = {}
        report = dict(handoff=handoff, test_plan=str(plan_path), frozen_profile=str(frozen), phases=phases)
        write_json(report_path, report)
        if options.prepare_only:
            print(json.dumps(dict(result=str(report_path), prepared=True)))
            return 0

        write_json(profile, dict(read(profile), name="CHANGED fixture profile", min_duration=6))
        for name in ("interrupted", "resumed", "identical", "title_changed", "caption_changed",
                     "damaged", "manifest_failed", "manifest_recovered"):
            if name in ("title_changed", "caption_changed"):
                plan = read(plan_path)
                key, value = ("hook_title", TITLE) if name == "title_changed" else ("caption_hook", CAPTION)
                plan["clips"][1][key] = value
                write_json(plan_path, plan)
            elif name == "damaged":
                damaged = exports / THIRD
                with damaged.open("r+b") as stream:
                    stream.truncate(damaged.stat().st_size // 2)
            elif name == "manifest_failed":
                get_manifest_path(exports / THIRD, create=False).unlink()
            phases[name] = phase(name)
            write_json(report_path, report)

    report["checks"] = checks(phases, read(frozen))
    report["checks"]["inputs_unchanged"] = (digest(source), digest(transcript)) == (source_digest, transcript_digest)
    write_json(report_path, report)
    print(json.dumps(dict(result=str(report_path), checks=report["checks"])))
    return int(not all(report["checks"].values()))


if __name__ == "__main__":
    raise SystemExit(main())
