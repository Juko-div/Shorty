"""
Module de curation et préparation pour Agents IA (auto, analyze, curate-check).
Fournit un retour JSON strict pour les agents et intègre les guardrails anti-divagation.
"""

import sys
import json
from pathlib import Path
from typing import Dict, Any

from config import (
    DEFAULT_OUTPUT_DIR,
    DEFAULT_TEMP_DIR,
    DEFAULT_WHISPER_MODEL,
    DEFAULT_WHISPER_BEAM_SIZE,
)
from tools.cleanup import check_and_clean_on_video_switch
from tools.transcriber import process_video_to_transcript
from tools.campaign import load_campaign_profile, apply_campaign_and_layout_defaults
from tools.subtitles_detector import detect_burned_in_subtitles
from tools.layout_specs import validate_and_sanitize_layout_options
from tools.ffmpeg import get_video_metadata
from tools.captions import clean_topic_name
from tools.curation import prepare_curation, load_curated_plan
from tools.curation_guard import validate_curated_plan_strict


def _prepare_agent_curation(args, video_path, transcript_data):
    destination = Path("campaigns/curation") / Path(video_path).stem
    request = prepare_curation(
        video_path,
        transcript_data,
        destination,
        args.count,
        args.min_duration,
        args.max_duration,
        getattr(args, "genre", "auto"),
        campaign=load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None,
        render_options={
            key: getattr(args, key, None)
            for key in (
                "mode", "sub_template", "no_subs", "no_title", "watermark",
                "guest_name", "title_duration", "bleep", "bleep_sound", "duo_mode"
            )
        }
    )
    if getattr(args, "json", False):
        output = {
            "status": "curation_requested",
            "request_path": str(request.resolve()),
            "transcript_path": str((destination / "transcript.json").resolve()),
            "instructions_path": str((destination / "instructions.md").resolve()),
            "plan_destination": str((destination / "plan.json").resolve()),
            "source_path": str(Path(video_path).resolve()),
            "count_target": args.count,
            "min_duration": args.min_duration,
            "max_duration": args.max_duration
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))
    else:
        print(f"\nCuration sous-agent requise : {request}")
        print("Faire déléguer le transcript COMPLET à shortform-curator (clips ET titres), puis batch --clips <plan approuvé>. Aucun rendu heuristique exécuté.")
    return request


def cmd_auto(args):
    """Prépare la source et le dossier de curation pour l'agent IA."""
    import tools.cli as cli

    is_json = getattr(args, "json", False)
    if not is_json:
        print("\n" + "=" * 60)
        print("🚀 SHORTY AI - PRÉPARATION POUR CURATION DÉLÉGUÉE")
        print("=" * 60)

    video_path = cli.resolve_video_path(args.video)
    stem = Path(video_path).stem
    cli.check_and_clean_on_video_switch(stem, verbose=not getattr(args, "json", False))
    clean_base = "".join(c for c in stem if c.isalnum()).lower() or "clip"

    if getattr(args, "out_dir", None):
        out_dir = Path(args.out_dir)
        clean_base = getattr(args, "prefix", None) or out_dir.name
    elif getattr(args, "prefix", None):
        clean_base = args.prefix
        out_dir = DEFAULT_OUTPUT_DIR / clean_base
    else:
        if len(clean_base) > 20:
            topic = clean_topic_name(stem)
            clean_base = "".join(c for c in topic if c.isalnum()).lower() or clean_base[:15]
        out_dir = DEFAULT_OUTPUT_DIR / clean_base

    # Profil de campagne (Whop Content Rewards, sponsors, etc.)
    campaign_data = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    meta = cli.get_video_metadata(video_path)
    aspect_ratio = meta.get("aspect_ratio", meta["width"] / max(1, meta["height"]))
    is_vertical = aspect_ratio <= 0.65
    if not is_json:
        print(f"\n🎬 Fichier source : {video_path}")
        print(f"📊 Résolution : {meta['width']}x{meta['height']} | Durée : {meta['duration'] / 60.0:.1f} min ({meta['duration']}s)")

    apply_campaign_and_layout_defaults(args, campaign_data, is_vertical=is_vertical, is_json=is_json)

    # Détection de sous-titres incrustés
    if not getattr(args, "no_subs", False) and not getattr(args, "force_subs", False) and args.sub_template != "none":
        sub_info = detect_burned_in_subtitles(video_path)
        if sub_info.get("has_subtitles"):
            args.no_subs = True

    # Transcription
    if not is_json:
        print("\n--- ÉTAPE 1 : TRANSCRIPTION AUDIO MOT-À-MOT ---")
    transcript_file = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
    transcript_data = cli.process_video_to_transcript(
        video_path=video_path,
        model_size=args.model,
        language=args.lang,
        output_json=transcript_file,
        force_recompute=args.force_transcribe,
        initial_prompt=getattr(args, "prompt", None),
        beam_size=getattr(args, "beam_size", DEFAULT_WHISPER_BEAM_SIZE),
        gemini_refine=not getattr(args, "no_gemini", False)
    )

    cli._prepare_agent_curation(args, video_path, transcript_data)


def cmd_analyze(args):
    """Prépare le transcript et dossier de curation."""
    import tools.cli as cli

    campaign = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    if campaign:
        args.min_duration = max(args.min_duration, campaign.get("min_duration", args.min_duration))
        args.max_duration = min(args.max_duration, campaign.get("max_duration", args.max_duration))
    video_path = cli.resolve_video_path(args.video)
    stem = Path(video_path).stem
    cli.check_and_clean_on_video_switch(stem, verbose=not getattr(args, "json", False))
    transcript_file = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"

    transcript_data = cli.process_video_to_transcript(
        video_path=video_path,
        model_size=getattr(args, "model", DEFAULT_WHISPER_MODEL),
        output_json=transcript_file,
        initial_prompt=getattr(args, "prompt", None),
        beam_size=getattr(args, "beam_size", DEFAULT_WHISPER_BEAM_SIZE),
        gemini_refine=not getattr(args, "no_gemini", False)
    )

    cli._prepare_agent_curation(args, video_path, transcript_data)
    if not getattr(args, "heuristic_hints", False):
        return
    print("Indices heuristiques NON APPROUVÉS, jamais un plan de production.")
    user_genre = getattr(args, "genre", "auto")
    clips = cli.detect_viral_segments(
        transcript_data=transcript_data,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        max_clips=args.count,
        genre=user_genre
    )

    resolved_genre = clips[0].get("genre", user_genre) if clips else user_genre
    print(f"\n==========================================")
    print(f"🔍 ANALYSE DE VIRALITÉ : {Path(video_path).name}")
    print(f"🎭 Genre analysé : {resolved_genre.upper()} (Chantier 08)")
    print(f"==========================================")
    print(f"📊 Durée totale : {transcript_data['duration']}s | Clips détectés : {len(clips)}\n")

    for c in clips:
        print(f"👉 [{c['index']:02d}] {c['start']:6.1f}s - {c['end']:6.1f}s ({c['duration']:4.1f}s) | Score: {c['score']}")
        print(f"   Titre : \"{c['hook_title']}\"")
        print(f"   Aperçu : {c['sample_text']}\n")


def cmd_curate_check(args):
    """Valide rigoureusement le contrat d'un plan avec diagnostics IA."""
    from tools.cli import resolve_video_path

    video_path = resolve_video_path(args.video)
    is_json = getattr(args, "json", False)

    report = validate_curated_plan_strict(
        plan_path_or_dict=args.plan,
        video_path=video_path,
        require_editorial=args.require_editorial
    )

    if is_json:
        print(json.dumps(report, indent=2, ensure_ascii=False))
        if not report["valid"]:
            sys.exit(1)
        return

    # Mode texte avec affichage des suggestions chirurgicales
    if not report["valid"]:
        print(f"\n❌ [Guardrail Agent] Plan non conforme ({report['error_count']} erreur(s)) :")
        for diag in report["diagnostics"]:
            code = diag.get("code", "ERROR")
            msg = diag.get("message", "")
            sugg = diag.get("suggested_fix")
            if sugg:
                print(f"   [{code}] {msg} ➔ Correction suggérée : {sugg}")
            else:
                print(f"   [{code}] {msg}")
        print("\nCorrigez le plan.json selon ces diagnostics avant de relancer le batch.\n")
        raise ValueError(f"Plan invalide : {report['diagnostics'][0].get('message')}")

    clips, transcript = load_curated_plan(args.plan, video_path, args.require_editorial)
    print(f"✅ Plan valide : {len(clips)} clips approuvés (transcript: {transcript}).")


def cmd_curate(args):
    """Exécute la curation autonome par LLM direct (Chantier 5)."""
    import tools.cli as cli
    from tools.curate_llm import curate_transcript_with_llm

    video_path = cli.resolve_video_path(args.video)
    stem = Path(video_path).stem
    cli.check_and_clean_on_video_switch(stem, verbose=not getattr(args, "json", False))

    transcript_file = getattr(args, "transcript", None)
    if not transcript_file:
        cand = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        if cand.exists():
            transcript_file = cand
        else:
            if not getattr(args, "json", False):
                print(f"🎙️ Transcription Whisper de la source {video_path}...")
            cli.process_video_to_transcript(
                video_path=video_path,
                model_size=getattr(args, "model", DEFAULT_WHISPER_MODEL),
                output_json=cand
            )
            transcript_file = cand

    result = curate_transcript_with_llm(
        video_path=video_path,
        transcript_path=transcript_file,
        count=args.count,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        campaign_name=getattr(args, "campaign", None),
        genre=getattr(args, "genre", "auto")
    )

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        if result["status"] == "success":
            print("\n" + "=" * 60)
            print("✨ CURATION AUTONOME RÉUSSIE !")
            print("=" * 60)
            print(f"📁 Plan certifié : {result['plan_path']}")
            print(f"🎬 Clips retenus : {result['clips_count']}")
            for idx, c in enumerate(result["clips"], start=1):
                print(f"  [{idx:02d}] {c['start']}s -> {c['end']}s : \"{c['hook_title']}\"")
        elif result["status"] == "api_unavailable":
            print(f"\n⚠️ [Shorty Curation] API indisponible ({result.get('reason')}).")
            print(f"👉 Handoff prêt pour délégation sous-agent : {result.get('request_path')}")
        else:
            print(f"\n❌ Erreur curation : {result.get('message')}")

    if getattr(args, "render", False) and result.get("valid"):
        setattr(args, "clips", result["plan_path"])
        cli.cmd_batch(args)
