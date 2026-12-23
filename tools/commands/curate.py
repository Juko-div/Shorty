"""
Module de curation et préparation pour Agents IA (auto, analyze, curate-check).
Fournit un retour JSON strict pour les agents et intègre les guardrails anti-divagation.
"""

import sys
import json
import math
from contextlib import nullcontext, redirect_stdout
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Dict, Optional

from config import (
    DEFAULT_OUTPUT_DIR,
    DEFAULT_TEMP_DIR,
    DEFAULT_WHISPER_MODEL,
    DEFAULT_WHISPER_BEAM_SIZE,
)
from tools.cleanup import check_and_clean_on_video_switch
from tools.transcriber import process_video_to_transcript
from tools.campaign import load_campaign_profile, apply_campaign_and_layout_defaults, resolve_framing_focus
from tools.layout_specs import validate_and_sanitize_layout_options
from tools.ffmpeg import get_video_metadata
from tools.captions import clean_topic_name
from tools.curation import (
    prepare_curation,
    load_curated_plan,
    autofix_curated_plan,
    prepare_captions_handoff,
)
from tools.curation_guard import validate_curated_plan_strict
from tools.editorial_policy import read_editorial_preferences


def _apply_curation_constraints(args, campaign, source_duration):
    campaign = campaign or {}
    read_editorial_preferences(campaign)
    genre = (getattr(args, "genre", None) or "auto").lower()
    if genre == "auto":
        genre = (campaign.get("genre") or "auto").lower()

    campaign_min = float(campaign["min_duration"]) if "min_duration" in campaign else None
    campaign_max = float(campaign["max_duration"]) if "max_duration" in campaign else None
    minimum = getattr(args, "min_duration", None)
    maximum = getattr(args, "max_duration", None)
    if minimum is None:
        minimum = campaign_min if campaign_min is not None else 0.0
    elif campaign_min is not None:
        minimum = max(minimum, campaign_min)
    if maximum is None:
        maximum = campaign_max if campaign_max is not None else source_duration
    elif campaign_max is not None:
        maximum = min(maximum, campaign_max)

    maximum = min(maximum, source_duration)
    if not (math.isfinite(minimum) and math.isfinite(maximum) and 0 <= minimum <= maximum and maximum > 0):
        raise ValueError(f"Bornes de curation incompatibles : {minimum:g} s à {maximum:g} s")
    args.genre = genre
    args.min_duration = minimum
    args.max_duration = maximum


def _enrich_source_speakers(args, video_path, transcript_data, campaign):
    from tools.source_timeline import enrich_speaker_timeline

    focus = resolve_framing_focus(args, campaign)
    campaign_pack = getattr(args, "curation_directory", None) is not None
    if focus == "scene" or (campaign_pack and args.genre != "podcast" and focus != "speaker"):
        has_source_speakers = any(word.get("speaker") for word in transcript_data.get("words", []))
        transcript_data["speaker_analysis"] = {
            "status": "provided_by_transcriber" if has_source_speakers else "not_requested"
        }
        return
    with redirect_stdout(sys.stderr) if getattr(args, "json", False) else nullcontext():
        enrich_speaker_timeline(video_path, transcript_data)


def _prepare_agent_curation(args, video_path, transcript_data):
    campaign = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    _enrich_source_speakers(args, video_path, transcript_data, campaign)
    destination = getattr(args, "curation_directory", None) or Path("campaigns/curation") / Path(video_path).stem
    request = prepare_curation(
        video_path,
        transcript_data,
        destination,
        args.count,
        args.min_duration,
        args.max_duration,
        getattr(args, "genre", "auto"),
        campaign=campaign,
        render_options={
            key: getattr(args, key, None)
            for key in (
                "mode", "sub_template", "no_subs", "no_title", "watermark",
                "guest_name", "title_duration", "bleep", "bleep_sound", "duo_mode",
                "source_captions", "framing_focus",
            )
        }
    )
    curation_view_path = destination / "curation_view.md"
    curator_prompt_path = destination / "curator_prompt.md"
    plan_dest = destination / "plan.json"
    campaign_flag = f" --campaign {args.campaign}" if getattr(args, "campaign", None) else ""
    next_steps = [
        f"1. Déléguer au sous-agent `shortform-curator` en lui fournissant `{curator_prompt_path}` et `{curation_view_path}` (plus `transcript.json` pour les bornes exactes).",
        f"2. Écrire le plan retourné par le sous-agent dans `{plan_dest}`.",
        f"3. Valider : `python shorty.py curate-check {plan_dest} --video \"{video_path}\"{campaign_flag} --fix`",
        f"4. Rendre : `python shorty.py batch \"{video_path}\" --clips {plan_dest}{campaign_flag}`",
        f"5. Auditer : `python shorty.py qa output/<dossier>{campaign_flag}`",
    ]
    if getattr(args, "json", False):
        output = {
            "status": "curation_requested",
            "delegation_required": True,
            "delegate_to": "shortform-curator",
            "request_path": str(request.resolve()),
            "transcript_path": str((destination / "transcript.json").resolve()),
            "speaker_analysis_status": transcript_data["speaker_analysis"]["status"],
            "curation_view_path": str(curation_view_path.resolve()),
            "curator_prompt_path": str(curator_prompt_path.resolve()),
            "instructions_path": str((destination / "instructions.md").resolve()),
            "plan_destination": str(plan_dest.resolve()),
            "source_path": str(Path(video_path).resolve()),
            "count_target": args.count,
            "min_duration": args.min_duration,
            "max_duration": args.max_duration,
            "next_steps": next_steps,
        }
        print(json.dumps(output, indent=2, ensure_ascii=False))
    else:
        print(f"\n🤝 DÉLÉGATION SOUS-AGENT REQUISE (`shortform-curator`)")
        print(f"   • Prompt prêt à déléguer : {curator_prompt_path}")
        print(f"   • Vue complète chapitrée : {curation_view_path}")
        print(f"   • Requête & contraintes  : {request}")
        print(f"   • Destination du plan    : {plan_dest}")
        print("   👉 Ne pas sélectionner à la volée dans le fil principal : déléguer au sous-agent `shortform-curator`, puis lancer `curate-check --fix` et `batch`.")
    return request


def cmd_auto(args):
    """Prépare la source et le dossier de curation pour délégation sous-agent."""
    import tools.cli as cli

    is_json = getattr(args, "json", False)
    if not is_json:
        print("\n" + "=" * 60)
        print("🚀 SHORTY AI - PRÉPARATION POUR CURATION DÉLÉGUÉE (ZÉRO API)")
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
    _apply_curation_constraints(args, campaign_data, meta['duration'])
    aspect_ratio = meta.get("aspect_ratio", meta["width"] / max(1, meta["height"]))
    is_vertical = aspect_ratio <= 0.65
    if not is_json:
        print(f"\n🎬 Fichier source : {video_path}")
        print(f"📊 Résolution : {meta['width']}x{meta['height']} | Durée : {meta['duration'] / 60.0:.1f} min ({meta['duration']}s)")

    apply_campaign_and_layout_defaults(args, campaign_data, is_vertical=is_vertical, is_json=is_json)

    # Transcription 100% locale (Whisper)
    if not is_json:
        print("\n--- ÉTAPE 1 : TRANSCRIPTION AUDIO MOT-À-MOT (LOCALE) ---")
    transcript_file = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
    transcript_data = cli.process_video_to_transcript(
        video_path=video_path,
        model_size=args.model,
        language=args.lang,
        output_json=transcript_file,
        force_recompute=args.force_transcribe,
        initial_prompt=getattr(args, "prompt", None),
        beam_size=getattr(args, "beam_size", DEFAULT_WHISPER_BEAM_SIZE),
        gemini_refine=False,
        use_youtube_subs=getattr(args, "use_yt_subs", False),
    )

    cli._prepare_agent_curation(args, video_path, transcript_data)


@dataclass
class AnalysisRequest:
    """Passage à préparer pour la curation, avec les valeurs par défaut de la commande `analyze`."""
    video: str
    campaign: Optional[str] = None
    count: int = 25
    curation_directory: Optional[Path] = None
    genre: str = "auto"
    min_duration: Optional[float] = None
    max_duration: Optional[float] = None
    model: str = DEFAULT_WHISPER_MODEL
    beam_size: int = DEFAULT_WHISPER_BEAM_SIZE
    use_yt_subs: bool = False
    prompt: Optional[str] = None
    lang: Optional[str] = None
    framing_focus: Optional[str] = None
    heuristic_hints: bool = False
    json: bool = False


def cmd_analyze(args):
    """Prépare le transcript local et le pack de délégation sous-agent. Accepte aussi une AnalysisRequest."""
    import tools.cli as cli

    campaign = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    if not getattr(args, "prompt", None) and campaign:
        args.prompt = campaign.get("initial_prompt")
    with redirect_stdout(sys.stderr) if getattr(args, "json", False) else nullcontext():
        video_path = cli.resolve_video_path(args.video)
        _apply_curation_constraints(args, campaign, cli.get_video_metadata(video_path)['duration'])
        stem = Path(video_path).stem
        cli.check_and_clean_on_video_switch(stem, verbose=not getattr(args, "json", False))
        transcript_file = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        transcript_data = cli.process_video_to_transcript(
            video_path=video_path,
            model_size=getattr(args, "model", DEFAULT_WHISPER_MODEL),
            output_json=transcript_file,
            language=getattr(args, "lang", None),
            initial_prompt=getattr(args, "prompt", None),
            beam_size=getattr(args, "beam_size", DEFAULT_WHISPER_BEAM_SIZE),
            gemini_refine=False,
            use_youtube_subs=getattr(args, "use_yt_subs", False),
        )

    request = cli._prepare_agent_curation(args, video_path, transcript_data)
    if not getattr(args, "heuristic_hints", False):
        return request
    print("Indices heuristiques NON APPROUVÉS, jamais un plan de production.")
    user_genre = getattr(args, "genre", "auto")
    clips = cli.detect_viral_segments(
        transcript_data=transcript_data,
        min_duration=args.min_duration or min(15.0, args.max_duration),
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


def cmd_curate_fix(args):
    """Répare automatiquement la plomberie et les bornes mot-à-mot d'un plan.json."""
    from tools.cli import resolve_video_path

    video_path = resolve_video_path(args.video)
    is_json = getattr(args, "json", False)

    fix_report = autofix_curated_plan(
        plan_path=args.plan,
        video_path=video_path,
        transcript_path=getattr(args, "transcript", None),
        reviewer_name=getattr(args, "reviewer", None),
        write_back=not getattr(args, "dry_run", False),
    )

    if is_json:
        print(json.dumps(fix_report, indent=2, ensure_ascii=False))
        return fix_report

    print(f"\n🔧 [Shorty Curate-Fix] Plan traité : {fix_report['plan_path']}")
    print(f"   Modifications appliquées : {len(fix_report['changes'])}")
    for ch in fix_report["changes"]:
        print(f"   - {ch}")
    if fix_report["valid_after_fix"]:
        print("   ✅ Le plan est désormais 100% conforme au guardrail.")
    else:
        print(f"   ⚠️ {len(fix_report['remaining_diagnostics'])} anomalie(s) sémantique(s) restante(s) à corriger :")
        for diag in fix_report["remaining_diagnostics"]:
            print(f"      [{diag.get('code')}] {diag.get('message')}")
    print("")
    return fix_report


def cmd_curate_check(args):
    """Valide rigoureusement le contrat d'un plan avec diagnostics IA et score qualité éditoriale."""
    from tools.cli import resolve_video_path

    video_path = resolve_video_path(args.video)
    is_json = getattr(args, "json", False)

    campaign_data = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    min_dur = campaign_data.get("min_duration") if campaign_data else None
    max_dur = campaign_data.get("max_duration") if campaign_data else None

    if getattr(args, "fix", False):
        autofix_curated_plan(plan_path=args.plan, video_path=video_path, write_back=True)

    report = validate_curated_plan_strict(
        plan_path_or_dict=args.plan,
        video_path=video_path,
        require_editorial=args.require_editorial,
        min_duration=min_dur,
        max_duration=max_dur,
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
        print("\nAstuce : lancez 'python shorty.py curate-fix PLAN.json --video VIDEO' pour réparer automatiquement SHA-256, métadonnées et mots tronqués.")
        print("Corrigez le plan.json selon ces diagnostics avant de relancer le batch.\n")
        raise ValueError(f"Plan invalide : {report['diagnostics'][0].get('message')}")

    clips, transcript = load_curated_plan(
        args.plan,
        video_path,
        args.require_editorial,
        minimum=min_dur or 0,
        maximum=max_dur or float("inf"),
    )
    score = report.get("plan_quality_score")
    score_str = f" | Score qualité éditoriale : {score}/100" if score is not None else ""
    print(f"✅ Plan valide : {len(clips)} clips approuvés{score_str} (transcript: {transcript}).")
    warnings = [d for d in report.get("diagnostics", []) if d.get("severity") == "warning"]
    if warnings:
        print(f"⚠️ {len(warnings)} recommandation(s) éditoriale(s) non bloquante(s) :")
        for w in warnings:
            print(f"   [{w.get('code')}] {w.get('message')}")


def cmd_prepare_captions(args):
    """Prépare le dossier de délégation pour le sous-agent `shorty-editorial-director` (zéro API)."""
    import tools.cli as cli

    plan_path = Path(args.plan)
    video_arg = getattr(args, "video", None)
    if video_arg:
        video_path = cli.resolve_video_path(video_arg)
    else:
        plan_data = json.loads(plan_path.read_text(encoding="utf-8"))
        raw_source = plan_data.get("source_path") or plan_data.get("video_path")
        if not raw_source:
            raise ValueError("Spécifiez --video ou assurez-vous que source_path est renseigné dans plan.json.")
        video_path = cli.resolve_video_path(raw_source)

    result = prepare_captions_handoff(
        plan_path=plan_path,
        video_path=video_path,
        style=getattr(args, "style", "editorial"),
    )

    if getattr(args, "json", False):
        print(json.dumps(result, indent=2, ensure_ascii=False))
        return result

    print("\n" + "=" * 62)
    print(f"🎨 DÉLÉGATION CAPTIONS PRÊTE (`shorty-editorial-director` | style: {result['style']})")
    print("=" * 62)
    print(f"• Prompt prêt à déléguer : {result['director_prompt_path']}")
    print(f"• Manifeste des clips    : {result['manifest_path']} ({result['clips_count']} clip(s))")
    print(f"• Charte machine unique  : {result['style_charter_path']}")
    print("👉 Déléguer au sous-agent `shorty-editorial-director` avec le prompt ci-dessus,")
    print("   puis vérifier `curate-check --require-editorial` et lancer `batch`.\n")
    return result


def cmd_curate(args):
    """
    Orchestrateur de curation 100% délégation sous-agent (Zéro API externe).
    - Sans `--plan` : prépare le transcript local (Whisper) + le pack de délégation complet
      (`curator_prompt.md`, `curation_view.md`, `transcript.json`, `request.json`) pour `shortform-curator`.
    - Avec `--plan` : répare optionnellement (`--fix`), valide le plan certifié retourné par le sous-agent
      et lance `batch` si `--render` est demandé.
    """
    import tools.cli as cli

    video_path = cli.resolve_video_path(args.video)
    stem = Path(video_path).stem
    is_json = getattr(args, "json", False)
    cli.check_and_clean_on_video_switch(stem, verbose=not is_json)

    campaign_data = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None

    # Mode reprise post-délégation : un plan produit par shortform-curator est fourni
    plan_arg = getattr(args, "plan", None)
    if plan_arg:
        plan_path = Path(plan_arg)
        if getattr(args, "fix", False):
            autofix_curated_plan(plan_path=plan_path, video_path=video_path, write_back=True)

        min_dur = campaign_data.get("min_duration") if campaign_data else None
        max_dur = campaign_data.get("max_duration") if campaign_data else None
        require_editorial = (
            getattr(args, "sub_template", "karaoke") in ("editorial_hybrid", "editorial", "editorial_cinema")
            and not getattr(args, "no_subs", False)
        )
        report = validate_curated_plan_strict(
            plan_path_or_dict=plan_path,
            video_path=video_path,
            require_editorial=require_editorial,
            min_duration=min_dur,
            max_duration=max_dur,
        )
        result = {
            "status": "approved" if report["valid"] else "invalid_plan",
            "valid": report["valid"],
            "plan_path": str(plan_path.resolve()),
            "plan_quality_score": report.get("plan_quality_score"),
            "clips_count": len(report.get("clips_summary", [])),
            "error_count": report.get("error_count", 0),
            "warning_count": report.get("warning_count", 0),
            "diagnostics": report.get("diagnostics", []),
        }
        if is_json and not (getattr(args, "render", False) and report["valid"]):
            print(json.dumps(result, indent=2, ensure_ascii=False))
        elif not is_json:
            if report["valid"]:
                print(f"\n✅ Plan sous-agent validé : {result['clips_count']} clip(s) | Score qualité : {result['plan_quality_score']}/100")
            else:
                print(f"\n❌ Plan sous-agent invalide ({result['error_count']} erreur(s)) :")
                for d in result["diagnostics"]:
                    if d.get("severity", "error") == "error":
                        print(f"   [{d.get('code')}] {d.get('message')}")
        if not report["valid"]:
            sys.exit(1)
        if getattr(args, "render", False):
            setattr(args, "clips", str(plan_path))
            cli.cmd_batch(args)
        return result

    # Mode préparation (zéro API externe) : transcription locale + génération du pack de délégation
    _apply_curation_constraints(args, campaign_data, cli.get_video_metadata(video_path)['duration'])
    transcript_file = getattr(args, "transcript", None)
    if not transcript_file:
        cand = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        with redirect_stdout(sys.stderr) if is_json else nullcontext():
            transcript_data = cli.process_video_to_transcript(
                video_path=video_path,
                model_size=getattr(args, "model", DEFAULT_WHISPER_MODEL),
                output_json=cand,
                language=getattr(args, "lang", None),
                initial_prompt=getattr(args, "prompt", None) or (campaign_data or {}).get("initial_prompt"),
                gemini_refine=False,
                use_youtube_subs=getattr(args, "use_yt_subs", False),
            )
    else:
        with open(transcript_file, "r", encoding="utf-8") as tf:
            transcript_data = json.load(tf)

    _enrich_source_speakers(args, video_path, transcript_data, campaign_data)
    destination = Path("campaigns/curation") / stem
    request_path = prepare_curation(
        video=video_path,
        transcript=transcript_data,
        directory=destination,
        count=args.count,
        minimum=args.min_duration,
        maximum=args.max_duration,
        genre=getattr(args, "genre", "auto"),
        campaign=campaign_data,
        render_options={
            key: getattr(args, key, None)
            for key in (
                "mode", "sub_template", "no_subs", "no_title", "watermark",
                "guest_name", "title_duration", "bleep", "bleep_sound", "duo_mode",
                "source_captions", "framing_focus",
            )
        },
    )

    curator_prompt_path = destination / "curator_prompt.md"
    curation_view_path = destination / "curation_view.md"
    plan_dest = destination / "plan.json"
    campaign_flag = f" --campaign {args.campaign}" if getattr(args, "campaign", None) else ""
    result = {
        "status": "delegation_required",
        "delegation_required": True,
        "delegate_to": "shortform-curator",
        "mode": "subagent_delegation_zero_api",
        "source_path": str(Path(video_path).resolve()),
        "request_path": str(request_path.resolve()),
        "transcript_path": str((destination / "transcript.json").resolve()),
        "curation_view_path": str(curation_view_path.resolve()),
        "curator_prompt_path": str(curator_prompt_path.resolve()),
        "instructions_path": str((destination / "instructions.md").resolve()),
        "plan_destination": str(plan_dest.resolve()),
        "count_target": args.count,
        "min_duration": args.min_duration,
        "max_duration": args.max_duration,
        "next_steps": [
            f"1. Déléguer la sélection des clips au sous-agent `shortform-curator` avec `{curator_prompt_path}` et `{curation_view_path}`.",
            f"2. Sauvegarder le plan JSON certifié dans `{plan_dest}`.",
            f"3. Reprendre et rendre : `python shorty.py curate \"{video_path}\" --plan {plan_dest}{campaign_flag} --fix --render` (ou `curate-check --fix` puis `batch`).",
        ],
    }

    if is_json:
        print(json.dumps(result, indent=2, ensure_ascii=False))
    else:
        print("\n" + "=" * 62)
        print("🤝 SHORTY AI — DÉLÉGATION SOUS-AGENT REQUISE (ZÉRO API)")
        print("=" * 62)
        print(f"• Sous-agent cible       : shortform-curator")
        print(f"• Prompt prêt à déléguer : {curator_prompt_path}")
        print(f"• Transcript chapitré    : {curation_view_path}")
        print(f"• Destination du plan    : {plan_dest}")
        print("\nÉtapes suivantes pour l'agent hôte (Antigravity / Codex) :")
        for step in result["next_steps"]:
            print(f"  {step}")
        print("=" * 62 + "\n")
    return result

