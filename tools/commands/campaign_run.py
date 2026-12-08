"""Run the local stages of a campaign and persist the editorial handoffs."""
import json
import re
import sys
import traceback
from contextlib import redirect_stderr, redirect_stdout
from math import ceil
from pathlib import Path
from urllib.parse import urlsplit

from filelock import FileLock

from tools.campaign import load_campaign_profile
from tools.editorial_plan import COMPOSED_CAPTION_STYLES
from tools.ffmpeg import get_video_metadata, run_ffmpeg
from tools.qa import audit_exports_folder


def _save(path, data):
    temporary = path.with_suffix(".tmp")
    temporary.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    temporary.replace(path)


def _acquire(source, folder):
    parsed = urlsplit(source)
    if parsed.scheme in {"http", "https"}:
        from tools.downloader import download_youtube_video

        folder.mkdir(parents=True, exist_ok=True)
        video = Path(download_youtube_video(source, folder, max_height=720, subtitles=False))
    else:
        from tools.cli import resolve_video_path

        video = Path(resolve_video_path(source))
    metadata = get_video_metadata(video)
    if min(metadata["width"], metadata["height"], metadata["duration"]) <= 0:
        raise ValueError("Média source incomplet.")
    run_ffmpeg(["-v", "error", "-xerror", "-i", video, "-map", "0:v:0",
                "-map", "0:a:0?", "-t", "1", "-f", "null", "-"])
    return str(video.resolve())


def _set_stage(job, stage, persist):
    job["stage"] = stage
    job["result"] = {"status": "in_progress", "stage": stage}
    persist()


def _failure(error, stage):
    lines = [line.strip() for line in str(error).splitlines() if line.strip()]
    return {"status": "failed", "stage": stage, "error_type": type(error).__name__,
            "message": lines[0] if lines else type(error).__name__,
            "details": lines[-8:]}


def _advance(job, folder, profile, target, persist):
    from tools.cli import build_parser
    from tools.curation import autofix_curated_plan, load_curated_plan
    from tools.manifest import get_cached_file_digest

    command = build_parser()
    campaign = profile["_file_path"]
    pack = folder / "curation"
    plan = pack / "plan.json"
    if not job.get("video") or not Path(job["video"]).is_file():
        _set_stage(job, "download", persist)
        job["video"] = _acquire(job["source"], folder / "media")
        persist()
    video = job["video"]

    if not (pack / "request.json").is_file():
        _set_stage(job, "analysis", persist)
        args = command.parse_args(["analyze", video, "--campaign", campaign, "--count", str(target)])
        args.curation_directory = pack
        args.func(args)
    if not plan.is_file():
        return {"status": "curation_requested", "prompt": str(pack / "curator_prompt.md"),
                "view": str(pack / "curation_view.md"), "plan": str(plan)}

    _set_stage(job, "validation", persist)
    request = json.loads((pack / "request.json").read_text(encoding="utf-8"))
    if request["source_sha256"] != get_cached_file_digest(video):
        raise ValueError("La source a changé depuis sa préparation.")
    review = autofix_curated_plan(plan_path=plan, video_path=video, write_back=True,
                                   min_duration=profile.get("min_duration"),
                                   max_duration=profile.get("max_duration"))
    if not review["valid_after_fix"]:
        diagnostics = [d["code"] for d in review["remaining_diagnostics"][:6]]
        return {"status": "curation_requested", "plan": str(plan),
                "prompt": str(pack / "curator_prompt.md"), "diagnostics": diagnostics}
    clips, _ = load_curated_plan(plan, video, minimum=profile.get("min_duration") or 0,
                                  maximum=profile.get("max_duration") or float("inf"))
    style = profile.get("sub_template") or "simple"
    if style in COMPOSED_CAPTION_STYLES and not all(clip.get("_editorial_plan") for clip in clips):
        aliases = {"kinetic_stack": "kinetic", "belmar_stack": "kinetic",
                   "editorial_hybrid": "editorial", "editorial_cinema": "editorial", "motion_broll": "motion", "broll": "motion", "typo_broll": "motion"}
        _set_stage(job, "captions", persist)
        args = command.parse_args(["prepare-captions", str(plan), "--video", video,
                                   "--style", aliases.get(style, style), "--json"])
        result = args.func(args)
        return {"status": "captions_requested", "prompt": result["director_prompt_path"],
                "plan": str(plan)}

    output = folder / "clips"
    _set_stage(job, "render", persist)
    args = command.parse_args(["batch", video, "--campaign", campaign, "--clips", str(plan),
                               "--out-dir", str(output), "--workers", "1", "--skip-existing"])
    args.campaign_run = True
    args.prefix = folder.name
    args.func(args)
    _set_stage(job, "qa", persist)
    report = audit_exports_folder(output, campaign)
    expected = {f"{folder.name}_{i:03d}.mp4" for i in range(1, len(clips) + 1)}
    ready = {item["name"] for item in report["clips"] if item["passed"]} & expected
    qa_errors = {item["name"]: item["errors"] for item in report["clips"]
                 if item["name"] in expected and not item["passed"]}
    return {"qa_errors": qa_errors, "status": "completed" if ready == expected else "qa_failed",
            "ready": len(ready), "expected": len(expected), "missing_or_invalid": sorted(expected - ready),
            "output": str(output), "exports": [str(output / name) for name in sorted(ready)]}


def read_campaign_words(args):
    from math import isfinite

    from tools.boundary import load_all_words

    if not (isfinite(args.start) and isfinite(args.end) and 0 <= args.start < args.end):
        raise ValueError("La fenêtre de lecture des mots est invalide.")
    request = Path(args.request)
    data = json.loads(request.read_text(encoding="utf-8"))
    transcript = request.parent / data["transcript_path"]
    if not transcript.is_file():
        raise FileNotFoundError(transcript)
    words = [[word["start"], word["end"], word["word"]] for word in load_all_words(transcript)
             if word["start"] < args.end and word["end"] > args.start]
    print(json.dumps({"columns": ["start", "end", "word"], "words": words}, ensure_ascii=False))


def _run_root(run_id):
    if not re.fullmatch(r"[A-Za-z0-9][A-Za-z0-9_-]*", run_id):
        raise ValueError("L’identifiant du lot doit contenir des lettres, chiffres, tirets ou underscores.")
    return Path("output", run_id).resolve()


def campaign_status(args):
    root = _run_root(args.run_id)
    state = json.loads((root / ".campaign.json").read_text(encoding="utf-8"))
    jobs = [{"source": i, "stage": job.get("stage"),
             **job.get("result", {"status": "pending"})}
            for i, job in enumerate(state["jobs"], 1)]
    print(json.dumps({"run_id": args.run_id, "target": state["target"],
                      "ready": sum(job.get("ready", 0) for job in jobs),
                      "sources": jobs, "log": str(root / ".campaign.log")}, ensure_ascii=False))


def run_campaign(args):
    profile = load_campaign_profile(args.profile)
    root = _run_root(args.run_id)
    rules = profile.get("rules") or {}
    if isinstance(rules, dict) and rules.get("watermark_required"):
        watermark = profile.get("watermark")
        file = watermark.get("file") if isinstance(watermark, dict) else watermark
        if not file or not Path(file).is_file():
            raise ValueError("Le profil exige un filigrane. Renseignez le fichier dans le profil.")
    root.mkdir(parents=True, exist_ok=True)
    state_path = root / ".campaign.json"
    with FileLock(str(root / ".campaign.lock"), timeout=0):
        if state_path.is_file():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if state["profile"] != profile["_file_path"]:
                raise ValueError("Ce lot appartient à un autre profil de campagne.")
            if args.source and args.source != [job["source"] for job in state["jobs"]]:
                known = [job["source"] for job in state["jobs"]]
                if args.source[:len(known)] != known or len(set(args.source)) != len(args.source):
                    raise ValueError("Conservez les sources déjà enregistrées dans le même ordre.")
                state["jobs"].extend({"source": source} for source in args.source[len(known):])
            if args.count is not None:
                if args.count < 1:
                    raise ValueError("--count doit être positif.")
                state["target"] = args.count
        else:
            sources = list(dict.fromkeys(args.source or profile.get("source_urls") or []))
            if not sources or not args.count or args.count < 1:
                raise ValueError("Pour créer un lot, fournissez --source (ou source_urls dans le profil) et --count.")
            state = {"profile": profile["_file_path"], "target": args.count,
                     "jobs": [{"source": source} for source in sources]}
        _save(state_path, state)
        results = []
        with (root / ".campaign.log").open("a", encoding="utf-8") as log:
            with redirect_stdout(log), redirect_stderr(log):
                for index, job in enumerate(state["jobs"], 1):
                    folder = root / f"source_{index:02d}"
                    try:
                        remaining = max(1, state["target"] - sum(item.get("ready", 0) for item in results))
                        result = _advance(job, folder, profile, ceil(remaining / (len(state["jobs"]) - index + 1)),
                                          lambda: _save(state_path, state))
                    except (Exception, SystemExit) as error:
                        traceback.print_exc()
                        result = _failure(error, job.get("stage"))
                    job["result"] = result
                    _save(state_path, state)
                    results.append({"source": index, **result})
    ready = sum(result.get("ready", 0) for result in results)
    statuses = {result["status"] for result in results}
    status = ("failed" if statuses & {"failed", "qa_failed"} else
              "awaiting_decisions" if statuses & {"curation_requested", "captions_requested"} else
              "completed" if ready >= state["target"] else "incomplete")
    exports = [path for result in results for path in result.get("exports", [])]
    print(json.dumps({"status": status, "ready": ready, "target": state["target"],
                      "exports": exports, "sources": results, "log": str(root / ".campaign.log")},
                     ensure_ascii=False))
    if status == "failed":
        sys.exit(1)
    if status == "incomplete":
        sys.exit(2)
