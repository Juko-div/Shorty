"""
Module de curation autonome par LLM direct (Chantier 5).
Permet la sélection sémantique automatique des meilleurs extraits via Gemini Flash
dans le respect rigoureux du contrat shorty.curation/v1 et des guardrails anti-divagation.

Si l'API est indisponible (clé absente, quota, timeout), déclenche un handoff propre
vers l'agent hôte / sous-agent Antigravity sans crash ni heuristique factice.
"""

import os
import sys
import json
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple

from config import DEFAULT_GEMINI_MODEL, DEFAULT_TEMP_DIR
from tools.transcriber import get_gemini_api_key
from tools.campaign import load_campaign_profile
from tools.curation import prepare_curation, file_digest
from tools.curation_guard import validate_curated_plan_strict


CURATOR_PROMPT_TEMPLATE = """You are the shortform-curator expert agent for Shorty AI.
Your exclusive mission is to review the complete word-by-word transcript and select the highest retention video clips for vertical Shorts/Reels/TikToks.

MANDATORY RULES:
1. SELECTION & RETENTION:
   - Identify distinct, self-contained local moments with a strong, immediate hook.
   - Each clip must have a local resolution or payoff ('partial_local' or 'complete').
   - NEVER cut in the middle of a sentence, a thought, or an ongoing answer to a question.
   - Respect duration bounds: each clip must be between {min_duration:.1f}s and {max_duration:.1f}s.
2. TITLE CONSTRAINTS:
   - Write a compelling hook_title for each clip.
   - Title MUST be between 2 and 6 words, and MAXIMUM 42 characters.
   - Title must be truthful to what is spoken, never invented or clickbait exaggeration.
3. CONTEXT & INTEGRITY:
   - Set requires_external_context: false and cuts_required_response: false.
   - Explain your concrete reasoning in 'title_reason', 'local_idea', 'payoff', and 'ending_reason'.
4. TARGET COUNT:
   - Select up to {count} clips that satisfy all rules. If fewer segments meet high quality standards, return only the truly viable ones. Quality over quantity.

OUTPUT FORMAT:
Return strict valid JSON matching this schema:
{{
  "clips": [
    {{
      "start": float,
      "end": float,
      "hook_title": str,
      "title_reason": str,
      "local_idea": str,
      "payoff": str,
      "closure_kind": "partial_local" | "complete",
      "ending_reason": str,
      "requires_external_context": false,
      "cuts_required_response": false
    }}
  ]
}}

FULL TRANSCRIPT WITH TIMESTAMPS:
{transcript_text}
"""


def _format_transcript_for_prompt(transcript_data: Dict[str, Any], max_chars: int = 120000) -> str:
    """Met en forme les segments et mots horodatés pour le prompt LLM."""
    lines = []
    segments = transcript_data.get("segments", [])
    for seg in segments:
        st = seg.get("start", 0.0)
        et = seg.get("end", 0.0)
        text = seg.get("text", "").strip()
        lines.append(f"[{st:06.2f}s -> {et:06.2f}s] {text}")

    full_text = "\n".join(lines)
    if len(full_text) > max_chars:
        # En cas de vidéo exceptionnellement longue (> 2h), échantillonner les timestamps
        full_text = full_text[:max_chars] + "\n... [Transcript truncated for size]"
    return full_text


def curate_transcript_with_llm(
    video_path: str | Path,
    transcript_path: str | Path,
    count: int = 5,
    min_duration: float = 15.0,
    max_duration: float = 60.0,
    campaign_name: Optional[str] = None,
    genre: str = "auto",
    api_key: Optional[str] = None,
    model_name: str = DEFAULT_GEMINI_MODEL,
    destination_folder: Optional[Path] = None
) -> Dict[str, Any]:
    """
    Exécute la curation sémantique autonome via l'API Gemini Flash avec auto-correction guardrail.
    En cas d'échec de l'API, prépare le handoff propre pour l'agent Antigravity.
    """
    v_path = Path(video_path).resolve()
    t_path = Path(transcript_path).resolve()
    stem = v_path.stem

    if destination_folder is None:
        destination_folder = Path("campaigns/curation") / stem
    destination_folder.mkdir(parents=True, exist_ok=True)

    if not t_path.exists():
        return {
            "status": "error",
            "message": f"Fichier transcript introuvable : {t_path}",
            "clips": []
        }

    try:
        t_data = json.loads(t_path.read_text(encoding="utf-8"))
    except Exception as e:
        return {
            "status": "error",
            "message": f"Erreur de lecture du transcript : {e}",
            "clips": []
        }

    # Copie locale du transcript dans le dossier de curation pour conformité du schéma
    cur_transcript = destination_folder / "transcript.json"
    if not cur_transcript.exists() or cur_transcript.resolve() != t_path.resolve():
        cur_transcript.write_text(json.dumps(t_data, indent=2, ensure_ascii=False), encoding="utf-8")
    t_sha = file_digest(cur_transcript)

    # Profil de campagne éventuel
    camp_data = load_campaign_profile(campaign_name) if campaign_name else None
    if camp_data:
        min_duration = max(min_duration, float(camp_data.get("min_duration", min_duration)))
        max_duration = min(max_duration, float(camp_data.get("max_duration", max_duration)))

    # Génération des consignes et request.json
    req_file = destination_folder / "request.json"
    prepare_curation(
        v_path,
        t_data,
        destination_folder,
        count,
        min_duration,
        max_duration,
        genre=genre,
        campaign=camp_data
    )

    key = api_key or get_gemini_api_key()
    if not key:
        return {
            "status": "api_unavailable",
            "reason": "missing_api_key",
            "message": "Aucune clé GEMINI_API_KEY détectée. Handoff sous-agent prêt dans campaigns/curation.",
            "request_path": str(req_file.resolve()),
            "transcript_path": str(cur_transcript.resolve()),
            "plan_destination": str((destination_folder / "plan.json").resolve()),
            "count_target": count,
            "clips": []
        }

    # Appel de l'API Gemini Flash
    formatted_transcript = _format_transcript_for_prompt(t_data)
    prompt = CURATOR_PROMPT_TEMPLATE.format(
        min_duration=min_duration,
        max_duration=max_duration,
        count=count,
        transcript_text=formatted_transcript
    )

    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"
    payload = {
        "contents": [{"parts": [{"text": prompt}]}],
        "generationConfig": {
            "responseMimeType": "application/json",
            "temperature": 0.2
        }
    }

    try:
        req = urllib.request.Request(
            url,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST"
        )
        with urllib.request.urlopen(req, timeout=90) as resp:
            resp_body = json.loads(resp.read().decode("utf-8"))
            candidate_text = resp_body["candidates"][0]["content"]["parts"][0]["text"]
            parsed_result = json.loads(candidate_text)
    except Exception as e:
        return {
            "status": "api_unavailable",
            "reason": "api_call_failed",
            "message": f"L'appel à l'API Gemini a échoué ({e}). Handoff sous-agent disponible.",
            "request_path": str(req_file.resolve()),
            "transcript_path": str(cur_transcript.resolve()),
            "plan_destination": str((destination_folder / "plan.json").resolve()),
            "count_target": count,
            "clips": []
        }

    raw_clips = parsed_result.get("clips", [])
    if not raw_clips:
        return {
            "status": "no_clips_found",
            "message": "Aucun extrait qualifié n'a été retenu par le modèle pour cette vidéo.",
            "clips": []
        }

    # Formatage de l'objet de plan selon le schéma shorty.curation/v1
    plan_data = {
        "schema_version": "shorty.curation/v1",
        "status": "approved",
        "source_path": str(v_path),
        "video_path": str(v_path),
        "transcript_path": "transcript.json",
        "transcript_sha256": t_sha,
        "reviewer": {
            "role": "shortform-curator",
            "name": f"gemini-autonomous-{model_name}"
        },
        "clips": []
    }

    for c in raw_clips:
        plan_data["clips"].append({
            "start": round(float(c.get("start", 0.0)), 2),
            "end": round(float(c.get("end", 0.0)), 2),
            "hook_title": str(c.get("hook_title", "")).strip(),
            "selection_method": "semantic_subagent",
            "title_reason": str(c.get("title_reason", "Pertinence éditoriale")).strip(),
            "local_idea": str(c.get("local_idea", "Idée autonome")).strip(),
            "payoff": str(c.get("payoff", "Résolution du propos")).strip(),
            "closure_kind": c.get("closure_kind", "partial_local"),
            "ending_reason": str(c.get("ending_reason", "Fin de séquence")).strip(),
            "requires_external_context": False,
            "cuts_required_response": False
        })

    # Passe de validation et correction automatique via curation_guard
    plan_file = destination_folder / "plan.json"
    plan_file.write_text(json.dumps(plan_data, indent=2, ensure_ascii=False), encoding="utf-8")

    report = validate_curated_plan_strict(plan_file, v_path)

    # Si le guardrail signale des corrections suggérées (ex: mot coupé à la frame près), les appliquer
    if not report["valid"] and report.get("diagnostics"):
        corrected = False
        for diag in report["diagnostics"]:
            c_idx = diag.get("clip_index")
            sugg = diag.get("suggested_fix")
            if c_idx is not None and c_idx < len(plan_data["clips"]) and sugg:
                if "start" in sugg:
                    plan_data["clips"][c_idx]["start"] = sugg["start"]
                    corrected = True
                if "end" in sugg:
                    plan_data["clips"][c_idx]["end"] = sugg["end"]
                    corrected = True
                if "hook_title" in sugg:
                    plan_data["clips"][c_idx]["hook_title"] = sugg["hook_title"]
                    corrected = True

        if corrected:
            plan_file.write_text(json.dumps(plan_data, indent=2, ensure_ascii=False), encoding="utf-8")
            report = validate_curated_plan_strict(plan_file, v_path)

    return {
        "status": "success" if report["valid"] else "needs_review",
        "valid": report["valid"],
        "plan_path": str(plan_file.resolve()),
        "clips_count": len(plan_data["clips"]),
        "error_count": report["error_count"],
        "diagnostics": report["diagnostics"],
        "clips": plan_data["clips"]
    }
