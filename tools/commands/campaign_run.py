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

from tools.campaign import campaign_sources, get_campaign_path, load_campaign_profile
from tools.campaign_rules import campaign_rules, write_checklist
from tools.decide import people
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
        video = Path(download_youtube_video(source, folder))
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


INTEGRITY_CODES = {"FILE_TOO_SMALL", "METADATA_UNREADABLE", "PROBE_FAILED"}
DURATION_CODES = {"DURATION_INVALID", "DURATION_TOO_SHORT", "DURATION_TOO_LONG"}
# Lots commencés avant l'enregistrement des codes. Ne pas compléter : utiliser les codes.
_MESSAGES_BEFORE_CODES = (
    ("Fichier vidéo anormalement petit", "FILE_TOO_SMALL"), ("Métadonnées vidéo illisibles", "METADATA_UNREADABLE"),
    ("Impossible de lire les métadonnées", "METADATA_UNREADABLE"), ("Échec du contrôle audio/vidéo", "PROBE_FAILED"),
    ("Durée", "DURATION_INVALID"),
)


def _codes_before_codes(qa_errors):
    return {name: [code for message in messages for start, code in _MESSAGES_BEFORE_CODES if message.startswith(start)]
            for name, messages in qa_errors.items()}


def _integrity_retries(qa_codes):
    return {name for name, codes in qa_codes.items()
            if INTEGRITY_CODES.intersection(codes) and DURATION_CODES.isdisjoint(codes)}


def _transcription_failures(pack):
    """Services that should have given the words of this source, and did not."""
    try:
        request = json.loads((pack / "request.json").read_text(encoding="utf-8"))
        return json.loads((pack / request["transcript_path"]).read_text(encoding="utf-8")).get("provider_failures") or []
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return []


def _advance(job, folder, profile, target, persist, *, refresh=False):
    from tools.batch import BatchRequest, render_batch, write_batch_publication
    from tools.commands.curate import AnalysisRequest, cmd_analyze
    from tools.curation import autofix_curated_plan, load_curated_plan
    from tools.manifest import get_cached_file_digest

    campaign = profile["_file_path"]
    pack = folder / "curation"
    plan = pack / "plan.json"
    if "retry_exports" not in job:
        job["retry_exports"] = sorted(_integrity_retries(
            _codes_before_codes(job.get("result", {}).get("qa_errors", {}))))
    if not job.get("video") or not Path(job["video"]).is_file():
        _set_stage(job, "download", persist)
        job["video"] = _acquire(job["source"], folder / "media")
        persist()
    video = job["video"]

    if not (pack / "request.json").is_file():
        _set_stage(job, "analysis", persist)
        cmd_analyze(AnalysisRequest(video, campaign=campaign, count=target, curation_directory=pack))
    curation_request = {
        "status": "curation_requested", "prompt": str(pack / "curator_prompt.md"),
        "view": str(pack / "curation_view.md"), "request": str(pack / "request.json"),
        "plan": str(plan), "rules": campaign_rules(profile),
    }
    fallen = _transcription_failures(pack)
    if fallen:
        curation_request["transcription"] = f"{', '.join(fallen)} n'a pas répondu. Les mots viennent d'un autre service : vérifier les noms et les temps."
    wanted = profile.get("people_first") or []
    if wanted:  # A step of its own, only for the campaigns that name people.
        _set_stage(job, "people", persist)
        unknown = people.missing(video, wanted)
        curation_request["people"] = {"board": people.load(video)["board"], "first": wanted, "to_name": unknown}
        if unknown and plan.is_file():
            return {**curation_request, "status": "people_requested",
                    "todo": f"Regarder la planche, puis : shorty.py people \"{video}\" --name NUMERO=NOM. Reprendre ensuite le lot."}
        if not unknown:
            people.tell(video, first=wanted)
    if not plan.is_file():
        return curation_request

    _set_stage(job, "validation", persist)
    request = json.loads((pack / "request.json").read_text(encoding="utf-8"))
    if request["source_sha256"] != get_cached_file_digest(video):
        raise ValueError("La source a changé depuis sa préparation.")
    try:
        decision = json.loads(plan.read_text(encoding="utf-8"))
    except (OSError, ValueError) as error:
        return {**curation_request, "diagnostics": [{"code": "PLAN_UNREADABLE", "message": str(error)}]}
    reviewer = decision.get("reviewer") if isinstance(decision, dict) else None
    if (not isinstance(reviewer, dict) or reviewer.get("role") != "shortform-curator"
            or not str(reviewer.get("name") or "").strip() or decision.get("status") != "approved"):
        return {**curation_request, "diagnostics": [{"code": "PLAN_NOT_APPROVED",
                "message": "Le curateur doit approuver et signer le plan avant le rendu."}]}
    review = autofix_curated_plan(plan_path=plan, video_path=video, write_back=True,
                                   min_duration=profile.get("min_duration"),
                                   max_duration=profile.get("max_duration"))
    if not review["valid_after_fix"]:
        diagnostics = []
        for issue in review["remaining_diagnostics"]:
            if issue.get("severity") == "warning":
                continue
            index = issue.get("clip_index")
            diagnostics.append({"clip": index + 1 if index is not None else None,
                                "code": issue["code"], "message": issue["message"]})
        return {**curation_request, "diagnostics": diagnostics[:6]}
    clips, _ = load_curated_plan(plan, video, minimum=profile.get("min_duration") or 0,
                                  maximum=profile.get("max_duration") or float("inf"))
    seen_bounds = {}
    duplicates = []
    for index, clip in enumerate(clips, 1):
        bounds = (round(clip["start"], 3), round(clip["end"], 3))
        if bounds in seen_bounds:
            duplicates.append({"clip": index, "code": "DUPLICATE_CLIP",
                               "message": f"Mêmes bornes que le clip {seen_bounds[bounds]}. Choisissez un autre passage."})
        else:
            seen_bounds[bounds] = index
    if duplicates:
        return {**curation_request, "diagnostics": duplicates[:6]}

    output = folder / "clips"
    retry_exports = set(job["retry_exports"])
    previous_duration_rejections = {
        tuple(entry["bounds"]): entry["errors"]
        for entry in job.get("duration_blocks", [])
    }
    duration_blocked = {}
    clip_bounds = {}
    for i, clip in enumerate(clips, 1):
        name = f"{folder.name}_{i:03d}.mp4"
        clip_bounds[name] = (clip["start"], clip["end"])
        if clip_bounds[name] in previous_duration_rejections:
            duration_blocked[i] = previous_duration_rejections[clip_bounds[name]]
    _set_stage(job, "render", persist)
    request = BatchRequest(video, str(plan), campaign=campaign, out_dir=str(output), prefix=folder.name, workers=1, skip_existing=not refresh,
                           campaign_run=True, retry_exports=retry_exports, duration_blocked=duration_blocked)
    batch = render_batch(request)
    rendered = {Path(item["file"]).name: item for item in batch["records"]}
    render_errors = {f"{folder.name}_{i:03d}.mp4": error for i, error in batch["render_errors"].items()}
    expected = {f"{folder.name}_{i:03d}.mp4" for i in range(1, len(clips) + 1)}
    _set_stage(job, "qa", persist)
    blocked_names = {f"{folder.name}_{i:03d}.mp4": errors for i, errors in duration_blocked.items()}
    report = audit_exports_folder(
        output, campaign, include_names=expected & rendered.keys(),
        captions_for_qa={name: item["caption"] for name, item in rendered.items()},
        expected_mode=request.mode,
        probe_cache=output / ".manifests" / "probes",
    )
    ready = {item["name"] for item in report["clips"] if item["passed"]}
    write_batch_publication(output, batch["title"], Path(video).stem, request.mode, request.sub_template,
                            [item for name, item in rendered.items() if name in ready])
    qa_errors = {**blocked_names, **{item["name"]: item["errors"] for item in report["clips"] if not item["passed"]}}
    # A blocked clip was not rendered again: its recorded duration rejection still applies.
    failures = {name: [("DURATION_INVALID", message) for message in errors] for name, errors in blocked_names.items()}
    failures.update({item["name"]: list(zip(item["error_codes"], item["errors"]))
                     for item in report["clips"] if not item["passed"]})
    qa_codes = {name: [code for code, _ in found] for name, found in failures.items()}
    job["retry_exports"] = sorted(_integrity_retries(qa_codes) | (retry_exports & render_errors.keys()))
    duration_rejections = {name: [message for code, message in found if code in DURATION_CODES]
                           for name, found in failures.items() if DURATION_CODES.intersection(qa_codes[name])}
    job["duration_blocks"] = [{"bounds": clip_bounds[name], "errors": errors}
                              for name, errors in duration_rejections.items()]
    checklist = write_checklist(folder / "checklist.md", profile, [
        (f"{folder.name}_{i:03d}.mp4", clip["start"], clip["end"], clip.get("hook_title") or "sans titre") for i, clip in enumerate(clips, 1)])
    doubts = {item["name"]: item["warnings"] for item in report["clips"] if item.get("warnings")}
    return {"qa_errors": qa_errors, "render_errors": render_errors, **({"warnings": doubts} if doubts else {}), "checklist": checklist,
            "duration_rejections": duration_rejections,
            "status": "completed" if ready == expected else "qa_failed",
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
    root = _run_root(args.run_id)
    root.mkdir(parents=True, exist_ok=True)
    state_path = root / ".campaign.json"
    with FileLock(str(root / ".campaign.lock"), timeout=0):
        if state_path.is_file():
            state = json.loads(state_path.read_text(encoding="utf-8"))
            if args.profile != state.get("profile_argument"):
                selected = get_campaign_path(args.profile)
                if selected is None or str(selected.resolve()) != state["profile"]:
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
            profile = load_campaign_profile(args.profile)
            sources = list(dict.fromkeys(args.source or campaign_sources(profile)))
            if not sources or not args.count or args.count < 1:
                raise ValueError("Pour créer un lot, indiquez des sources de campagne et --count.")
            state = {"profile": profile["_file_path"], "profile_argument": args.profile,
                     "target": args.count, "jobs": [{"source": source} for source in sources]}
        snapshot = root / ".campaign-profile.json"
        if not state_path.is_file() or not snapshot.is_file():
            if state_path.is_file():
                profile = load_campaign_profile(args.profile)
                state["profile_argument"] = args.profile
            if profile.get("color") is not None:  # The snapshot is read from another folder.
                from tools.decide.extras import read_color

                profile["color"] = read_color(profile["color"], Path(profile["_file_path"]).parent)
            _save(snapshot, {key: value for key, value in profile.items() if key != "_file_path"})
        profile = load_campaign_profile(str(snapshot))
        rules = profile.get("rules") or {}
        if isinstance(rules, dict) and rules.get("watermark_required"):
            watermark = profile.get("watermark")
            file = watermark.get("file") if isinstance(watermark, dict) else watermark
            if not file or not Path(file).is_file():
                raise ValueError("Filigrane obligatoire manquant. Vérifiez le chemin du profil du lot.")
        _save(state_path, state)
        results = []
        with (root / ".campaign.log").open("a", encoding="utf-8", buffering=1) as log:  # Written line by line: it tells where the lot is.
            with redirect_stdout(log), redirect_stderr(log):
                for index, job in enumerate(state["jobs"], 1):
                    folder = root / f"source_{index:02d}"
                    try:
                        remaining = max(1, state["target"] - sum(item.get("ready", 0) for item in results))
                        result = _advance(job, folder, profile, ceil(remaining / (len(state["jobs"]) - index + 1)),
                                          lambda: _save(state_path, state), refresh=getattr(args, "refresh", False))
                    except (Exception, SystemExit) as error:
                        traceback.print_exc()
                        result = _failure(error, job.get("stage"))
                    job["result"] = result
                    _save(state_path, state)
                    results.append({"source": index, **result})
    ready = sum(result.get("ready", 0) for result in results)
    statuses = {result["status"] for result in results}
    status = ("failed" if statuses & {"failed", "qa_failed"} else
              "awaiting_decisions" if statuses & {"curation_requested", "people_requested"} else
              "completed" if ready >= state["target"] else "incomplete")
    exports = [path for result in results for path in result.get("exports", [])]
    print(json.dumps({"status": status, "ready": ready, "target": state["target"],
                      "exports": exports, "sources": results, "log": str(root / ".campaign.log")},
                     ensure_ascii=False))
    if status == "failed":
        sys.exit(1)
    if status == "incomplete":
        sys.exit(2)
