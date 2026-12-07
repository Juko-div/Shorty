"""
Guardrail de validation et diagnostics pour les Agents IA.

Garantit qu'aucun agent IA ne produit de plan non conforme :
- Détection des mots tronqués (avec timestamps exacts et suggestion de correction)
- Respect strict des limites de titres (2-6 mots, max 42 caractères)
- Validation des pauses et chutes narratives (payoff local, pas de conjonction pendante)
- Sortie structurée JSON machine-readable pour auto-correction immédiate par l'IA.
"""

import json
import math
from pathlib import Path
from typing import Dict, Any, List, Optional, Tuple, Union

from config import NARRATIVE_CLIP_GENRES
from tools.boundary import load_all_words
from tools.curation import file_digest

# Mots de liaison ou conjonctions interdites en fin de clip (signe de réponse tronquée)
DANGLING_END_WORDS = {
    "and", "but", "so", "because", "or", "if", "that", "which", "who", "whom",
    "et", "mais", "ou", "donc", "car", "parce", "que", "qui", "quand", "si", "comme"
}

# Mots faibles en ouverture à froid (0-1s) : nuisent à l'accroche et suggèrent une coupe en cours de phrase
WEAK_COLD_OPEN_WORDS = {
    "and", "but", "so", "because", "or", "um", "uh", "erm", "well", "yeah", "yep",
    "et", "mais", "donc", "car", "parce", "euh", "ben", "bah", "enfin", "bref", "ouais"
}

VAGUE_TITLE_PATTERNS = (
    "clip ", "part ", "partie ", "extrait ", "video ", "short ",
    "the secret to success", "how to be successful", "how to succeed",
    "le secret du succès", "le secret du succes", "comment réussir", "comment reussir",
    "should i stay or should i go", "must watch", "must see",
    "amazing clip", "best moment", "best podcast moment", "crazy moment", "great advice",
)

MULTI_IDEA_CONNECTORS = (
    " and then he talks about ", " and then she talks about ", " also talks about ",
    " also discusses ", " then pivots to ", " puis il parle de ", " puis elle parle de ",
    " et aussi il parle de ", " et ensuite il explique ", " avant de passer à ",
)

TRANSCRIPT_TOPIC_PIVOTS = (
    " speaking of which ", " on another note ", " changing the subject ",
    " completely different topic ", " by the way another thing ",
    " pour changer de sujet ", " sur un autre sujet ", " d'ailleurs autre chose ",
)


TRANSCRIPT_REVIEW_CODES = {
    "WEAK_COLD_OPEN_WARNING",
    "DEAD_AIR_WARNING",
    "LOW_SPEECH_DENSITY_WARNING",
}
WARNING_CODES = TRANSCRIPT_REVIEW_CODES | {
    "SUSPICIOUS_DANGLING_ENDING",
    "CLIP_OVERLAP_WARNING",
    "DUPLICATE_TITLE_WARNING",
    "VAGUE_TITLE_WARNING",
    "MULTI_IDEA_RISK_WARNING",
}


def diagnose_clip(
    clip: Dict[str, Any],
    clip_index: int,
    words: List[Dict[str, Any]],
    video_duration: float,
    min_duration: float = 0.0,
    max_duration: float = float("inf")
) -> List[Dict[str, Any]]:
    """
    Examine un extrait unique et retourne la liste exacte de toutes ses anomalies.
    """
    diagnostics = []

    # 1. Vérification des types et champs sémantiques obligatoires
    required_fields = ["hook_title", "title_reason", "local_idea", "payoff", "ending_reason"]
    for field in required_fields:
        val = clip.get(field)
        if not isinstance(val, str) or not val.strip():
            diagnostics.append({
                "clip_index": clip_index,
                "code": "MISSING_SEMANTIC_FIELD",
                "field": field,
                "message": f"Le champ sémantique obligatoire '{field}' est manquant ou vide."
            })

    # 2. Contrôle du titre d'accroche (hook_title)
    title = str(clip.get("hook_title", "")).strip()
    words_in_title = title.split()
    if len(title) > 42:
        diagnostics.append({
            "clip_index": clip_index,
            "code": "TITLE_TOO_LONG_CHARS",
            "field": "hook_title",
            "value": title,
            "message": f"Le titre dépasse 42 caractères ({len(title)} car.). Il risque de masquer la vidéo ou d'être tronqué.",
            "suggestion": "Raccourcir à une accroche percutante de 4 à 6 mots."
        })
    if not (2 <= len(words_in_title) <= 6):
        diagnostics.append({
            "clip_index": clip_index,
            "code": "TITLE_WORD_COUNT_INVALID",
            "field": "hook_title",
            "value": title,
            "message": f"Le titre doit compter entre 2 et 6 mots ({len(words_in_title)} mots détectés)."
        })

    # 3. Contrôle des bornes temporelles
    try:
        start = float(clip.get("start", -1))
        end = float(clip.get("end", -1))
    except (ValueError, TypeError):
        diagnostics.append({
            "clip_index": clip_index,
            "code": "INVALID_TIMESTAMPS",
            "field": "start_end",
            "message": "Les bornes 'start' et 'end' doivent être des nombres valides."
        })
        return diagnostics

    if not math.isfinite(start) or not math.isfinite(end):
        diagnostics.append({
            "clip_index": clip_index,
            "code": "NON_FINITE_TIMESTAMPS",
            "field": "start_end",
            "message": "Les bornes temporelles ne doivent pas être infinies ou NaN."
        })
        return diagnostics

    if start < 0 or start >= end:
        diagnostics.append({
            "clip_index": clip_index,
            "code": "INVALID_TIME_RANGE",
            "field": "start_end",
            "value": {"start": start, "end": end},
            "message": f"L'intervalle est invalide (start: {start}s, end: {end}s)."
        })
        return diagnostics

    if end > video_duration + 0.1:
        diagnostics.append({
            "clip_index": clip_index,
            "code": "END_EXCEEDS_VIDEO_DURATION",
            "field": "end",
            "value": end,
            "message": f"La fin ({end:.2f}s) dépasse la durée totale de la vidéo ({video_duration:.2f}s)."
        })

    clip_dur = end - start
    if clip_dur < min_duration:
        diagnostics.append({
            "clip_index": clip_index,
            "code": "DURATION_TOO_SHORT",
            "field": "duration",
            "value": round(clip_dur, 2),
            "limit": min_duration,
            "message": f"La durée du clip ({clip_dur:.1f}s) est inférieure au minimum requis ({min_duration}s)."
        })
    elif clip_dur > max_duration:
        diagnostics.append({
            "clip_index": clip_index,
            "code": "DURATION_TOO_LONG",
            "field": "duration",
            "value": round(clip_dur, 2),
            "limit": max_duration,
            "message": f"La durée du clip ({clip_dur:.1f}s) dépasse le maximum autorisé ({max_duration}s)."
        })

    # 4. Intégrité acoustique : détection chirurgicale des mots coupés
    if words:
        # Trouver les mots chevauchants
        included_words = [w for w in words if w["start"] < end and w["end"] > start]
        if not included_words and clip.get("visual_only") is not True:
            diagnostics.append({
                "clip_index": clip_index,
                "code": "NO_WORDS_IN_CLIP",
                "field": "start_end",
                "message": f"Aucun mot prononcé dans l'intervalle [{start}s - {end}s]."
            })
        elif included_words:
            first_w = included_words[0]
            last_w = included_words[-1]

            # Mot de début coupé ? (tolérance 10ms alignée avec load_curated_plan)
            if first_w["start"] < start - 0.01:
                safe_start = math.floor(float(first_w["start"]) * 100.0) / 100.0
                diagnostics.append({
                    "clip_index": clip_index,
                    "code": "START_WORD_TRUNCATED",
                    "field": "start",
                    "value": start,
                    "truncated_word": first_w.get("word", ""),
                    "word_bounds": [first_w["start"], first_w["end"]],
                    "message": f"Le mot initial '{first_w.get('word')}' ({first_w['start']}s -> {first_w['end']}s) est tronqué par start={start}s.",
                    "suggested_fix": {"start": round(safe_start, 2)}
                })

            # Mot de fin coupé ? (tolérance 10ms alignée avec load_curated_plan)
            if last_w["end"] > end + 0.01:
                safe_end = math.ceil(float(last_w["end"]) * 100.0) / 100.0
                diagnostics.append({
                    "clip_index": clip_index,
                    "code": "END_WORD_TRUNCATED",
                    "field": "end",
                    "value": end,
                    "truncated_word": last_w.get("word", ""),
                    "word_bounds": [last_w["start"], last_w["end"]],
                    "message": f"Le mot final '{last_w.get('word')}' ({last_w['start']}s -> {last_w['end']}s) est tronqué par end={end}s.",
                    "suggested_fix": {"end": round(safe_end, 2)}
                })
            else:
                # Vérification de mot pendant (conjonction de coupure suspecte)
                clean_last = str(last_w.get("word", "")).strip().strip(".,!?:;\"'—-").lower()
                if clean_last in DANGLING_END_WORDS:
                    diagnostics.append({
                        "clip_index": clip_index,
                        "code": "SUSPICIOUS_DANGLING_ENDING",
                        "field": "end",
                        "value": end,
                        "dangling_word": clean_last,
                        "message": f"Le clip se termine sur un mot de liaison incomplet ('{clean_last}'). Prolongez jusqu'à la fin de la réplique.",
                    })

            # Contrôles qualité éditoriale (uniquement sur clips réalistes >= 4 mots)
            if len(included_words) >= 4:
                clean_first = str(first_w.get("word", "")).strip().strip(".,!?:;\"'—-").lower()
                if clean_first in WEAK_COLD_OPEN_WORDS:
                    diagnostics.append({
                        "clip_index": clip_index,
                        "code": "WEAK_COLD_OPEN_WARNING",
                        "field": "start",
                        "value": start,
                        "opening_word": clean_first,
                        "message": f"Mot de liaison en ouverture ('{clean_first}'). Vérifiez si l'action ou la phrase pose un enjeu immédiatement.",
                    })

                # Intervalle sans mots transcrits (>= 3.5s)
                max_gap = 0.0
                for w_i in range(len(included_words) - 1):
                    g = float(included_words[w_i + 1]["start"]) - float(included_words[w_i]["end"])
                    if g > max_gap:
                        max_gap = g
                if max_gap >= 3.5:
                    diagnostics.append({
                        "clip_index": clip_index,
                        "code": "DEAD_AIR_WARNING",
                        "field": "start_end",
                        "value": round(max_gap, 2),
                        "message": f"Intervalle de {max_gap:.1f}s sans mots transcrits. Vérifiez à l'image et à l'écoute ce qui s'y passe.",
                    })

                # Densité vocale trop faible sur clip >= 10s
                if clip_dur >= 10.0:
                    wps = len(included_words) / max(0.1, clip_dur)
                    if wps < 1.1:
                        diagnostics.append({
                            "clip_index": clip_index,
                            "code": "LOW_SPEECH_DENSITY_WARNING",
                            "field": "start_end",
                            "value": round(wps, 2),
                            "message": f"Densité vocale faible ({wps:.2f} mots/s sur {clip_dur:.1f}s). Vérifiez la progression à l'image et à l'écoute.",
                        })

            # Contrôles Kallaway sur le titre (spécificité & longueur Triple-Lock <= 2 lignes)
            norm_title = " ".join(str(clip.get("hook_title", "")).strip().lower().split())
            title_words = [w for w in norm_title.split(" ") if w]
            if norm_title and (
                len(norm_title) > 46
                or len(title_words) > 7
                or any(pat in norm_title for pat in VAGUE_TITLE_PATTERNS)
            ):
                diagnostics.append({
                    "clip_index": clip_index,
                    "code": "VAGUE_TITLE_WARNING",
                    "field": "hook_title",
                    "value": clip.get("hook_title"),
                    "message": (
                        f"Titre '{clip.get('hook_title')}' trop long ou trop vague (règle Kallaway : "
                        "2 à 6 mots spécifiques, <= 42 car., 2 lignes max, zéro cliché)."
                    ),
                })

            # Contrôle Kallaway "1 clip = 1 seule idée atomique" (résumé local_idea + pivots de sujet dans l'audio)
            local_idea_low = f" {' '.join(str(clip.get('local_idea', '')).strip().lower().split())} "
            spoken_low = f" {' '.join(str(w.get('word', '')).strip().lower() for w in included_words)} " if included_words else " "
            pivot_hits = sum(1 for piv in TRANSCRIPT_TOPIC_PIVOTS if piv in spoken_low)
            if (
                len(local_idea_low) > 220
                or any(conn in local_idea_low for conn in MULTI_IDEA_CONNECTORS)
                or pivot_hits >= 2
            ):
                diagnostics.append({
                    "clip_index": clip_index,
                    "code": "MULTI_IDEA_RISK_WARNING",
                    "field": "local_idea",
                    "message": (
                        "Risque d'empilement de plusieurs idées dans un même clip (loi Kallaway : "
                        "1 clip = 1 seule thèse atomique). Recoupez sur l'unique idée la plus forte."
                    ),
                })

    # 5. Cohérence du contrat éditorial
    if clip.get("cuts_required_response") is True:
        diagnostics.append({
            "clip_index": clip_index,
            "code": "CUTS_REQUIRED_RESPONSE",
            "field": "cuts_required_response",
            "message": "Le clip coupe une réponse nécessaire ; interdit pour publication."
        })
    if clip.get("requires_external_context") is True:
        diagnostics.append({
            "clip_index": clip_index,
            "code": "REQUIRES_EXTERNAL_CONTEXT",
            "field": "requires_external_context",
            "message": "Le clip requiert un contexte externe pour être intelligible ; début non autonome."
        })

    return diagnostics


def validate_curated_plan_strict(
    plan_path_or_dict: Union[str, Path, Dict[str, Any]],
    video_path: Optional[Union[str, Path]] = None,
    require_editorial: bool = False,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
) -> Dict[str, Any]:
    """
    Validation complète et standardisée avec retour JSON riche pour Agents IA.

    Retourne:
        {
            "valid": bool,
            "error_count": int,
            "warning_count": int,
            "diagnostics": [...],
            "clips_summary": [...]
        }
    """
    if isinstance(plan_path_or_dict, dict):
        data = plan_path_or_dict
        base_dir = Path(".")
    else:
        plan_p = Path(plan_path_or_dict).resolve()
        if not plan_p.exists():
            return {
                "valid": False,
                "error_count": 1,
                "warning_count": 0,
                "diagnostics": [{"code": "PLAN_FILE_NOT_FOUND", "message": f"Fichier plan introuvable : {plan_p}"}],
                "clips_summary": []
            }
        base_dir = plan_p.parent
        try:
            data = json.loads(plan_p.read_text(encoding="utf-8"))
        except Exception as e:
            return {
                "valid": False,
                "error_count": 1,
                "warning_count": 0,
                "diagnostics": [{"code": "PLAN_JSON_INVALID", "message": f"JSON malformé : {e}"}],
                "clips_summary": []
            }

    diagnostics = []

    # Vérification du schéma
    if data.get("schema_version") != "shorty.curation/v1":
        diagnostics.append({
            "code": "INVALID_SCHEMA_VERSION",
            "expected": "shorty.curation/v1",
            "actual": data.get("schema_version"),
            "message": "Le plan doit respecter le schéma 'shorty.curation/v1'."
        })

    if data.get("status") != "approved":
        diagnostics.append({
            "code": "STATUS_NOT_APPROVED",
            "actual": data.get("status"),
            "message": "Le statut du plan doit être 'approved'."
        })

    # Vérification de la correspondance vidéo source (si fournie)
    plan_source = data.get("source_path") or data.get("video_path")
    if video_path is not None and plan_source:
        try:
            if Path(plan_source).resolve() != Path(video_path).resolve():
                diagnostics.append({
                    "code": "SOURCE_VIDEO_MISMATCH",
                    "expected": str(Path(video_path).resolve()),
                    "actual": str(Path(plan_source).resolve()),
                    "message": "La vidéo source référencée dans le plan ne correspond pas à la vidéo cible."
                })
        except Exception:
            pass

    source = Path(video_path or plan_source) if video_path or plan_source else None
    if data.get("source_sha256") and source and source.is_file():
        from tools.manifest import get_cached_file_digest

        if get_cached_file_digest(source) != data["source_sha256"]:
            diagnostics.append({
                "code": "SOURCE_HASH_MISMATCH",
                "message": "La vidéo source a été modifiée depuis la curation."
            })

    # Résolution et hash du transcript
    transcript_file = data.get("transcript_path", "transcript.json")
    transcript_path = (base_dir / transcript_file).resolve()
    words = []
    duration = 0.0

    if not transcript_path.exists():
        diagnostics.append({
            "code": "TRANSCRIPT_FILE_NOT_FOUND",
            "path": str(transcript_path),
            "message": f"Fichier transcript introuvable à {transcript_path}."
        })
    else:
        expected_sha = data.get("transcript_sha256")
        actual_sha = file_digest(transcript_path)
        if expected_sha and actual_sha != expected_sha:
            diagnostics.append({
                "code": "TRANSCRIPT_HASH_MISMATCH",
                "expected": expected_sha,
                "actual": actual_sha,
                "message": "Le transcript a été modifié après la curation."
            })
        try:
            t_content = json.loads(transcript_path.read_text(encoding="utf-8"))
            words = load_all_words(t_content)
            duration = float(t_content.get("duration") or max((w["end"] for w in words), default=0.0))
        except Exception as e:
            diagnostics.append({
                "code": "TRANSCRIPT_READ_ERROR",
                "message": f"Erreur lors de la lecture du transcript : {e}"
            })

    # Contraintes de durée éventuelles depuis request.json et/ou campagne
    min_dur = float(min_duration) if min_duration is not None else 0.0
    max_dur = float(max_duration) if max_duration is not None else float("inf")
    genre = ""
    request_file = base_dir / data.get("request_path", "request.json")
    if request_file.exists():
        try:
            req_data = json.loads(request_file.read_text(encoding="utf-8"))
            genre = str(req_data.get("genre", "")).lower()
            if "min_duration" in req_data:
                min_dur = max(min_dur, float(req_data["min_duration"]))
            if "max_duration" in req_data:
                max_dur = min(max_dur, float(req_data["max_duration"]))
        except Exception:
            pass

    # Vérification des clips
    clips = data.get("clips", [])
    if not isinstance(clips, list) or len(clips) == 0:
        diagnostics.append({
            "code": "NO_CLIPS_IN_PLAN",
            "message": "Le plan ne contient aucun extrait approuvé."
        })

    clips_summary = []
    from tools.editorial_plan import validate_caption_plan
    for idx, clip in enumerate(clips):
        clip_diags = diagnose_clip(clip, idx, words, duration, min_dur, max_dur)
        if clip.get("edit_plan"):
            from tools.edit_plan import load_edit_plan

            try:
                load_edit_plan(base_dir / str(clip["edit_plan"]), float(clip["start"]), float(clip["end"]))
            except (OSError, ValueError, TypeError, KeyError, AttributeError) as exc:
                clip_diags.append({
                    "clip_index": idx, "code": "INVALID_EDIT_PLAN", "field": "edit_plan", "message": str(exc),
                })
        if require_editorial and not clip.get("editorial_plan"):
            clip_diags.append({
                "clip_index": idx,
                "code": "MISSING_EDITORIAL_PLAN",
                "field": "editorial_plan",
                "message": "Plan de captions par clip obligatoire lorsque require_editorial=True."
            })
        if clip.get("editorial_plan"):
            caption_path = (base_dir / str(clip["editorial_plan"])).resolve()
            if not caption_path.exists():
                clip_diags.append({
                    "clip_index": idx,
                    "code": "EDITORIAL_PLAN_NOT_FOUND",
                    "field": "editorial_plan",
                    "path": str(caption_path),
                    "message": f"Fichier editorial_plan introuvable : {caption_path}"
                })
            else:
                try:
                    ed_plan = json.loads(caption_path.read_text(encoding="utf-8"))
                    validate_caption_plan(ed_plan)
                    if ed_plan.get("requires_editorial_review"):
                        clip_diags.append({
                            "clip_index": idx,
                            "code": "EDITORIAL_PLAN_UNAPPROVED",
                            "field": "editorial_plan",
                            "message": "Le plan de captions porte encore le marqueur requires_editorial_review=True."
                        })
                    c_start, c_end = float(clip.get("start", 0)), float(clip.get("end", 0))
                    if max((float(s.get("end", 0)) for s in ed_plan.get("scenes", [])), default=0) > (c_end - c_start) + 0.01:
                        clip_diags.append({
                            "clip_index": idx,
                            "code": "EDITORIAL_SCENES_EXCEED_CLIP",
                            "field": "editorial_plan",
                            "message": "Les scènes de captions dépassent la durée du clip."
                        })
                except Exception as exc:
                    clip_diags.append({
                        "clip_index": idx,
                        "code": "EDITORIAL_PLAN_INVALID",
                        "field": "editorial_plan",
                        "message": f"Plan de captions invalide : {exc}"
                    })
        clip_errors = [d for d in clip_diags if d.get("code") not in WARNING_CODES]
        clip_warnings = [d for d in clip_diags if d.get("code") in WARNING_CODES]

        # Score qualité déterministe 0–100 pour aider l'orchestrateur à exiger de bons extraits
        q_score = 100
        q_score -= len(clip_errors) * 35
        for wd in clip_warnings:
            w_code = wd.get("code")
            if genre in ("auto", *NARRATIVE_CLIP_GENRES) and w_code in TRANSCRIPT_REVIEW_CODES:
                continue
            if w_code == "SUSPICIOUS_DANGLING_ENDING":
                q_score -= 20
            elif w_code == "WEAK_COLD_OPEN_WARNING":
                q_score -= 15
            elif w_code == "DEAD_AIR_WARNING":
                q_score -= 15
            elif w_code == "LOW_SPEECH_DENSITY_WARNING":
                q_score -= 12
            else:
                q_score -= 10
        q_score = max(0, min(100, q_score))

        diagnostics.extend(clip_diags)
        clips_summary.append({
            "index": idx,
            "start": clip.get("start"),
            "end": clip.get("end"),
            "duration": round(float(clip.get("end", 0)) - float(clip.get("start", 0)), 2) if isinstance(clip.get("start"), (int, float)) and isinstance(clip.get("end"), (int, float)) else 0,
            "title": clip.get("hook_title"),
            "quality_score": q_score,
            "valid": len(clip_errors) == 0
        })

    # Détection de chevauchements entre extraits et titres en doublon
    seen_titles: Dict[str, int] = {}
    for i in range(len(clips)):
        norm_title = " ".join(str(clips[i].get("hook_title", "")).strip().lower().split())
        if norm_title:
            if norm_title in seen_titles:
                diagnostics.append({
                    "clip_index": i,
                    "code": "DUPLICATE_TITLE_WARNING",
                    "field": "hook_title",
                    "message": f"Le titre '{clips[i].get('hook_title')}' du clip #{i} est identique à celui du clip #{seen_titles[norm_title]}."
                })
                if i < len(clips_summary):
                    clips_summary[i]["quality_score"] = max(0, clips_summary[i]["quality_score"] - 10)
            else:
                seen_titles[norm_title] = i

        for j in range(i + 1, len(clips)):
            try:
                s1, e1 = float(clips[i].get("start", 0)), float(clips[i].get("end", 0))
                s2, e2 = float(clips[j].get("start", 0)), float(clips[j].get("end", 0))
                overlap = min(e1, e2) - max(s1, s2)
                if overlap > 0.5:
                    diagnostics.append({
                        "clip_index": j,
                        "code": "CLIP_OVERLAP_WARNING",
                        "field": "start_end",
                        "message": f"Les clips #{i} [{s1}s-{e1}s] et #{j} [{s2}s-{e2}s] se chevauchent de {overlap:.1f}s."
                    })
                    if j < len(clips_summary):
                        clips_summary[j]["quality_score"] = max(0, clips_summary[j]["quality_score"] - 15)
            except (ValueError, TypeError):
                pass

    for d in diagnostics:
        d["severity"] = "warning" if d.get("code") in WARNING_CODES else "error"

    errors = [d for d in diagnostics if d["severity"] == "error"]
    warnings = [d for d in diagnostics if d["severity"] == "warning"]
    plan_quality_score = (
        round(sum(c["quality_score"] for c in clips_summary) / len(clips_summary))
        if clips_summary else 0
    )

    return {
        "valid": len(errors) == 0,
        "error_count": len(errors),
        "warning_count": len(warnings),
        "plan_quality_score": plan_quality_score,
        "diagnostics": diagnostics,
        "clips_summary": clips_summary
    }
