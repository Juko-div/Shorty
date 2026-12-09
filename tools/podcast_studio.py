"""Local FastAPI workbench for comparing real podcast previews."""

from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path
from threading import Lock
from time import perf_counter
import traceback
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from pydantic import BaseModel, Field

from tools.boundary import load_all_words
from tools.curation import file_digest, load_curated_plan
from tools.curation_guard import validate_curated_plan_strict
from tools.ffmpeg import get_video_metadata

ROOT = Path(__file__).resolve().parents[1]
PREFERRED = ("Men_Explain_Why_They’re_Tired_of_Dating_Let_Him_Mansplain.mp4", "greg_lav_iced_coffee_hour.mp4")


class PreviewRequest(BaseModel):
    source: str
    start: float = Field(ge=0, le=24 * 3600)
    duration: float = Field(ge=5, le=60)


class CuratedPreviewRequest(BaseModel):
    source: str
    clip: str


class Review(BaseModel):
    hook: int = Field(ge=1, le=5)
    content: int = Field(ge=1, le=5)
    pacing: int = Field(ge=1, le=5)
    framing: int = Field(ge=1, le=5)
    speakers: int = Field(ge=1, le=5)
    publishable: bool
    notes: str = Field(default="", max_length=2000)


def create_app(
    input_dir=ROOT / "input",
    output_dir=ROOT / "experiments" / "previews" / "podcast-studio",
    curation_dir=ROOT / "campaigns" / "curation",
    gallery_exports=ROOT / "output",
    gallery_previews=None,
):
    input_dir, output_dir, curation_dir = (Path(p).resolve() for p in (input_dir, output_dir, curation_dir))
    app = FastAPI(title="Shorty · Revue podcast")
    executor = ThreadPoolExecutor(max_workers=1)
    lock = Lock()
    active = set()
    jobs_by_revision = {}

    def catalog():
        files = [p for p in input_dir.glob("*") if p.is_file() and p.suffix.lower() in (".mp4", ".mov", ".webm")]
        files.sort(key=lambda p: (PREFERRED.index(p.name) if p.name in PREFERRED else len(PREFERRED), p.name.casefold()))
        return {hashlib.sha256(p.name.encode()).hexdigest()[:16]: p for p in files}

    def directory(job):
        if len(job) != 32 or any(c not in "0123456789abcdef" for c in job):
            raise HTTPException(404, "Aperçu inconnu")
        return output_dir / job

    def write(target, data):
        staging = target.with_suffix(".part")
        staging.write_text(json.dumps(data, ensure_ascii=False, indent=2), encoding="utf-8")
        staging.replace(target)

    def render(record, source, approved=None):
        from tools.cutter import cut_and_reframe
        from tools.podcast import prepare_podcast
        from tools.reframer import extract_audio_waveform_segment
        from tools.transcriber import transcribe_audio

        folder = directory(record["id"])
        state = folder / "report.json"
        tick = perf_counter()
        try:
            start, end = record["start"], record["end"]
            if approved:
                from tools.manifest import get_manifest_path

                plan_path, transcript, campaign = approved
                digest, index = record["editorial"]["id"].rsplit(":", 1)
                if file_digest(plan_path) != digest:
                    raise ValueError("Le plan approuvé a changé avant le rendu.")
                batch_dir = folder / "batch"
                command = [sys.executable, str(ROOT / "shorty.py"), "batch", str(source),
                           "--clips", str(plan_path), "--clip-index", str(int(index) + 1),
                           "--out-dir", str(batch_dir)]
                if campaign:
                    command.extend(["--campaign", campaign])
                with (folder / "render.log").open("w", encoding="utf-8") as log:
                    subprocess.run(command, cwd=ROOT, stdout=log, stderr=subprocess.STDOUT, check=True)
                outputs = list(batch_dir.glob("*.mp4"))
                if len(outputs) != 1:
                    raise ValueError("Le rendu approuvé doit produire un seul clip.")
                output = outputs[0]
                manifest = json.loads(get_manifest_path(output).read_text(encoding="utf-8"))
                plan = manifest["clip"].get("edit_plan") or {}
                start, end = manifest["clip"]["start"], manifest["clip"]["end"]
                import os
                import shutil

                preview = folder / "preview.mp4"
                try:
                    os.link(output, preview)
                except OSError:
                    shutil.copy2(output, preview)
                words = [w for w in load_all_words(transcript) if w["end"] > start and w["start"] < end]
                text = [{"start": max(0, group[0]["start"] - start), "end": min(end, group[-1]["end"]) - start,
                         "text": " ".join(w["word"] for w in group)}
                        for i in range(0, len(words), 12) if (group := words[i:i+12])]
            else:
                transcript, text = {}, []
                audio = extract_audio_waveform_segment(source, start, end - start)
                if audio is not None:
                    try:
                        speech = transcribe_audio(audio, model_size="small", beam_size=2)
                        transcript["words"] = [
                            {**word, "start": word["start"] + start, "end": word["end"] + start}
                            for segment in speech["segments"] for word in segment["words"]
                        ]
                        text = [{k: segment[k] for k in ("start", "end", "text")}
                                for segment in speech["segments"]]
                    except (OSError, RuntimeError, ValueError):
                        pass
                _, _, plan = prepare_podcast(source, start, end, transcript, record,
                                             align=False, captions=False)
                write(state, {**record, "status": "rendering", "plan": plan})
                cut_and_reframe(source, start, end, output_path=folder / "preview.mp4", mode="full",
                                enable_subtitles=False, enable_title=False, snap_boundaries=False, edit_plan=plan)
            write(state, {**record, "start": start, "end": end, "status": "ready", "plan": plan,
                          "transcript": text,
                          "preview_url": f"/api/previews/{record['id']}/video",
                          "timing": {"total": round(perf_counter() - tick, 2)}})
        except Exception as exc:
            traceback.print_exc()
            write(state, {**record, "status": "error", "message": str(exc)})
        finally:
            with lock:
                active.discard(record["id"])

    from tools.studio_gallery import install_gallery

    install_gallery(app, gallery_exports, gallery_previews or output_dir.parent, output_dir / ".gallery-reviews", catalog)

    @app.get("/", include_in_schema=False)
    def page():
        return FileResponse(Path(__file__).with_name("podcast_studio.html"))

    @app.get("/api/sources")
    def sources():
        return [{"id": key, "name": path.stem, "url": f"/api/sources/{key}/video"} for key, path in catalog().items()]

    @app.get("/api/sources/{key}/video")
    def source_video(key: str):
        path = catalog().get(key)
        if path is None:
            raise HTTPException(404, "Source inconnue")
        return FileResponse(path)

    def approved_selection(source):
        folder = curation_dir / source.stem
        choices = (folder / "plan.studio.json", folder / "plan.json")
        plan = next((path for path in choices if path.is_file()), None)
        if plan is None:
            return {"status": "awaiting_curator", "clips": []}, None
        try:
            revision = file_digest(plan)
            report = validate_curated_plan_strict(plan, video_path=source)
            if not report["valid"] or report["plan_quality_score"] < 80:
                diagnostics = list(dict.fromkeys(item["code"] for item in report["diagnostics"]))
                return {"status": "needs_review", "clips": [], "diagnostics": diagnostics,
                        "score": report["plan_quality_score"]}, None
            clips, transcript_path = load_curated_plan(plan, source)
            transcript = json.loads(transcript_path.read_text(encoding="utf-8"))
            plan_data = json.loads(plan.read_text(encoding="utf-8"))
            request_file = plan.parent / plan_data.get("request_path", "request.json")
            request_data = json.loads(request_file.read_text(encoding="utf-8")) if request_file.is_file() else {}
            campaign = request_data.get("campaign")
            campaign = campaign.get("id") if isinstance(campaign, dict) else campaign
            if campaign and (Path(campaign).name != campaign
                             or not (ROOT / "campaigns" / (campaign + ".json")).is_file()):
                campaign = None
            if file_digest(plan) != revision:
                raise ValueError("Le plan a changé pendant la lecture.")
        except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
            return {"status": "needs_review", "clips": [], "message": str(exc)}, None
        items = [
            {"id": f"{revision}:{index}", "start": float(clip["start"]), "end": float(clip["end"]),
             "title": clip["hook_title"], "idea": clip["local_idea"], "payoff": clip["payoff"],
             "hook_evidence": clip.get("hook_evidence"), "payoff_at": clip.get("payoff_at"),
             "ending_reason": clip["ending_reason"]}
            for index, clip in enumerate(clips)
        ]
        return {"status": "approved", "clips": items, "score": report["plan_quality_score"]}, (plan, transcript, campaign)

    @app.get("/api/sources/{key}/curation")
    def curation(key: str):
        source = catalog().get(key)
        if source is None:
            raise HTTPException(404, "Source inconnue")
        selection, _ = approved_selection(source)
        return selection

    def enqueue(key, source, meta, start, end, editorial=None, approved=None, revision=None):
        with lock:
            previous = jobs_by_revision.get(revision)
            if previous:
                previous_path = directory(previous)
                previous_report = previous_path / "report.json"
                if previous_report.is_file():
                    known = json.loads(previous_report.read_text(encoding="utf-8"))
                    if previous in active or (known["status"] == "ready" and (previous_path / "preview.mp4").is_file()):
                        return known
                jobs_by_revision.pop(revision, None)
            if active:
                raise HTTPException(409, "Un aperçu est déjà en cours sur ce PC.")
            job = uuid4().hex
            path = directory(job)
            path.mkdir(parents=True)
            record = {"id": job, "source": key, "name": source.stem, "status": "analyzing",
                      "start": start, "end": end, "width": meta["width"], "height": meta["height"]}
            if editorial:
                record["editorial"] = editorial
            write(path / "report.json", record)
            active.add(job)
            if revision:
                jobs_by_revision[revision] = job
            executor.submit(render, record, source, approved)
        return record

    @app.post("/api/curated-previews", status_code=202)
    def create_curated_preview(request: CuratedPreviewRequest):
        source = catalog().get(request.source)
        if source is None:
            raise HTTPException(404, "Source inconnue")
        selection, approved = approved_selection(source)
        clip = next((item for item in selection["clips"] if item["id"] == request.clip), None)
        if clip is None:
            raise HTTPException(409, "La sélection a changé ou doit être validée. Recharge les clips.")
        meta = get_video_metadata(source)
        if clip["end"] > meta["duration"] + 0.01:
            raise HTTPException(409, "La fin approuvée dépasse la durée de la vidéo.")
        from tools.podcast import MONTAGE_VERSION

        campaign = approved[2]
        profile = ROOT / "campaigns" / (campaign + ".json") if campaign else None
        source_info = source.stat()
        revision = (request.source, clip["id"], MONTAGE_VERSION, source_info.st_size,
                    source_info.st_mtime_ns, file_digest(profile) if profile else None)
        return enqueue(request.source, source, meta, clip["start"], clip["end"], clip, approved, revision)

    @app.post("/api/previews", status_code=202)
    def create_preview(request: PreviewRequest):
        source = catalog().get(request.source)
        if source is None:
            raise HTTPException(404, "Source inconnue")
        meta = get_video_metadata(source)
        end = round(min(request.start + request.duration, meta["duration"]), 3)
        start = round(request.start, 3)
        if end - start < 5:
            raise HTTPException(422, "Choisis au moins cinq secondes dans la vidéo.")
        return enqueue(request.source, source, meta, start, end)

    @app.get("/api/previews")
    def previews():
        reports = sorted(output_dir.glob("*/report.json"), key=lambda p: p.stat().st_mtime, reverse=True)
        return [json.loads(path.read_text(encoding="utf-8")) for path in reports[:60]]

    @app.get("/api/previews/{job}")
    def report(job: str):
        folder = directory(job)
        target = folder / "report.json"
        if not target.is_file():
            raise HTTPException(404, "Aperçu inconnu")
        result = json.loads(target.read_text(encoding="utf-8"))
        review = folder / "review.json"
        if review.is_file():
            result["review"] = json.loads(review.read_text(encoding="utf-8"))
        return result

    @app.get("/api/previews/{job}/video")
    def preview_video(job: str):
        target = directory(job) / "preview.mp4"
        if not target.is_file():
            raise HTTPException(404, "L’aperçu n’est pas encore disponible")
        return FileResponse(target, media_type="video/mp4")

    @app.put("/api/previews/{job}/review")
    def save_review(job: str, review: Review):
        if report(job)["status"] != "ready":
            raise HTTPException(409, "Le rendu doit être terminé.")
        with lock:
            write(directory(job) / "review.json", review.model_dump())
        return review

    return app


def serve(args):
    import uvicorn

    os.environ.setdefault("HF_HUB_OFFLINE", "1")
    uvicorn.run(create_app(), host="127.0.0.1", port=args.port)
