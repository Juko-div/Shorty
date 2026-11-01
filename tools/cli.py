"""
Interface en ligne de commande (CLI) de Shorty AI.
Fournit une suite complète d'outils professionnels pour automatiser
la création de Shorts / Reels / TikToks à haute rétention.
"""

import os
import sys
import json
import glob
import argparse
import threading
import concurrent.futures
from pathlib import Path

# Encodage UTF-8 pour Windows PowerShell
if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from config import (
    VERSION,
    SUBTITLE_TEMPLATES,
    DEFAULT_INPUT_DIR,
    DEFAULT_OUTPUT_DIR,
    DEFAULT_TEMP_DIR,
    DEFAULT_EXPERIMENTS_INPUT_DIR,
    DEFAULT_PREVIEWS_DIR,
    DEFAULT_WHISPER_MODEL,
)
from tools.ffmpeg import get_ffmpeg_exe, get_optimal_encoder, get_video_metadata, test_encoder_support
from tools.downloader import download_youtube_video
from tools.cleanup import cleanup_temp_files, check_and_clean_on_video_switch, get_last_processed_video
from tools.transcriber import process_video_to_transcript
from tools.detector import detect_viral_segments
from tools.cutter import cut_and_reframe
from tools.subtitles import get_available_templates
from tools.captions import (
    generate_social_caption,
    save_or_update_caption_file,
    extract_text_from_transcript,
    clean_topic_name
)
from tools.campaign import load_campaign_profile, format_campaign_caption, CAMPAIGNS_DIR
from tools.subtitles_detector import detect_burned_in_subtitles
from tools.bleeper import audit_transcript_profanities, BLEEP_SOUND_REGISTRY
from tools.layout_specs import (
    load_formats_spec,
    get_format_spec,
    get_all_formats,
    resolve_format_id,
    validate_and_sanitize_layout_options
)

def resolve_video_path(video_arg: str) -> str:
    """Résout le chemin d'une vidéo locale ou la télécharge si c'est une URL."""
    if video_arg.startswith("http://") or video_arg.startswith("https://"):
        print(f"\n[Shorty] 🌐 Détection d'un lien web. Téléchargement préalable...")
        return download_youtube_video(video_arg, output_dir=DEFAULT_INPUT_DIR)

    v_path = Path(video_arg)
    if v_path.exists():
        return str(v_path.resolve())

    # Recherche dans input/
    candidate = DEFAULT_INPUT_DIR / video_arg
    if candidate.exists():
        return str(candidate.resolve())

    matches = list(DEFAULT_INPUT_DIR.glob(f"*{video_arg}*"))
    if matches:
        return str(matches[0].resolve())

    # Recherche dans experiments/inputs/ (Shorty Lab)
    if DEFAULT_EXPERIMENTS_INPUT_DIR.exists():
        exp_candidate = DEFAULT_EXPERIMENTS_INPUT_DIR / video_arg
        if exp_candidate.exists():
            return str(exp_candidate.resolve())

        exp_matches = list(DEFAULT_EXPERIMENTS_INPUT_DIR.glob(f"*{video_arg}*"))
        if exp_matches:
            return str(exp_matches[0].resolve())

    raise FileNotFoundError(
        f"Vidéo introuvable : '{video_arg}' (ni dans le répertoire courant, ni dans input/, ni dans experiments/inputs/)"
    )

def cmd_auto(args):
    """Pipeline 100% autonome : Téléchargement -> Transcription -> Détection IA -> Rendu par lot."""
    print("\n" + "=" * 60)
    print("🚀 SHORTY AI - PIPELINE AUTONOME COMPLET")
    print("=" * 60)

    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    check_and_clean_on_video_switch(stem)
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
    if campaign_data:
        print(f"\n📢 [Shorty Campaign] Profil appliqué : {campaign_data.get('name', args.campaign)}")
        if "min_duration" in campaign_data and args.min_duration == 30.0:
            args.min_duration = campaign_data["min_duration"]
        if "max_duration" in campaign_data and args.max_duration == 60.0:
            args.max_duration = campaign_data["max_duration"]
        if "sub_template" in campaign_data and args.sub_template == "karaoke":
            args.sub_template = campaign_data["sub_template"]
        if getattr(args, "duo_mode", None) is None and "duo_mode" in campaign_data:
            args.duo_mode = campaign_data["duo_mode"]
        if campaign_data.get("no_title"):
            args.no_title = True
        if campaign_data.get("bleep"):
            args.bleep = True
        if campaign_data.get("bleep_sound"):
            args.bleep_sound = campaign_data.get("bleep_sound")
        if campaign_data.get("money_sfx"):
            args.money_sfx = True
        if campaign_data.get("initial_prompt") and not getattr(args, "prompt", None):
            args.prompt = campaign_data.get("initial_prompt")

    # Résolution du mode de cadrage (l'argument CLI explicite prévaut toujours)
    if getattr(args, "mode", None) is None:
        args.mode = campaign_data.get("default_mode", "full") if campaign_data else "full"
    elif args.mode == "1:1":
        args.mode = "square"

    print(f"\n🎬 Fichier source : {video_path}")
    meta = get_video_metadata(video_path)
    aspect_ratio = meta.get("aspect_ratio", meta["width"] / max(1, meta["height"]))
    is_vertical = aspect_ratio <= 0.65
    print(f"📊 Résolution : {meta['width']}x{meta['height']} | Durée : {meta['duration'] / 60.0:.1f} min ({meta['duration']}s)")
    if is_vertical:
        print(f"📐 [Shorty Auto-Detect] Vidéo verticale 9:16 native détectée ({meta['width']}x{meta['height']}).")
        if args.mode == "smart":
            print(f"   ➔ Mode 'full' (plein écran natif) appliqué automatiquement pour éviter tout rognage carré.")
            args.mode = "full"

    # Validation et assainissement selon formats_spec.json
    t_dur = getattr(args, "title_duration", None)
    if t_dur is None and campaign_data:
        t_dur = campaign_data.get("title_duration")
    fmt_mode, fmt_duo, _, args.title_duration, fmt_warnings = validate_and_sanitize_layout_options(
        mode=args.mode,
        duo_mode=getattr(args, "duo_mode", "speaker"),
        enable_title=not getattr(args, "no_title", False),
        title_duration=t_dur
    )
    for w in fmt_warnings:
        print(f"⚠️ [Shorty Formats] {w}")
    args.mode = fmt_mode
    args.duo_mode = fmt_duo

    # Détection automatique de sous-titres incrustés (Chantier 02 de la Roadmap)
    if not getattr(args, "no_subs", False) and not getattr(args, "force_subs", False) and args.sub_template != "none":
        print("🔍 [Shorty Vision] Analyse de la vidéo pour sous-titres incrustés...")
        sub_info = detect_burned_in_subtitles(video_path)
        if sub_info.get("has_subtitles"):
            args.no_subs = True
            print(f"   ⚠️ Sous-titres incrustés détectés ({sub_info['positive_frames']}/{sub_info['total_sampled']} frames, {sub_info.get('total_chars_found', 0)} caractères).")
            print(f"   ➔ Mode '--no-subs' activé automatiquement pour éviter les superpositions (utilisez --force-subs pour outrepasser).")
        else:
            print(f"   ✅ Aucun sous-titre incrusté détecté. Prêt pour le sous-titrage Shorty.")

    # 1. Transcription (avec cache)
    print("\n--- ÉTAPE 1 : TRANSCRIPTION AUDIO MOT-À-MOT ---")
    transcript_file = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
    transcript_data = process_video_to_transcript(
        video_path=video_path,
        model_size=args.model,
        language=args.lang,
        output_json=transcript_file,
        force_recompute=args.force_transcribe,
        initial_prompt=getattr(args, "prompt", None)
    )

    # 2. Détection des hooks
    print("\n--- ÉTAPE 2 : DÉTECTION DES MOMENTS VIRAUX ---")
    clips = detect_viral_segments(
        transcript_data=transcript_data,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        max_clips=args.count,
        language=args.lang
    )

    if not clips:
        print("❌ Aucun extrait viral n'a pu être détecté automatiquement.")
        return

    print(f"✨ {len(clips)} extraits à haute rétention détectés :\n")
    for c in clips:
        print(f"  [{c['index']:02d}] {c['start']:6.1f}s -> {c['end']:6.1f}s ({c['duration']:4.1f}s) | Score: {c['score']:4.1f}")
        print(f"       Titre : \"{c['hook_title']}\"")

    # Sauvegarde du plan de production
    clips_plan_file = DEFAULT_TEMP_DIR / f"{stem}_detected_clips.json"
    with open(clips_plan_file, "w", encoding="utf-8") as f:
        json.dump(clips, f, ensure_ascii=False, indent=2)
    print(f"\n📋 Plan de production sauvegardé dans : {clips_plan_file}")

    if args.dry_run:
        print("\n🔍 Mode simulation (--dry-run) : Aucun rendu exécuté.")
        return

    # 3. Rendu par lot
    print("\n--- ÉTAPE 3 : RENDU VIDÉO HAUTE PERFORMANCE ---")
    out_dir.mkdir(parents=True, exist_ok=True)

    workers = getattr(args, "workers", 1) or 1
    print_lock = threading.Lock()
    total = len(clips)

    def _render_auto_clip(item):
        idx, c = item
        out_name = out_dir / f"{clean_base}_{idx:03d}.mp4"
        with print_lock:
            print(f"\n🎬 Rendu [{idx}/{total}] : {out_name.name}")
        enable_subs = not getattr(args, "no_subs", False) and args.sub_template != "none"
        enable_title = not getattr(args, "no_title", False)
        if args.mode.lower() in ["tri-zone", "smart", "1:1", "square"]:
            title_duration = None
        
        watermark_path = getattr(args, "watermark", None)
        watermark_config = None
        if campaign_data and campaign_data.get("watermark"):
            wm_info = campaign_data["watermark"]
            watermark_path = watermark_path or wm_info.get("file")
            watermark_config = wm_info

        title_duration = getattr(args, "title_duration", None)
        guest_name = getattr(args, "guest_name", None)
        if campaign_data:
            if title_duration is None:
                title_duration = campaign_data.get("title_duration")
            if guest_name is None:
                guest_name = campaign_data.get("guest_name")

        out_path = cut_and_reframe(
            video_path=video_path,
            start_time=c["start"],
            end_time=c["end"],
            mode=args.mode,
            is_podcast=args.podcast,
            hook_title=c["hook_title"] if enable_title else None,
            transcript_path=transcript_file,
            output_path=out_name,
            sub_template=args.sub_template,
            encoder=args.encoder,
            enable_subtitles=enable_subs,
            enable_title=enable_title,
            duo_mode=getattr(args, "duo_mode", "speaker"),
            watermark_path=watermark_path,
            watermark_config=watermark_config,
            title_duration=title_duration,
            guest_name=guest_name,
            title_keywords=c.get("keywords") or c.get("title_keywords") or getattr(args, "title_keywords", None),
            bleep=getattr(args, "bleep", False),
            bleep_sound=getattr(args, "bleep_sound", "duck"),
            money_sfx=getattr(args, "money_sfx", False),
            exposure=getattr(args, "exposure", None) if getattr(args, "exposure", None) is not None else (campaign_data.get("exposure") if campaign_data else None),
            sharpen=getattr(args, "sharpen", False) or (campaign_data.get("sharpen", False) if campaign_data else False),
            video_filter=getattr(args, "video_filter", None) or (campaign_data.get("video_filter") if campaign_data else None),
            square_bg=getattr(args, "square_bg", None) or (campaign_data.get("square_bg") if campaign_data else "blur") or "blur"
        )

        clip_caption = format_campaign_caption(campaign_data, c["hook_title"]) if campaign_data else c["caption"]
        return {
            "index": idx,
            "title": c["hook_title"],
            "file": out_path,
            "caption": clip_caption
        }

    tasks = list(enumerate(clips, start=1))
    if workers > 1:
        print(f"\n⚡ Rendu multi-threads actif : {workers} workers simultanés.")
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            rendered_files = list(executor.map(_render_auto_clip, tasks))
        rendered_files = sorted(rendered_files, key=lambda x: x["index"])
    else:
        rendered_files = [_render_auto_clip(t) for t in tasks]

    # 4. Rapport final avec légendes prêtes à publier
    captions_file = out_dir / "captions_ready_to_post.json"
    with open(captions_file, "w", encoding="utf-8") as f:
        json.dump(rendered_files, f, ensure_ascii=False, indent=2)

    print("\n" + "=" * 60)
    print(f"🎉 SUCCÈS : {len(rendered_files)} SHORTS GÉNÉRÉS DANS {out_dir}/")
    print(f"📝 Légendes et hashtags prêts à poster : {captions_file}")
    print("=" * 60 + "\n")

def cmd_render(args):
    """Découpe et exporte un Short individuel avec paramètres sur mesure."""
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    check_and_clean_on_video_switch(stem)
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
    sub_dir = DEFAULT_OUTPUT_DIR / clean_base

    # Profil de campagne (Whop Content Rewards, sponsors, etc.)
    campaign_data = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    if campaign_data:
        print(f"\n📢 [Shorty Campaign] Profil appliqué : {campaign_data.get('name', args.campaign)}")
        if "sub_template" in campaign_data and args.sub_template == "karaoke":
            args.sub_template = campaign_data["sub_template"]
        if getattr(args, "duo_mode", None) is None and "duo_mode" in campaign_data:
            args.duo_mode = campaign_data["duo_mode"]
        if campaign_data.get("no_title"):
            args.no_title = True
        if campaign_data.get("bleep"):
            args.bleep = True
        if campaign_data.get("bleep_sound"):
            args.bleep_sound = campaign_data.get("bleep_sound")
        if campaign_data.get("money_sfx"):
            args.money_sfx = True
        if campaign_data.get("initial_prompt") and not getattr(args, "prompt", None):
            args.prompt = campaign_data.get("initial_prompt")

    # Résolution du mode de cadrage (l'argument CLI explicite prévaut toujours)
    if getattr(args, "mode", None) is None:
        args.mode = campaign_data.get("default_mode", "full") if campaign_data else "full"
    elif args.mode == "1:1":
        args.mode = "square"

    meta = get_video_metadata(video_path)
    aspect_ratio = meta.get("aspect_ratio", meta["width"] / max(1, meta["height"]))
    if aspect_ratio <= 0.65 and args.mode == "smart":
        print(f"📐 [Shorty Auto-Detect] Vidéo verticale 9:16 native ({meta['width']}x{meta['height']}) : mode 'full' appliqué.")
        args.mode = "full"

    # Validation et assainissement selon formats_spec.json
    t_dur = getattr(args, "title_duration", None)
    if t_dur is None and campaign_data:
        t_dur = campaign_data.get("title_duration")
    fmt_mode, fmt_duo, _, args.title_duration, fmt_warnings = validate_and_sanitize_layout_options(
        mode=args.mode,
        duo_mode=getattr(args, "duo_mode", "speaker"),
        enable_title=not getattr(args, "no_title", False),
        title_duration=t_dur
    )
    for w in fmt_warnings:
        print(f"⚠️ [Shorty Formats] {w}")
    args.mode = fmt_mode
    args.duo_mode = fmt_duo

    if args.output:
        out_name = args.output
        if not out_name.endswith(".mp4"):
            out_name += ".mp4"
        final_output = Path(out_name)
    else:
        sub_dir.mkdir(parents=True, exist_ok=True)
        final_output = sub_dir / f"{clean_base}_{args.index:03d}.mp4"

    # Vérification de l'existence du transcript
    transcript_to_use = args.transcript
    if not transcript_to_use or not os.path.exists(transcript_to_use):
        auto_candidate = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        if auto_candidate.exists():
            transcript_to_use = str(auto_candidate)
        else:
            default_cand = DEFAULT_TEMP_DIR / "transcript.json"
            if default_cand.exists():
                transcript_to_use = str(default_cand)
            else:
                transcript_to_use = None

    enable_subs = not getattr(args, "no_subs", False) and args.sub_template != "none"
    if enable_subs and not getattr(args, "force_subs", False):
        sub_info = detect_burned_in_subtitles(video_path)
        if sub_info.get("has_subtitles"):
            enable_subs = False
            print(f"🔍 [Shorty Vision] Sous-titres incrustés détectés ({sub_info['positive_frames']}/{sub_info['total_sampled']} frames) : Désactivation automatique pour éviter les superpositions.")
    enable_title = not getattr(args, "no_title", False)
    if args.mode.lower() in ["tri-zone", "smart", "1:1", "square"]:
        title_duration = None

    watermark_path = getattr(args, "watermark", None)
    watermark_config = None
    if campaign_data and campaign_data.get("watermark"):
        wm_info = campaign_data["watermark"]
        watermark_path = watermark_path or wm_info.get("file")
        watermark_config = wm_info

    title_duration = getattr(args, "title_duration", None)
    guest_name = getattr(args, "guest_name", None)
    if campaign_data:
        if title_duration is None:
            title_duration = campaign_data.get("title_duration")
        if guest_name is None:
            guest_name = campaign_data.get("guest_name")

    cut_and_reframe(
        video_path=video_path,
        start_time=args.start,
        end_time=args.end,
        mode=args.mode,
        is_podcast=args.podcast,
        hook_title=args.title if (enable_title and args.title) else None,
        transcript_path=transcript_to_use,
        output_path=final_output,
        sub_template=args.sub_template,
        encoder=args.encoder,
        snap_boundaries=not args.no_snap,
        enable_subtitles=enable_subs,
        enable_title=enable_title,
        duo_mode=getattr(args, "duo_mode", "split"),
        watermark_path=watermark_path,
        watermark_config=watermark_config,
        title_duration=title_duration,
        guest_name=guest_name,
        title_keywords=getattr(args, "title_keywords", None),
        bleep=getattr(args, "bleep", False),
        bleep_sound=getattr(args, "bleep_sound", "duck"),
        money_sfx=getattr(args, "money_sfx", False),
        exposure=getattr(args, "exposure", None) if getattr(args, "exposure", None) is not None else (campaign_data.get("exposure") if campaign_data else None),
        sharpen=getattr(args, "sharpen", False) or (campaign_data.get("sharpen", False) if campaign_data else False),
        video_filter=getattr(args, "video_filter", None) or (campaign_data.get("video_filter") if campaign_data else None),
        square_bg=getattr(args, "square_bg", None) or (campaign_data.get("square_bg") if campaign_data else "blur") or "blur"
    )

    # 4. Génération automatique et mise à jour de captions_ready_to_post.json
    hook_for_caption = args.title or stem.replace("_", " ").title()
    text_snippet = (
        extract_text_from_transcript(transcript_to_use, args.start, args.end, max_words=35)
        if transcript_to_use else ""
    )
    topic_name = clean_topic_name(stem)
    if campaign_data:
        caption = format_campaign_caption(campaign_data, hook_for_caption)
    else:
        caption = generate_social_caption(
            title=hook_for_caption,
            text=text_snippet,
            topic=topic_name,
            language=getattr(args, "lang", None)
        )

    cap_file = final_output.parent / "captions_ready_to_post.json"
    save_or_update_caption_file(
        captions_file=cap_file,
        video_path=final_output,
        title=hook_for_caption,
        caption=caption,
        index=args.index
    )

    print("\n" + "=" * 60)
    print("📝 LÉGENDE PRÊTE À POSTER (TikTok / Reels / Shorts) :")
    print("-" * 60)
    print(caption)
    print("-" * 60)
    print(f"💾 Sauvegardée dans : {cap_file}")
    print("=" * 60 + "\n")

def cmd_batch(args):
    """Exécute le rendu d'une liste complète d'extraits définie dans un fichier JSON."""
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    check_and_clean_on_video_switch(stem)
    clean_base = "".join(c for c in stem if c.isalnum()).lower() or "clip"

    # Profil de campagne (Whop Content Rewards, sponsors, etc.)
    campaign_data = load_campaign_profile(args.campaign) if getattr(args, "campaign", None) else None
    if campaign_data:
        print(f"\n📢 [Shorty Campaign] Profil appliqué : {campaign_data.get('name', args.campaign)}")
        if "sub_template" in campaign_data and args.sub_template == "karaoke":
            args.sub_template = campaign_data["sub_template"]
        if getattr(args, "duo_mode", None) is None and "duo_mode" in campaign_data:
            args.duo_mode = campaign_data["duo_mode"]
        if campaign_data.get("no_title"):
            args.no_title = True
        if campaign_data.get("bleep"):
            args.bleep = True
        if campaign_data.get("bleep_sound"):
            args.bleep_sound = campaign_data.get("bleep_sound")
        if campaign_data.get("money_sfx"):
            args.money_sfx = True
        if campaign_data.get("initial_prompt") and not getattr(args, "prompt", None):
            args.prompt = campaign_data.get("initial_prompt")

    # Résolution du mode de cadrage (l'argument CLI explicite prévaut toujours)
    if getattr(args, "mode", None) is None:
        args.mode = campaign_data.get("default_mode", "full") if campaign_data else "full"
    elif args.mode == "1:1":
        args.mode = "square"

    # Validation et assainissement selon formats_spec.json
    t_dur = getattr(args, "title_duration", None)
    if t_dur is None and campaign_data:
        t_dur = campaign_data.get("title_duration")
    fmt_mode, fmt_duo, _, args.title_duration, fmt_warnings = validate_and_sanitize_layout_options(
        mode=args.mode,
        duo_mode=getattr(args, "duo_mode", "speaker"),
        enable_title=not getattr(args, "no_title", False),
        title_duration=t_dur
    )
    for w in fmt_warnings:
        print(f"⚠️ [Shorty Formats] {w}")
    args.mode = fmt_mode
    args.duo_mode = fmt_duo

    with open(args.clips, "r", encoding="utf-8") as f:
        clips = json.load(f)

    if getattr(args, "out_dir", None):
        out_dir = Path(args.out_dir)
        clean_base = getattr(args, "prefix", None) or out_dir.name
    elif (DEFAULT_OUTPUT_DIR / stem).exists():
        out_dir = DEFAULT_OUTPUT_DIR / stem
    elif getattr(args, "prefix", None):
        clean_base = args.prefix
        out_dir = DEFAULT_OUTPUT_DIR / clean_base
    else:
        if len(clean_base) > 20:
            topic = clean_topic_name(stem)
            clean_base = "".join(c for c in topic if c.isalnum()).lower() or clean_base[:15]
        out_dir = DEFAULT_OUTPUT_DIR / clean_base
    out_dir.mkdir(parents=True, exist_ok=True)

    transcript_path = args.transcript
    if not transcript_path or not os.path.exists(transcript_path):
        cand = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        if cand.exists():
            transcript_path = str(cand)
        else:
            default_cand = DEFAULT_TEMP_DIR / "transcript.json"
            if default_cand.exists():
                transcript_path = str(default_cand)

    # Détection automatique de sous-titres incrustés (Chantier 02)
    if not getattr(args, "no_subs", False) and not getattr(args, "force_subs", False) and args.sub_template != "none":
        sub_info = detect_burned_in_subtitles(video_path)
        if sub_info.get("has_subtitles"):
            args.no_subs = True
            print(f"🔍 [Shorty Vision] Sous-titres incrustés détectés ({sub_info['positive_frames']}/{sub_info['total_sampled']} frames) : Désactivation automatique pour éviter les superpositions.")

    total = len(clips)
    print(f"\n🎬 Rendu par lot de {total} Shorts pour {stem} dans {out_dir}/...")

    workers = getattr(args, "workers", 1) or 1
    print_lock = threading.Lock()

    def _render_batch_clip(item):
        idx, c = item
        clip_idx = c.get("index", idx)
        if "output" in c:
            out_filename = Path(c["output"])
            if not out_filename.is_absolute() and not str(out_filename).startswith("output"):
                out_filename = out_dir / out_filename.name
            slug = out_filename.stem
        else:
            slug = c.get("slug", f"{clean_base}_{clip_idx:03d}")
            if not any(char.isdigit() for char in slug):
                slug = f"{clean_base}_{clip_idx:02d}_{slug}"
            out_filename = out_dir / f"{slug}.mp4"

        title = c.get("hook_title") or c.get("title") or c.get("name", "").replace("_", " ").upper()
        if campaign_data:
            clip_caption = format_campaign_caption(campaign_data, title, c.get("caption_hook"))
        else:
            clip_caption = c.get("caption")
            if not clip_caption or not clip_caption.strip():
                snippet = c.get("text") or (
                    extract_text_from_transcript(transcript_path, c["start"], c["end"], max_words=35)
                    if transcript_path else ""
                )
                clip_caption = generate_social_caption(
                    title=title,
                    text=snippet,
                    topic=clean_topic_name(stem),
                    language=getattr(args, "lang", None)
                )

        if args.skip_existing and out_filename.exists():
            with print_lock:
                print(f"⏩ [{idx}/{total}] : {slug} déjà existant, passage au suivant...")
            return {
                "index": idx,
                "slug": slug,
                "title": title,
                "file": str(out_filename),
                "caption": clip_caption
            }

        with print_lock:
            print(f"\n=======================================================")
            print(f"▶️  Rendu [{idx}/{total}] : {slug}")
            print(f"⏱️  Segment : {c['start']}s -> {c['end']}s")
            print(f"🎯 Titre : \"{title}\"")
            print(f"📁 Destination : {out_filename}")
            print(f"=======================================================")

        enable_subs = not getattr(args, "no_subs", False) and args.sub_template != "none"
        enable_title = not getattr(args, "no_title", False)
        if args.mode.lower() in ["tri-zone", "smart", "1:1", "square"]:
            title_duration = None

        watermark_path = getattr(args, "watermark", None)
        watermark_config = None
        if campaign_data and campaign_data.get("watermark"):
            wm_info = campaign_data["watermark"]
            watermark_path = watermark_path or wm_info.get("file")
            watermark_config = wm_info

        title_duration = getattr(args, "title_duration", None)
        guest_name = getattr(args, "guest_name", None)
        if campaign_data:
            if title_duration is None:
                title_duration = campaign_data.get("title_duration")
            if guest_name is None:
                guest_name = campaign_data.get("guest_name")

        cut_and_reframe(
            video_path=video_path,
            start_time=c["start"],
            end_time=c["end"],
            mode=args.mode,
            is_podcast=args.podcast,
            hook_title=title if enable_title else None,
            transcript_path=transcript_path,
            output_path=out_filename,
            sub_template=args.sub_template,
            encoder=args.encoder,
            enable_subtitles=enable_subs,
            enable_title=enable_title,
            duo_mode=getattr(args, "duo_mode", "speaker"),
            watermark_path=watermark_path,
            watermark_config=watermark_config,
            title_duration=title_duration,
            guest_name=guest_name,
            title_keywords=c.get("keywords") or c.get("title_keywords") or getattr(args, "title_keywords", None),
            bleep=getattr(args, "bleep", False),
            bleep_sound=getattr(args, "bleep_sound", "duck"),
            money_sfx=getattr(args, "money_sfx", False),
            exposure=getattr(args, "exposure", None) if getattr(args, "exposure", None) is not None else (campaign_data.get("exposure") if campaign_data else None),
            sharpen=getattr(args, "sharpen", False) or (campaign_data.get("sharpen", False) if campaign_data else False),
            video_filter=getattr(args, "video_filter", None) or (campaign_data.get("video_filter") if campaign_data else None),
            square_bg=getattr(args, "square_bg", None) or (campaign_data.get("square_bg") if campaign_data else "blur") or "blur"
        )

        return {
            "index": clip_idx,
            "slug": slug,
            "title": title,
            "file": str(out_filename),
            "caption": clip_caption
        }

    tasks = list(enumerate(clips, start=1))
    if workers > 1:
        print(f"\n⚡ Rendu multi-threads actif : {workers} workers simultanés.")
        with concurrent.futures.ThreadPoolExecutor(max_workers=workers) as executor:
            rendered_files = list(executor.map(_render_batch_clip, tasks))
        rendered_files = sorted(rendered_files, key=lambda x: x["index"])
    else:
        rendered_files = [_render_batch_clip(t) for t in tasks]

    # Sauvegarde du rapport avec légendes prêtes à publier (fusion intelligente avec l'existant)
    captions_file = out_dir / "captions_ready_to_post.json"
    if captions_file.exists():
        try:
            with open(captions_file, "r", encoding="utf-8") as f:
                existing_caps = json.load(f)
            combined = {item.get("slug", item.get("file")): item for item in existing_caps}
            for item in rendered_files:
                combined[item.get("slug", item.get("file"))] = item
            rendered_files = sorted(combined.values(), key=lambda x: x.get("index", 0))
        except Exception:
            pass
    with open(captions_file, "w", encoding="utf-8") as f:
        json.dump(rendered_files, f, ensure_ascii=False, indent=2)

    print(f"\n🎉 Lot de {total} Shorts traité avec succès dans {out_dir}/ !")
    print(f"📝 Légendes prêtes à poster sauvegardées dans : {captions_file}")

def cmd_analyze(args):
    """Analyse une vidéo et affiche les hooks potentiels sans lancer de rendu."""
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    check_and_clean_on_video_switch(stem)
    transcript_file = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"

    transcript_data = process_video_to_transcript(
        video_path=video_path,
        model_size=getattr(args, "model", DEFAULT_WHISPER_MODEL),
        output_json=transcript_file,
        initial_prompt=getattr(args, "prompt", None)
    )

    clips = detect_viral_segments(
        transcript_data=transcript_data,
        min_duration=args.min_duration,
        max_duration=args.max_duration,
        max_clips=args.count
    )

    print(f"\n==========================================")
    print(f"🔍 ANALYSE DE VIRALITÉ : {Path(video_path).name}")
    print(f"==========================================")
    print(f"📊 Durée totale : {transcript_data['duration']}s | Clips détectés : {len(clips)}\n")

    for c in clips:
        print(f"👉 [{c['index']:02d}] {c['start']:6.1f}s - {c['end']:6.1f}s ({c['duration']:4.1f}s) | Score: {c['score']}")
        print(f"   Titre : \"{c['hook_title']}\"")
        print(f"   Aperçu : {c['sample_text']}\n")

def cmd_transcribe(args):
    """Transcrit une vidéo locale ou web et exporte le JSON."""
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    check_and_clean_on_video_switch(stem)
    out_json = args.output or (DEFAULT_TEMP_DIR / f"{stem}_transcript.json")

    data = process_video_to_transcript(
        video_path=video_path,
        model_size=args.model,
        language=args.lang,
        output_json=out_json,
        force_recompute=args.force,
        initial_prompt=getattr(args, "prompt", None)
    )

    print(f"\n✅ Transcription terminée !")
    print(f"📊 Segments : {len(data['segments'])} | Langue : {data['language']}")
    print(f"📁 Fichier : {out_json}")

def cmd_clean(args):
    """Nettoie les fichiers temporaires du dossier temp/."""
    print("\n==========================================")
    print("🧹 NETTOYAGE DES FICHIERS TEMPORAIRES")
    print("==========================================")
    cnt, bytes_cleared = cleanup_temp_files(
        current_video_stem=args.video,
        force_all=args.all,
        keep_transcripts=not args.all,
        verbose=True
    )
    if cnt == 0:
        print("[Shorty Cleaner] ✅ Le dossier temp/ est déjà propre !")
    print()

def cmd_download(args):
    """Télécharge une vidéo YouTube."""
    out_file = download_youtube_video(args.url, output_dir=DEFAULT_INPUT_DIR, max_height=args.quality)
    print(f"\n✅ Vidéo prête : {out_file}")
    if args.transcribe:
        print(f"🚀 Enchaînement de la transcription...")
        process_video_to_transcript(out_file, model_size=args.model)

def cmd_templates(args):
    """Affiche tous les templates de sous-titres disponibles."""
    print("\n" + "=" * 50)
    print("🎨 TEMPLATES DE SOUS-TITRES DISPONIBLES")
    print("=" * 50)
    templates = get_available_templates()
    for key, t in templates.items():
        tag = "⚡ [DYNAMIQUE / MOT-À-MOT]" if t["style_mode"] == "karaoke" else ("🚫 [DÉSACTIVÉ]" if t["style_mode"] == "none" else "📄 [STATIQUE / CLEAN]")
        print(f"\n👉 --sub-template {key:16s} {tag}")
        print(f"   Nom         : {t['name']}")
        print(f"   Description : {t['description']}")
        if t.get("style_mode") != "none" and "font_name" in t:
            case_label = "Minuscules" if t.get("lowercase") else ("MAJUSCULES" if t.get("uppercase") else "Casse naturelle")
            print(f"   Police      : {t['font_name']} {t['font_size']}px | {case_label}")
            pos_label = "Centré à 50% (Milieu écran)" if t.get("alignment") == 5 else f"MarginV={t.get('margin_v', 0)}px"
            cadence_label = "1-3 mots (Cadence adaptative)" if t.get("adaptive_chunking") else f"{t.get('words_per_line', 3)} mots/ligne"
            print(f"   Position    : {pos_label} | {cadence_label}")
    print()

def cmd_formats(args):
    """Affiche les spécifications des formats de cadrage vidéo et leurs invariants techniques."""
    mode = getattr(args, "mode", None)
    if mode:
        f_id = resolve_format_id(mode)
        fmt = get_format_spec(f_id)
        if not fmt:
            print(f"❌ Format inconnu : '{mode}'")
            return
        print("\n" + "=" * 65)
        print(f"📐 FORMAT : {fmt.get('name', f_id).upper()} (ID: {f_id})")
        print("=" * 65)
        print(f"Description : {fmt.get('description', '')}")
        print(f"Aliases     : {', '.join(fmt.get('aliases', []))}")
        vz = fmt.get("video_zone", {})
        print(f"Zone vidéo  : {vz.get('width')}x{vz.get('height')} à ({vz.get('x')}, {vz.get('y')}) | Ratio: {vz.get('aspect_ratio')}")
        caps = fmt.get("capabilities", {})
        print("\nCapacités & Règles :")
        print(f"  • Speaker tracking IA      : {'✅ OUI' if caps.get('smart_face_tracking') else '❌ NON'}")
        print(f"  • Multi-plans dynamique    : {'✅ OUI' if caps.get('dynamic_camera_cuts') else '❌ NON'}")
        print(f"  • Split-Screen Duo         : {'✅ OUI' if caps.get('duo_mode_split') else '❌ NON'}")
        print(f"  • Duo modes autorisés      : {caps.get('supported_duo_modes', [])}")
        rules = fmt.get("rules", {})
        if "title" in rules:
            t_rules = rules["title"]
            print(f"  • Titre d'accroche         : {t_rules.get('default_behavior')} (Permanent: {'OUI' if t_rules.get('permanent_banner_allowed') else 'NON, badge 3s max'})")
        if "duo_split" in rules:
            print(f"  • Règle Duo Split          : {rules['duo_split'].get('reason') or rules['duo_split'].get('behavior')}")
        print("\nInvariants stricts :")
        for inv in fmt.get("invariants", []):
            print(f"  ⚡ {inv}")
        print()
    else:
        all_fmts = get_all_formats()
        print("\n" + "=" * 65)
        print("📐 FORMATS DE CADRAGE & INVARIANTS DISPONIBLES (formats_spec.json)")
        print("=" * 65)
        for f_id, fmt in all_fmts.items():
            caps = fmt.get("capabilities", {})
            split_status = "✅ Split Duo OK" if caps.get("duo_mode_split") else "❌ Split interdit"
            track_status = "Tracking IA" if caps.get("smart_face_tracking") else "Pas de tracking"
            print(f"\n👉 --mode {f_id:15s} [{split_status} | {track_status}]")
            print(f"   Nom         : {fmt.get('name')}")
            print(f"   Description : {fmt.get('description')}")
            print(f"   Aliases     : {', '.join(fmt.get('aliases', []))}")
            vz = fmt.get("video_zone", {})
            print(f"   Zone active : {vz.get('width')}x{vz.get('height')} (Ratio: {vz.get('aspect_ratio')})")
        print("\nPour inspecter un format en détail : python shorty.py formats <nom_du_mode>")
        print()

def cmd_captions(args):
    """Génère ou met à jour les légendes et hashtags pour les vidéos d'un dossier."""
    target_arg = args.target
    p = Path(target_arg)
    if p.is_dir():
        target_dir = p
        stem = p.name
    else:
        cand_out = DEFAULT_OUTPUT_DIR / p.stem
        if cand_out.is_dir():
            target_dir = cand_out
            stem = p.stem
        else:
            target_dir = DEFAULT_OUTPUT_DIR / target_arg
            stem = target_arg

    if not target_dir.exists():
        print(f"❌ Dossier de Shorts introuvable : {target_dir}")
        return

    mp4_files = sorted(target_dir.glob("*.mp4"))
    if not mp4_files:
        print(f"❌ Aucune vidéo .mp4 trouvée dans {target_dir}")
        return

    topic = clean_topic_name(stem)
    print("\n" + "=" * 60)
    print(f"📝 GÉNÉRATION DES LÉGENDES POUR {len(mp4_files)} VIDÉOS ({topic})")
    print("=" * 60)

    records = []
    cap_file = target_dir / "captions_ready_to_post.json"
    existing_map = {}
    if cap_file.exists():
        try:
            with open(cap_file, "r", encoding="utf-8") as f:
                existing_data = json.load(f)
                for item in existing_data:
                    slug = item.get("slug") or Path(item.get("file", "")).stem
                    existing_map[slug] = item
        except Exception:
            pass

    for idx, mp4 in enumerate(mp4_files, start=1):
        slug = mp4.stem
        existing_item = existing_map.get(slug, {})
        title = existing_item.get("title") or existing_item.get("hook_title") or slug.replace("_", " ").upper()
        
        if not existing_item.get("caption") or args.force:
            caption = generate_social_caption(
                title=title,
                text="",
                topic=topic,
                language=getattr(args, "lang", None)
            )
        else:
            caption = existing_item["caption"]

        record = {
            "index": idx,
            "slug": slug,
            "title": title,
            "file": str(mp4),
            "caption": caption
        }
        records.append(record)
        print(f"  [{idx:02d}] {mp4.name} -> \"{title}\"")

    with open(cap_file, "w", encoding="utf-8") as f:
        json.dump(records, f, ensure_ascii=False, indent=2)

    print(f"\n🎉 {len(records)} légendes enregistrées dans {cap_file} !")
    print()

def cmd_list(args):
    """Liste les fichiers d'entrée et les shorts générés."""
    print("\n--- 📁 VIDÉOS BRUTES (input/) ---")
    inputs = glob.glob(str(DEFAULT_INPUT_DIR / "*.*"))
    if not inputs:
        print("  (Aucune vidéo dans input/ - Dépose ton fichier .mp4 ici)")
    else:
        for f in inputs:
            try:
                meta = get_video_metadata(f)
                print(f"  • {Path(f).name} ({meta['width']}x{meta['height']} - {meta['duration']:.1f}s)")
            except Exception:
                print(f"  • {Path(f).name}")

    print("\n--- 🎬 SHORTS GÉNÉRÉS (output/) ---")
    subfolders = [d for d in glob.glob(str(DEFAULT_OUTPUT_DIR / "*")) if os.path.isdir(d)]
    direct_files = glob.glob(str(DEFAULT_OUTPUT_DIR / "*.mp4"))
    if not subfolders and not direct_files:
        print("  (Aucun short pour le moment)")
    else:
        for folder in subfolders:
            folder_name = os.path.basename(folder)
            files = glob.glob(os.path.join(folder, "*.mp4"))
            print(f"  📂 {folder_name}/ ({len(files)} shorts)")
            for f in files:
                size_mb = os.path.getsize(f) / (1024 * 1024)
                print(f"     • {os.path.basename(f)} ({size_mb:.1f} Mo)")
        for f in direct_files:
            size_mb = os.path.getsize(f) / (1024 * 1024)
            print(f"  • {os.path.basename(f)} ({size_mb:.1f} Mo)")
    print()

def cmd_info(args):
    """Diagnostic complet du système et des accélérateurs matériels."""
    print("\n" + "=" * 50)
    print(f"ℹ️  SHORTY AI v{VERSION} - DIAGNOSTIC SYSTÈME")
    print("=" * 50)
    print(f"Python          : {sys.version.split()[0]}")
    try:
        ffmpeg_exe = get_ffmpeg_exe()
        print(f"FFmpeg          : {ffmpeg_exe}")
    except Exception as e:
        print(f"FFmpeg          : ❌ {e}")

    # Test des encodeurs
    qsv_ok = test_encoder_support("h264_qsv")
    nvenc_ok = test_encoder_support("h264_nvenc")
    vt_ok = test_encoder_support("h264_videotoolbox")
    enc_name, enc_opts = get_optimal_encoder("auto")

    print(f"Intel QuickSync : {'✅ DISPONIBLE' if qsv_ok else '❌ Non supporté'}")
    print(f"Nvidia NVENC    : {'✅ DISPONIBLE' if nvenc_ok else '❌ Non supporté'}")
    print(f"Apple VT        : {'✅ DISPONIBLE' if vt_ok else '❌ Non supporté'}")
    print(f"Encodeur actif  : 🚀 {enc_name} ({' '.join(enc_opts)})")
    print("=" * 50 + "\n")

def cmd_campaign(args):
    """Gère et affiche les profils de campagnes Whop / Sponsors."""
    action = getattr(args, "action", "list") or "list"
    if action == "list":
        CAMPAIGNS_DIR.mkdir(parents=True, exist_ok=True)
        files = list(CAMPAIGNS_DIR.glob("*.json"))
        if not files:
            print("\n📂 Aucun profil de campagne trouvé dans campaigns/.")
            print("   Exemple : placez un fichier 'whop_campagne.json' dans campaigns/.")
            return
        print(f"\n📋 PROFILS DE CAMPAGNES DISPONIBLES ({len(files)}) :")
        for f in files:
            try:
                with open(f, "r", encoding="utf-8") as jf:
                    data = json.load(jf)
                if isinstance(data, dict):
                    print(f"  • {f.stem:<24} : {data.get('name', 'Sans nom')} (Sponsor: {data.get('sponsor', 'N/A')})")
                else:
                    print(f"  • {f.stem:<24} : [Plan de clips par lot ({len(data)} extraits)]")
            except Exception:
                print(f"  • {f.stem:<24} : [Fichier non lisible]")
        print("")
    elif action == "show":
        profile = load_campaign_profile(args.name)
        if not profile:
            print(f"❌ Campagne '{args.name}' introuvable.")
            return
        print("\n" + "=" * 60)
        print(f"📢 CAMPAGNE : {profile.get('name', args.name)}")
        print(f"🏢 Sponsor : {profile.get('sponsor', 'N/A')}")
        print(f"⏱️  Durée requise : {profile.get('min_duration', 15)}s - {profile.get('max_duration', 180)}s")
        print(f"🏷️  Hashtags : {' '.join(profile.get('hashtags', []))}")
        print(f"👤 Mentions : {' '.join(profile.get('mentions', []))}")
        wm = profile.get("watermark", {})
        if wm:
            print(f"💧 Watermark : {wm.get('file', 'N/A')} (Position: {wm.get('position', 'bottom_left')})")
        curated = profile.get("curated_moments", [])
        if curated:
            print(f"🎯 Extraits curatés officiels ({len(curated)}) :")
            for m in curated:
                print(f"   - {m.get('time_str', '')} ({m.get('start', 0)}s) : {m.get('hook_title', '')}")
        print("=" * 60 + "\n")

def cmd_detect_subs(args):
    """Analyse visuelle d'une vidéo pour détecter les sous-titres incrustés (Chantier 02)."""
    video_path = resolve_video_path(args.video)
    print("\n" + "=" * 55)
    print("🔍 SHORTY VISION - DÉTECTION DE SOUS-TITRES INCRUSTÉS")
    print("=" * 55)
    print(f"Fichier            : {Path(video_path).name}")
    sub_info = detect_burned_in_subtitles(video_path, num_samples=args.samples)
    print(f"Format             : {'9:16 Vertical' if sub_info['is_vertical'] else '16:9 Horizontal'}")
    print(f"Frames positives   : {sub_info['positive_frames']}/{sub_info['total_sampled']} ({sub_info['positive_ratio']*100:.1f}%)")
    print(f"Caractères validés : {sub_info.get('total_chars_found', 0)}")
    print(f"Confiance          : {sub_info['confidence']*100:.0f}%")
    if sub_info['has_subtitles']:
        print("\n👉 RÉSULTAT        : ⚠️ SOUS-TITRES DÉJÀ INCRUSTÉS DANS LA VIDÉO.")
        print("   Recommandation  : Le mode '--no-subs' sera activé automatiquement.")
    else:
        print("\n👉 RÉSULTAT        : ✅ AUCUN SOUS-TITRE INCRUSTÉ.")
        print("   Recommandation  : Prêt pour le sous-titrage automatique Shorty.")
    print("=" * 55 + "\n")

def cmd_bleep(args):
    """Audite et affiche toutes les grossièretés détectées dans une vidéo (Chantier 04)."""
    video_path = resolve_video_path(args.video)
    stem = Path(video_path).stem
    transcript_path = args.transcript
    if not transcript_path:
        cand = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        if cand.exists():
            transcript_path = str(cand)
        else:
            default_cand = DEFAULT_TEMP_DIR / "transcript.json"
            if default_cand.exists():
                transcript_path = str(default_cand)

    if not transcript_path or not os.path.exists(str(transcript_path)):
        print(f"🎙️ Transcription requise pour l'audit des jurons : {Path(video_path).name} ...")
        t_out = DEFAULT_TEMP_DIR / f"{stem}_transcript.json"
        data = process_video_to_transcript(video_path, model_size=args.model, language=args.lang, output_json=t_out)
    else:
        with open(transcript_path, "r", encoding="utf-8") as f:
            data = json.load(f)

    audit = audit_transcript_profanities(data)
    print("\n" + "=" * 60)
    print("🔇 SHORTY BLEEPER - AUDIT DES GROSSIÈRETÉS (Chantier 04)")
    print("=" * 60)
    print(f"Fichier             : {Path(video_path).name}")
    print(f"Total jurons        : {audit['total_profanities']}")
    if audit['total_profanities'] > 0:
        print("\n📊 Répartition par mot :")
        for w, count in sorted(audit["frequency_by_word"].items(), key=lambda x: -x[1]):
            print(f"   - {w:<15} : {count} occurrence(s)")
        print("\n⏱️ Horodatages précis :")
        for occ in audit["occurrences"]:
            m = int(occ['start'] // 60)
            s = occ['start'] % 60
            print(f"   [{m:02d}:{s:04.1f}] '{occ['raw_word']}' -> '{occ['masked_word']}'")
        print("\n👉 Recommandation   : Utilisez le drapeau '--bleep' lors de vos rendus pour les censurer.")
        print("🎵 Bruitages disponibles (--bleep-sound) :")
        for s_id, s_data in BLEEP_SOUND_REGISTRY.items():
            aliases = ", ".join(s_data.get("aliases", []))
            print(f"   {s_data['emoji']}  --bleep-sound {s_id:<6} : {s_data['name']} (alias: {aliases})")
    else:
        print("\n👉 Résultat         : ✅ Aucun juron détecté dans la vidéo. Contenu 100% clean.")
        print("🎵 Bruitages disponibles (--bleep-sound) :")
        for s_id, s_data in BLEEP_SOUND_REGISTRY.items():
            aliases = ", ".join(s_data.get("aliases", []))
            print(f"   {s_data['emoji']}  --bleep-sound {s_id:<6} : {s_data['name']}")
    print("=" * 60 + "\n")

def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="shorty",
        description="Shorty AI 2.0 - Générateur universel de Shorts / Reels / TikToks haute rétention."
    )
    parser.add_argument("--version", action="version", version=f"Shorty AI {VERSION}")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # 1. Commande auto
    p_auto = subparsers.add_parser("auto", help="Pipeline 100% autonome (Télécharge -> Transcrit -> Détecte -> Rend).")
    p_auto.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_auto.add_argument("--count", "-c", type=int, default=25, help="Nombre de shorts à générer")
    p_auto.add_argument("--min-duration", type=float, default=15.0, help="Durée minimale d'un short")
    p_auto.add_argument("--max-duration", type=float, default=60.0, help="Durée maximale d'un short")
    p_auto.add_argument("--mode", "-m", default=None, choices=["full", "smart", "1:1", "square", "square_blur", "square_black", "split", "blur", "card", "rounded"], help="Mode de recadrage visuel (défaut: full 9:16 ou selon campagne)")
    p_auto.add_argument("--square-bg", choices=["blur", "black"], default="blur", help="Arrière-plan pour le format carré 1:1 : blur (fond flou) ou black (bandes noires)")
    p_auto.add_argument("--podcast", action="store_true", help="Active le mode podcast si 2 personnes éloignées")
    p_auto.add_argument("--sub-template", default="karaoke", choices=list(SUBTITLE_TEMPLATES.keys()), help="Style de sous-titres")
    p_auto.add_argument("--encoder", default="auto", choices=["auto", "qsv", "nvenc", "cpu"], help="Encodeur vidéo H.264")
    p_auto.add_argument("--model", default=DEFAULT_WHISPER_MODEL, choices=["tiny", "base", "small", "medium"], help=f"Modèle Whisper (défaut: {DEFAULT_WHISPER_MODEL})")
    p_auto.add_argument("--prompt", default=None, help="Prompt initial ou mots-clés de contexte pour guider Whisper (ex: noms propres, lieux, vocabulaire)")
    p_auto.add_argument("--lang", default=None, help="Langue (ex: 'fr', 'en')")
    p_auto.add_argument("--out-dir", "-o", default=None, help="Dossier personnalisé d'exportation dans output/")
    p_auto.add_argument("--prefix", default=None, help="Préfixe des noms de fichiers générés (ex: nicolas_vans)")
    p_auto.add_argument("--dry-run", action="store_true", help="Affiche les clips détectés sans exécuter le rendu")
    p_auto.add_argument("--no-subs", action="store_true", help="Désactive l'incrustation de sous-titres (pour vidéos déjà sous-titrées)")
    p_auto.add_argument("--force-subs", action="store_true", help="Force l'incrustation des sous-titres même si Shorty Vision détecte des sous-titres déjà présents")
    p_auto.add_argument("--no-title", action="store_true", help="Désactive le bandeau de titre d'accroche (pour ne pas masquer les visages)")
    p_auto.add_argument("--duo-mode", default=None, choices=["split", "speaker", "smart"], help="Gestion des plans larges à 2 personnes : 'speaker' (plein écran 9:16 solo focus locuteur), 'split' (Split-Screen haut/bas).")
    p_auto.add_argument("--campaign", default=None, help="Profil de campagne Whop/Sponsor (ex: ladbible_snack_wars)")
    p_auto.add_argument("--watermark", default=None, help="Chemin vers un logo ou watermark transparent à incruster")
    p_auto.add_argument("--title-duration", type=float, default=None, help="Durée d'affichage du bandeau d'intro en secondes (ex: 3.0)")
    p_auto.add_argument("--guest-name", default=None, help="Nom des invités affiché sur le badge (ex: 'JOHN CENA & JESSICA BIEL')")
    p_auto.add_argument("--title-keywords", default=None, help="Mots-clés spécifiques à mettre en avant dans le titre (défaut: extraction automatique)")
    p_auto.add_argument("--workers", "-w", type=int, default=2, help="Nombre de rendus exécutés en simultané (défaut: 2)")
    p_auto.add_argument("--bleep", action="store_true", help="Censure audio (pouic canard par défaut, argent 'cling', cloche 'ding' ou bip 1000Hz) et masquage des sous-titres (f***) pour les grossièretés")
    p_auto.add_argument("--bleep-sound", default="duck", help="Effet sonore de censure audio ('duck'=pouic canard 🦆, 'coin'/'cling'=son d'argent 🪙, 'bell'=cloche ding 🛎️, 'sine'=bip 1000Hz 🔇)")
    p_auto.add_argument("--money-sfx", action="store_true", help="Active l'accentuation sound design Cha-Ching (ka-ching 🎰💰) par-dessus la voix dès qu'un montant d'argent ou chiffre financier est prononcé")
    p_auto.add_argument("--force-transcribe", action="store_true", help="Force le recalcul de la transcription sans utiliser le cache")
    p_auto.add_argument("--exposure", type=float, default=None, help="Ajustement de l'exposition en stops/EV (ex: -0.5 pour assombrir/réduire l'exposition)")
    p_auto.add_argument("--sharpen", action="store_true", help="Amélioration du piqué et de la netteté de l'image (filtre unsharp 4K)")
    p_auto.add_argument("--video-filter", default=None, help="Filtre vidéo FFmpeg personnalisé (ex: 'eq=contrast=1.1', 'curves=vintage')")
    p_auto.set_defaults(func=cmd_auto)

    # 2. Commande render
    p_render = subparsers.add_parser("render", help="Découpe et exporte un Short sur mesure.")
    p_render.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_render.add_argument("--start", "-s", type=float, required=True, help="Début en secondes")
    p_render.add_argument("--end", "-e", type=float, required=True, help="Fin en secondes")
    p_render.add_argument("--title", "-t", default="", help="Titre d'accroche viral dans la bande noire supérieure")
    p_render.add_argument("--mode", "-m", default=None, choices=["full", "smart", "1:1", "square", "square_blur", "square_black", "split", "blur", "card", "rounded"], help="Mode de cadrage (défaut: full 9:16 ou selon campagne)")
    p_render.add_argument("--square-bg", choices=["blur", "black"], default="blur", help="Arrière-plan pour le format carré 1:1 : blur (fond flou) ou black (bandes noires)")
    p_render.add_argument("--podcast", action="store_true", help="Bascule en split-screen si 2 personnes éloignées")
    p_render.add_argument("--transcript", default=None, help="Chemin du JSON de transcription")
    p_render.add_argument("--output", "-o", default=None, help="Nom ou chemin personnalisé de sortie")
    p_render.add_argument("--sub-template", choices=list(SUBTITLE_TEMPLATES.keys()), default="karaoke", help="Style de sous-titres")
    p_render.add_argument("--encoder", default="auto", choices=["auto", "qsv", "nvenc", "cpu"], help="Encodeur vidéo")
    p_render.add_argument("--index", "-i", type=int, default=1, help="Numéro d'index du short")
    p_render.add_argument("--no-snap", action="store_true", help="Désactive le snapping acoustique des bornes")
    p_render.add_argument("--no-subs", action="store_true", help="Désactive l'incrustation de sous-titres")
    p_render.add_argument("--force-subs", action="store_true", help="Force l'incrustation des sous-titres même si Shorty Vision détecte des sous-titres déjà présents")
    p_render.add_argument("--no-title", action="store_true", help="Désactive le bandeau de titre d'accroche")
    p_render.add_argument("--duo-mode", default=None, choices=["split", "speaker", "smart"], help="Gestion des plans larges à 2 personnes : 'speaker' (plein écran 9:16 solo focus locuteur), 'split' (Split-Screen haut/bas).")
    p_render.add_argument("--campaign", default=None, help="Profil de campagne Whop/Sponsor (ex: ladbible_snack_wars)")
    p_render.add_argument("--watermark", default=None, help="Chemin vers un logo ou watermark transparent à incruster")
    p_render.add_argument("--title-duration", type=float, default=None, help="Durée d'affichage du bandeau d'intro en secondes (ex: 3.0)")
    p_render.add_argument("--guest-name", default=None, help="Nom des invités affiché sur le badge (ex: 'JOHN CENA & JESSICA BIEL')")
    p_render.add_argument("--title-keywords", default=None, help="Mots-clés spécifiques à mettre en avant dans le titre (défaut: extraction automatique)")
    p_render.add_argument("--bleep", action="store_true", help="Censure audio (pouic canard par défaut, argent 'cling', cloche 'ding' ou bip 1000Hz) et masquage des sous-titres (f***) pour les grossièretés")
    p_render.add_argument("--bleep-sound", default="duck", help="Effet sonore de censure audio ('duck'=pouic canard 🦆, 'coin'/'cling'=son d'argent 🪙, 'bell'=cloche ding 🛎️, 'sine'=bip 1000Hz 🔇)")
    p_render.add_argument("--money-sfx", action="store_true", help="Active l'accentuation sound design Cha-Ching (ka-ching 🎰💰) par-dessus la voix dès qu'un montant d'argent ou chiffre financier est prononcé")
    p_render.add_argument("--prompt", default=None, help="Prompt initial ou mots-clés de contexte pour guider Whisper si transcription requise")
    p_render.add_argument("--exposure", type=float, default=None, help="Ajustement de l'exposition en stops/EV (ex: -0.5 pour assombrir/réduire l'exposition)")
    p_render.add_argument("--sharpen", action="store_true", help="Amélioration du piqué et de la netteté de l'image (filtre unsharp 4K)")
    p_render.add_argument("--video-filter", default=None, help="Filtre vidéo FFmpeg personnalisé (ex: 'eq=contrast=1.1', 'curves=vintage')")
    p_render.set_defaults(func=cmd_render)

    # 3. Commande batch
    p_batch = subparsers.add_parser("batch", help="Exécute le rendu d'une collection d'extraits depuis un fichier JSON.")
    p_batch.add_argument("video", help="Fichier vidéo dans input/")
    p_batch.add_argument("--clips", "-c", required=True, help="Chemin vers le fichier JSON listant les extraits")
    p_batch.add_argument("--transcript", default=None, help="Chemin vers le JSON de transcription")
    p_batch.add_argument("--out-dir", "-o", default=None, help="Dossier de sortie personnalisé (ex: output/LIB_1101_SCREENER)")
    p_batch.add_argument("--mode", "-m", default=None, choices=["full", "smart", "1:1", "square", "square_blur", "square_black", "split", "blur", "card", "rounded"], help="Mode de cadrage (défaut: full 9:16 ou selon campagne)")
    p_batch.add_argument("--square-bg", choices=["blur", "black"], default="blur", help="Arrière-plan pour le format carré 1:1 : blur (fond flou) ou black (bandes noires)")
    p_batch.add_argument("--podcast", action="store_true", help="Active le mode podcast")
    p_batch.add_argument("--sub-template", choices=list(SUBTITLE_TEMPLATES.keys()), default="karaoke", help="Style de sous-titres")
    p_batch.add_argument("--encoder", default="auto", choices=["auto", "qsv", "nvenc", "cpu"], help="Encodeur vidéo")
    p_batch.add_argument("--skip-existing", action="store_true", help="Ignore les fichiers déjà rendus")
    p_batch.add_argument("--no-subs", action="store_true", help="Désactive l'incrustation de sous-titres")
    p_batch.add_argument("--force-subs", action="store_true", help="Force l'incrustation des sous-titres même si Shorty Vision détecte des sous-titres déjà présents")
    p_batch.add_argument("--no-title", action="store_true", help="Désactive le bandeau de titre d'accroche")
    p_batch.add_argument("--duo-mode", default=None, choices=["split", "speaker", "smart"], help="Gestion des plans larges à 2 personnes : 'speaker' (plein écran 9:16 solo focus locuteur), 'split' (Split-Screen haut/bas).")
    p_batch.add_argument("--campaign", default=None, help="Profil de campagne Whop/Sponsor (ex: ladbible_snack_wars)")
    p_batch.add_argument("--watermark", default=None, help="Chemin vers un logo ou watermark transparent à incruster")
    p_batch.add_argument("--title-duration", type=float, default=None, help="Durée d'affichage du bandeau d'intro en secondes (ex: 3.0)")
    p_batch.add_argument("--guest-name", default=None, help="Nom des invités affiché sur le badge (ex: 'JOHN CENA & JESSICA BIEL')")
    p_batch.add_argument("--title-keywords", default=None, help="Mots-clés spécifiques à mettre en avant dans le titre (défaut: extraction automatique)")
    p_batch.add_argument("--bleep", action="store_true", help="Censure audio (pouic canard par défaut, argent 'cling', cloche 'ding' ou bip 1000Hz) et masquage des sous-titres (f***) pour les grossièretés")
    p_batch.add_argument("--bleep-sound", default="duck", help="Effet sonore de censure audio ('duck'=pouic canard 🦆, 'coin'/'cling'=son d'argent 🪙, 'bell'=cloche ding 🛎️, 'sine'=bip 1000Hz 🔇)")
    p_batch.add_argument("--money-sfx", action="store_true", help="Active l'accentuation sound design Cha-Ching (ka-ching 🎰💰) par-dessus la voix dès qu'un montant d'argent ou chiffre financier est prononcé")
    p_batch.add_argument("--prompt", default=None, help="Prompt initial ou mots-clés de contexte pour guider Whisper si transcription requise")
    p_batch.add_argument("--workers", "-w", type=int, default=2, help="Nombre de rendus exécutés en simultané (défaut: 2)")
    p_batch.add_argument("--exposure", type=float, default=None, help="Ajustement de l'exposition en stops/EV (ex: -0.5 pour assombrir/réduire l'exposition)")
    p_batch.add_argument("--sharpen", action="store_true", help="Amélioration du piqué et de la netteté de l'image (filtre unsharp 4K)")
    p_batch.add_argument("--video-filter", default=None, help="Filtre vidéo FFmpeg personnalisé (ex: 'eq=contrast=1.1', 'curves=vintage')")
    p_batch.set_defaults(func=cmd_batch)

    # 4. Commande analyze
    p_analyze = subparsers.add_parser("analyze", help="Analyse les moments viraux d'une vidéo sans générer de fichier vidéo.")
    p_analyze.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_analyze.add_argument("--count", "-c", type=int, default=25, help="Nombre de suggestions")
    p_analyze.add_argument("--min-duration", type=float, default=15.0, help="Durée minimale")
    p_analyze.add_argument("--max-duration", type=float, default=60.0, help="Durée maximale")
    p_analyze.add_argument("--model", "-m", default=DEFAULT_WHISPER_MODEL, choices=["tiny", "base", "small", "medium"], help=f"Modèle Whisper (défaut: {DEFAULT_WHISPER_MODEL})")
    p_analyze.add_argument("--prompt", default=None, help="Prompt initial ou mots-clés de contexte pour guider Whisper")
    p_analyze.set_defaults(func=cmd_analyze)

    # 5. Commande transcribe
    p_transcribe = subparsers.add_parser("transcribe", help="Transcrit une vidéo avec timestamps précis mot-à-mot.")
    p_transcribe.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_transcribe.add_argument("--model", "-m", default=DEFAULT_WHISPER_MODEL, choices=["tiny", "base", "small", "medium"], help=f"Taille du modèle Whisper (défaut: {DEFAULT_WHISPER_MODEL})")
    p_transcribe.add_argument("--lang", default=None, help="Langue (ex: 'fr', 'en')")
    p_transcribe.add_argument("--prompt", default=None, help="Prompt initial ou mots-clés de contexte pour guider Whisper (ex: noms propres, lieux, vocabulaire)")
    p_transcribe.add_argument("--output", "-o", default=None, help="Fichier JSON de sortie")
    p_transcribe.add_argument("--force", action="store_true", help="Force le recalcul sans utiliser le cache")
    p_transcribe.set_defaults(func=cmd_transcribe)

    # 6. Commande download
    p_download = subparsers.add_parser("download", help="Télécharge une vidéo YouTube en MP4 1080p.")
    p_download.add_argument("url", help="Lien URL YouTube")
    p_download.add_argument("--quality", "-q", type=int, default=1080, help="Résolution maximale")
    p_download.add_argument("--transcribe", "-t", action="store_true", help="Transcrit directement après le téléchargement")
    p_download.add_argument("--model", "-m", default="base", choices=["tiny", "base", "small"], help="Taille du modèle Whisper si --transcribe")
    p_download.set_defaults(func=cmd_download)

    # 7. Commande templates
    p_templates = subparsers.add_parser("templates", help="Affiche les templates de sous-titres disponibles.")
    p_templates.set_defaults(func=cmd_templates)

    # 7b. Commande formats
    p_formats = subparsers.add_parser("formats", help="Consulte les formats de cadrage vidéo et leurs invariants techniques.")
    p_formats.add_argument("mode", nargs="?", default=None, help="Format ou alias à inspecter (ex: full, smart, card, blur, split)")
    p_formats.set_defaults(func=cmd_formats)

    # 8. Commande list
    p_list = subparsers.add_parser("list", help="Liste les vidéos dans input/ et output/.")
    p_list.set_defaults(func=cmd_list)

    # 9. Commande info
    p_info = subparsers.add_parser("info", help="Affiche le diagnostic système et les accélérateurs matériels.")
    p_info.set_defaults(func=cmd_info)

    # 10. Commande clean
    p_clean = subparsers.add_parser("clean", help="Nettoie les fichiers temporaires du dossier temp/.")
    p_clean.add_argument("--all", action="store_true", help="Supprime l'intégralité du cache y compris les transcripts")
    p_clean.add_argument("--video", "-v", default=None, help="Cible une vidéo spécifique pour le nettoyage")
    p_clean.set_defaults(func=cmd_clean)

    # 11. Commande captions
    p_cap = subparsers.add_parser("captions", help="Génère ou met à jour les légendes et hashtags pour les vidéos d'un dossier.")
    p_cap.add_argument("target", help="Dossier dans output/ ou nom de vidéo (ex: LIB_1101_SCREENER)")
    p_cap.add_argument("--force", action="store_true", help="Régénère toutes les légendes même si déjà présentes")
    p_cap.add_argument("--lang", default=None, help="Langue (ex: 'fr', 'en')")
    p_cap.set_defaults(func=cmd_captions)

    # 12. Commande campaign
    p_camp = subparsers.add_parser("campaign", help="Gère et consulte les profils de campagnes (Whop Content Rewards, sponsors).")
    p_camp_sub = p_camp.add_subparsers(dest="action")
    p_camp_list = p_camp_sub.add_parser("list", help="Liste les campagnes disponibles")
    p_camp_list.set_defaults(func=cmd_campaign)
    p_camp_show = p_camp_sub.add_parser("show", help="Affiche les détails et règles d'une campagne")
    p_camp_show.add_argument("name", help="Nom de la campagne (ex: ladbible_snack_wars)")
    p_camp_show.set_defaults(func=cmd_campaign)
    p_camp.set_defaults(func=cmd_campaign)

    # 13. Commande detect-subs (Chantier 02)
    p_detect = subparsers.add_parser("detect-subs", help="Vérifie visuellement si une vidéo contient déjà des sous-titres incrustés (Chantier 02).")
    p_detect.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_detect.add_argument("--samples", type=int, default=12, help="Nombre de frames analysées (défaut: 12)")
    p_detect.set_defaults(func=cmd_detect_subs)

    # 14. Commande bleep (Chantier 04)
    p_bleep = subparsers.add_parser("bleep", help="Audite et liste toutes les grossièretés détectées dans une vidéo (Chantier 04).")
    p_bleep.add_argument("video", help="Fichier vidéo dans input/ ou URL YouTube")
    p_bleep.add_argument("--transcript", default=None, help="Chemin vers le JSON de transcription")
    p_bleep.add_argument("--model", default="base", choices=["tiny", "base", "small", "medium"], help="Modèle Whisper")
    p_bleep.add_argument("--lang", default=None, help="Langue (ex: 'fr', 'en')")
    p_bleep.set_defaults(func=cmd_bleep)

    return parser

def main():
    parser = build_parser()
    args = parser.parse_args()
    args.func(args)

if __name__ == "__main__":
    main()
