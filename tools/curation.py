"""Portable handoff: semantic subagents decide, Python validates and renders."""

import hashlib
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def file_digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def prepare_curation(video, transcript, directory, count, minimum, maximum, genre="auto", campaign=None, render_options=None):
    if count < 1 or not 0 < minimum <= maximum:
        raise ValueError("Invalid count or duration constraints")
    folder = Path(directory)
    folder.mkdir(parents=True, exist_ok=True)
    frozen = folder / "transcript.json"
    frozen.write_text(json.dumps(transcript, ensure_ascii=False, indent=2), encoding="utf-8")
    instruction = ROOT / "docs/agents/shortform-curator.md"
    (folder / "instructions.md").write_text(instruction.read_text(encoding="utf-8"), encoding="utf-8")
    request = {
        "schema_version": "shorty.curation-request/v1",
        "source_path": str(Path(video).resolve()),
        "transcript_path": "transcript.json",
        "transcript_sha256": file_digest(frozen),
        "count_target": count, "min_duration": minimum, "max_duration": maximum,
        "genre": genre, "authority": "semantic_subagent",
        "campaign": campaign,
        "render_options": render_options or {},
        "instructions_path": "instructions.md",
        "instruction_sha256": file_digest(folder / "instructions.md"),
        "rule": "Read full transcript. Select clips AND titles. Local satisfying payoff; partial resolution allowed. Fewer clips allowed. No heuristic approval."
    }
    destination = folder / "request.json"
    destination.write_text(json.dumps(request, ensure_ascii=False, indent=2), encoding="utf-8")
    return destination


def load_curated_plan(path, video, require_editorial=False, minimum=0, maximum=float("inf")):
    """Validate provenance assertions, bounds and provided captions before encoding.

    This cannot authenticate a reviewer or judge narrative truth. The host must
    actually delegate and review; hashes bind the frozen transcript, not identity.
    """
    from tools.boundary import load_all_words
    from tools.editorial_plan import validate_editorial_plan
    path = Path(path).resolve()
    data = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or data.get("schema_version") != "shorty.curation/v1" or data.get("status") != "approved":
        raise ValueError("Plan sémantique approuvé requis (shorty.curation/v1). Anciennes listes : --preview-legacy seulement.")
    reviewer = data.get("reviewer")
    if not isinstance(reviewer, dict) and data.get("curator") == "shortform-curator":
        reviewer = {"role": "shortform-curator", "name": "shortform-curator"}
    reviewer = reviewer if isinstance(reviewer, dict) else {}
    if reviewer.get("role") != "shortform-curator" or not reviewer.get("name", "").strip():
        raise ValueError("Sous-agent shortform-curator requis pour clips ET titres")
    plan_source = data.get("source_path") or data.get("video_path") or ""
    if not plan_source or Path(plan_source).resolve() != Path(video).resolve():
        raise ValueError("Source du plan différente de la vidéo demandée")
    transcript = (path.parent / data["transcript_path"]).resolve()
    if file_digest(transcript) != data.get("transcript_sha256"):
        raise ValueError("Transcript modifié depuis la curation")
    request_path = path.parent / data.get("request_path", "request.json")
    if request_path.exists():
        request = json.loads(request_path.read_text(encoding="utf-8"))
        req_source = request.get("source_path") or request.get("video_path") or ""
        if Path(req_source).resolve() != Path(plan_source).resolve() or request.get("transcript_sha256") != data["transcript_sha256"]:
            raise ValueError("Plan différent de la demande de curation")
        minimum = max(minimum, float(request["min_duration"]))
        maximum = min(maximum, float(request["max_duration"]))
        if minimum > maximum:
            raise ValueError("Contraintes de campagne incompatibles avec la demande")
    content = json.loads(transcript.read_text(encoding="utf-8"))
    words = load_all_words(content)
    duration = float(content.get("duration") or max((w["end"] for w in words), default=0))
    clips = data.get("clips")
    if not isinstance(clips, list) or not clips:
        raise ValueError("Aucun clip approuvé ; ne pas remplir avec des heuristiques")
    for clip in clips:
        if clip.get("selection_method") != "semantic_subagent" or clip.get("requires_editorial_review"):
            raise ValueError("Candidat heuristique/non approuvé interdit au rendu")
        for field in ("hook_title", "title_reason", "local_idea", "payoff", "ending_reason"):
            if not isinstance(clip.get(field), str) or not clip[field].strip():
                raise ValueError(f"Revue sémantique manquante : {field}")
        if len(clip["hook_title"]) > 42 or not 2 <= len(clip["hook_title"].split()) <= 6:
            raise ValueError("Titre trop long/court : réviser, jamais tronquer automatiquement")
        if clip.get("closure_kind") not in ("partial_local", "complete") or clip.get("requires_external_context") is not False or clip.get("cuts_required_response") is not False:
            raise ValueError("Fin locale satisfaisante et autonome requise, sans réponse interrompue")
        start, end = float(clip["start"]), float(clip["end"])
        if not all(math.isfinite(v) for v in (start, end)) or not 0 <= start < end <= duration + 0.001 or not minimum <= end - start <= maximum:
            raise ValueError("Bornes/durée de clip invalides")
        included = [w for w in words if w["start"] < end and w["end"] > start]
        if not included or included[0]["start"] < start - 0.01 or included[-1]["end"] > end + 0.01:
            raise ValueError("Mot tronqué par les bornes approuvées")
        if require_editorial and not clip.get("editorial_plan"):
            raise ValueError("Plan de captions par clip obligatoire pour batch editorial_hybrid")
        if clip.get("editorial_plan"):
            caption_path = (path.parent / clip["editorial_plan"]).resolve()
            plan = json.loads(caption_path.read_text(encoding="utf-8"))
            validate_editorial_plan(plan)
            if plan.get("requires_editorial_review"):
                raise ValueError("Brouillon de captions non approuvé")
            if max(s["end"] for s in plan["scenes"]) > end - start + 0.001:
                raise ValueError("Captions au-delà de la durée sélectionnée")
            if plan.get("timebase", "clip_relative") != "clip_relative" or abs(float(plan.get("source_start", start)) - start) > 0.001:
                raise ValueError("Timebase/source_start des captions incohérent")
            clip["_editorial_plan"] = plan
    return clips, transcript
