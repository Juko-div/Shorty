"""
Moteur d'assemblage et de découpage vidéo pour Shorty AI.
Coordonne le recadrage adaptatif, les titres d'accroche, les sous-titres ASS
et l'encodage matériel haute performance (Intel QuickSync, NVENC ou CPU).
"""

import os
import sys
from pathlib import Path
from typing import Optional, List

from tools.ffmpeg import run_ffmpeg, get_video_metadata, get_optimal_encoder
from tools.reframer import get_smart_reframing_filter
from tools.title import create_title_overlay
from tools.subtitles import generate_subtitles_ass
from tools.boundary import load_all_words, snap_short_boundaries
from tools.bleeper import (
    find_profanities_in_words,
    build_bleep_intervals,
    build_audio_bleep_filter,
    resolve_bleep_sound,
    is_profanity,
    mask_profane_word
)
from tools.money_sfx import (
    find_money_occurrences,
    build_money_sfx_filter
)
from config import DEFAULT_OUTPUT_DIR, DEFAULT_TEMP_DIR, CANVAS_WIDTH, CANVAS_HEIGHT, SUBTITLE_TEMPLATES


def _mask_plan_profanities(plan: dict, lang: Optional[str] = None) -> dict:
    """Masque récursivement les grossièretés dans un plan éditorial/kinetic/motion sans altérer l'original."""
    import copy
    cleaned = copy.deepcopy(plan)

    def _mask_text(txt: str) -> str:
        if not isinstance(txt, str) or not txt.strip():
            return txt
        tokens = txt.split(" ")
        return " ".join(mask_profane_word(tok) if is_profanity(tok, lang=lang) else tok for tok in tokens)

    for scene in cleaned.get("scenes", []):
        if isinstance(scene.get("hero"), dict) and "text" in scene["hero"]:
            scene["hero"]["text"] = _mask_text(scene["hero"]["text"])
        for w in scene.get("amorce", []) or []:
            if isinstance(w, dict) and "text" in w:
                w["text"] = _mask_text(w["text"])
        res = scene.get("resolution")
        if isinstance(res, dict):
            for w in res.get("words", []) or []:
                if isinstance(w, dict) and "text" in w:
                    w["text"] = _mask_text(w["text"])
        for w in scene.get("words", []) or []:
            if isinstance(w, dict) and "text" in w:
                w["text"] = _mask_text(w["text"])
        for line in scene.get("lines", []) or []:
            if isinstance(line, dict):
                for w in line.get("words", []) or []:
                    if isinstance(w, dict) and "text" in w:
                        w["text"] = _mask_text(w["text"])
    return cleaned


def cut_and_reframe(
    video_path: str | Path,
    start_time: float,
    end_time: float,
    mode: str = "smart",
    is_podcast: bool = False,
    hook_title: Optional[str] = None,
    transcript_path: Optional[str | Path] = None,
    output_path: Optional[str | Path] = None,
    sub_template: str = "karaoke",
    encoder: str = "auto",
    snap_boundaries: bool = True,
    keep_intermediates: bool = False,
    enable_subtitles: bool = True,
    enable_title: bool = True,
    duo_mode: str = "speaker",
    watermark_path: Optional[str | Path] = None,
    watermark_config: Optional[dict] = None,
    title_duration: Optional[float] = None,
    guest_name: Optional[str] = None,
    title_keywords: Optional[List[str] | str] = None,
    bleep: bool = False,
    bleep_sound: str = "duck",
    money_sfx: bool = False,
    exposure: Optional[float] = None,
    sharpen: bool | float = False,
    video_filter: Optional[str] = None,
    square_bg: str = "blur",
    editorial_plan: Optional[dict] = None,
    title_font: Optional[str | Path] = None,
    end_cta: Optional[str | Path | dict] = None,
    loudnorm: bool = True
) -> str:
    """
    Découpe et exporte un Short vertical 9:16 (1080x1920) haute rétention.
    Garantit zéro mot coupé, cadrage intelligent des intervenants et encodage matériel.
    """
    v_path = Path(video_path)
    is_kinetic_template = sub_template in ["kinetic", "kinetic_stack", "belmar_stack"]
    if editorial_plan is not None:
        if is_kinetic_template or editorial_plan.get("style") in ("kinetic", "kinetic_stack"):
            from tools.kinetic_subtitles import validate_kinetic_plan
            validate_kinetic_plan(editorial_plan)
        else:
            from tools.editorial_plan import validate_editorial_plan
            validate_editorial_plan(editorial_plan)
    if not v_path.exists():
        # Tentative dans le dossier input/
        candidate = Path("input") / video_path
        if candidate.exists():
            v_path = candidate
        else:
            raise FileNotFoundError(f"Vidéo introuvable : {video_path}")

    # Résolution et assainissement du nom de base
    stem = v_path.stem
    clean_base = "".join(c for c in stem if c.isalnum()).lower() or "clip"

    # Calibration acoustique des bornes (début et fin parfaits)
    if snap_boundaries and transcript_path and os.path.exists(str(transcript_path)):
        all_words = load_all_words(transcript_path)
        if all_words:
            start_time, end_time = snap_short_boundaries(all_words, start_time, end_time)

    duration = max(0.5, end_time - start_time)

    # Détermination du fichier de sortie
    if output_path is None:
        sub_dir = DEFAULT_OUTPUT_DIR / clean_base
        sub_dir.mkdir(parents=True, exist_ok=True)
        final_output = sub_dir / f"{clean_base}_{int(start_time)}_{int(end_time)}.mp4"
    else:
        final_output = Path(output_path)
        final_output.parent.mkdir(parents=True, exist_ok=True)

    print(f"\n[Shorty Cutter] ✂️  Clip : {start_time:.2f}s -> {end_time:.2f}s (Durée: {duration:.2f}s)")
    print(f"[Shorty Cutter] 📐 Mode : {mode.upper()} | Titre : {hook_title or '(Aucun)'}")

    # Métadonnées vidéo source
    meta = get_video_metadata(v_path)
    width = meta["width"]
    height = meta["height"]

    # 1. Base : Filtre de recadrage visuel
    base_filter, strategy = get_smart_reframing_filter(
        video_path=v_path,
        start_time=start_time,
        end_time=end_time,
        width=width,
        height=height,
        mode=mode,
        is_podcast=is_podcast,
        duo_mode=duo_mode,
        square_bg=square_bg
    )
    print(f"[Shorty Cutter] 🎯 Stratégie : {strategy}")

    # Réinitialisation stricte des timestamps (PTS) pour synchronisation parfaite vidéo / sous-titres / audio
    # Indispensable sur les formats MPEG-TS / streams où FFmpeg conserve le décalage de demuxing (>1.5s)
    filter_chain = f"[0:v]setpts=PTS-STARTPTS[v_pts];" + base_filter.replace("[0:v]", "[v_pts]").replace("[v]", "[base]")
    last_stream = "[base]"
    ffmpeg_inputs = ["-i", str(v_path.resolve())]

    # 1b. Étalonnage & Filtres Vidéo (Exposition, Netteté, Filtres personnalisés)
    video_filters = []
    if exposure is not None and exposure != 0.0:
        video_filters.append(f"exposure={exposure:.2f}")
    if sharpen:
        amount = 0.8 if isinstance(sharpen, bool) else float(sharpen)
        video_filters.append(f"unsharp=5:5:{amount:.2f}:5:5:0.0")
    if video_filter and str(video_filter).strip():
        video_filters.append(str(video_filter).strip())

    if video_filters:
        combined_vf = ",".join(video_filters)
        filter_chain += f";{last_stream}{combined_vf}[graded]"
        last_stream = "[graded]"
        print(f"[Shorty Cutter] 🎨 Étalonnage vidéo actif : {combined_vf}")

    # 2. Titre d'accroche (Hook Headline Overlay)
    overlay_png_path = None
    input_index = 1

    is_square = mode.lower() in ["square", "1:1", "square_blur", "square_black", "square_blackbars"]
    canvas_w = 1080
    canvas_h = 1080 if is_square else CANVAS_HEIGHT

    # Séparation stricte des 2 versions de Card :
    # - card / rounded / crop_card_1to1 : bandes noires strictement vierges (ZÉRO titre).
    # - crop_card_title / card_title / card_with_title : titre permanent en en-tête supérieur.
    mode_lower = mode.lower()
    if mode_lower in [
        "card", "rounded", "rounded_corners", "podcast_card",
        "crop_card_1to1", "card_1to1", "rounded_card_1to1"
    ]:
        enable_title = False
        title_duration = None
    elif mode_lower in [
        "tri-zone", "smart", "1:1", "square", "square_blur", "square_black", "square_blackbars",
        "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
    ]:
        title_duration = None  # Permanent tout au long de la vidéo

    if enable_title and hook_title and hook_title.strip():
        slug = final_output.stem
        overlay_png_path = DEFAULT_TEMP_DIR / f"title_{slug}.png"
        resolved_title_font = title_font
        if not resolved_title_font and (str(sub_template).startswith("advercase") or "advercase" in str(sub_template).lower()):
            adv_font = Path("assets/fonts/Advercase-Bold.otf")
            if adv_font.exists():
                resolved_title_font = adv_font
        create_title_overlay(
            title_text=hook_title,
            output_png=overlay_png_path,
            layout_mode=mode,
            canvas_w=canvas_w,
            canvas_h=canvas_h,
            guest_text=guest_name,
            keywords=title_keywords,
            with_box=False if is_square else None,
            font_path=resolved_title_font
        )
        ffmpeg_inputs.extend(["-loop", "1", "-i", str(overlay_png_path.resolve())])
        if title_duration and title_duration > 0:
            filter_chain += f";{last_stream}[{input_index}:v]overlay=0:0:enable='between(t,0,{title_duration:.2f})':shortest=1[with_title]"
        else:
            filter_chain += f";{last_stream}[{input_index}:v]overlay=0:0:shortest=1[with_title]"
        last_stream = "[with_title]"
        input_index += 1

    # 2b. Watermark / Logo de marque (Sponsor, Whop, LADbible, etc.)
    if watermark_path and os.path.exists(str(watermark_path)):
        wm_path = Path(watermark_path).resolve()
        ffmpeg_inputs.extend(["-loop", "1", "-i", str(wm_path)])
        
        wm_cfg = watermark_config or {}
        scale_w = wm_cfg.get("scale_width", 200)
        pos = wm_cfg.get("position", "bottom_left")
        margin_x = wm_cfg.get("margin_x", 40)
        margin_y = wm_cfg.get("margin_y", 260)
        
        if pos == "bottom_left":
            ov_pos = f"{margin_x}:H-h-{margin_y}"
        elif pos == "bottom_right":
            ov_pos = f"W-w-{margin_x}:H-h-{margin_y}"
        elif pos == "top_left":
            ov_pos = f"{margin_x}:{margin_y}"
        elif pos == "top_right":
            ov_pos = f"W-w-{margin_x}:{margin_y}"
        else:
            ov_pos = f"{margin_x}:H-h-{margin_y}"

        filter_chain += f";[{input_index}:v]scale={scale_w}:-1[wm];{last_stream}[wm]overlay={ov_pos}:shortest=1[with_wm]"
        last_stream = "[with_wm]"
        input_index += 1

    # 2c. Carton / Overlay CTA de fin de campagne (ex: "Full Show on YouTube @...")
    if end_cta:
        cta_cfg = end_cta if isinstance(end_cta, dict) else {"file": str(end_cta)}
        cta_file = cta_cfg.get("file")
        if cta_file and os.path.exists(str(cta_file)):
            cta_path = Path(cta_file).resolve()
            cta_dur = float(cta_cfg.get("duration", 3.0))
            cta_start = max(0.0, duration - cta_dur)
            cta_scale_w = int(cta_cfg.get("scale_width", 760))
            cta_margin_y = int(cta_cfg.get("margin_y", 230))
            cta_pos = cta_cfg.get("position", "bottom_center")
            if cta_pos == "center":
                cta_ov = "(W-w)/2:(H-h)/2"
            elif cta_pos == "top_center":
                cta_ov = f"(W-w)/2:{cta_margin_y}"
            else:
                cta_ov = f"(W-w)/2:H-h-{cta_margin_y}"
            ffmpeg_inputs.extend(["-loop", "1", "-i", str(cta_path)])
            filter_chain += (
                f";[{input_index}:v]scale={cta_scale_w}:-1[cta];"
                f"{last_stream}[cta]overlay={cta_ov}:enable='gte(t,{cta_start:.2f})':shortest=1[with_cta]"
            )
            last_stream = "[with_cta]"
            input_index += 1
            print(f"[Shorty Cutter] 📣 End CTA actif : {cta_path.name} (de {cta_start:.2f}s à {duration:.2f}s)")

    # 3. Sous-titres dynamiques (ASS, Éditoriaux, Kinetic ou Motion B-Roll)
    ass_path = None
    is_editorial_mode = enable_subtitles and sub_template in ["editorial", "editorial_hybrid", "editorial_cinema"]
    is_kinetic_mode = enable_subtitles and sub_template in ["kinetic", "kinetic_stack", "belmar_stack"]
    is_motion_mode = enable_subtitles and sub_template in ["motion", "motion_broll", "broll", "typo_broll"]
    temp_base_path = None
    temp_part_path = None
    if is_editorial_mode or is_kinetic_mode or is_motion_mode:
        import uuid
        slug = final_output.stem
        temp_base_path = DEFAULT_TEMP_DIR / f"base_{slug}_{uuid.uuid4().hex[:6]}.mp4"
        intermediate_output = temp_base_path
    else:
        temp_part_path = final_output.with_suffix(".part.mp4")
        intermediate_output = temp_part_path

    if not (is_editorial_mode or is_kinetic_mode or is_motion_mode) and enable_subtitles and sub_template != "none" and transcript_path and os.path.exists(str(transcript_path)):
        import uuid
        slug = final_output.stem
        ass_path = DEFAULT_TEMP_DIR / f"sub_{slug}_{uuid.uuid4().hex[:6]}.ass"
        generate_subtitles_ass(
            transcript_path=transcript_path,
            clip_start=start_time,
            clip_end=end_time,
            output_ass_path=ass_path,
            template=sub_template,
            layout_mode=mode,
            mask_profanity=bleep
        )
        ass_escaped = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
        user_fonts = os.path.expanduser('~/AppData/Local/Microsoft/Windows/Fonts').replace('\\', '/')
        assets_fonts = str(Path("assets/fonts").resolve()).replace('\\', '/')
        font_dir = assets_fonts if os.path.exists(assets_fonts) else user_fonts
        fonts_arg = f":fontsdir='{font_dir.replace(':', chr(92) + ':')}'" if os.path.exists(font_dir) else ""

        cfg_template = SUBTITLE_TEMPLATES.get(sub_template, {})
        is_diff_mode = sub_template.startswith("difference") or cfg_template.get("style_mode") == "difference"

        if is_diff_mode:
            clip_dur = max(0.5, end_time - start_time)
            filter_chain += (
                f";color=c=black:s={canvas_w}x{canvas_h}:r=30:d={clip_dur:.2f},ass='{ass_escaped}'{fonts_arg},format=gbrp[subs];"
                f"{last_stream}format=gbrp[vid];"
                f"[vid][subs]blend=all_mode=difference,format=yuv420p[v]"
            )
        else:
            filter_chain += f";{last_stream}ass='{ass_escaped}'{fonts_arg},format=yuv420p[v]"
    else:
        filter_chain += f";{last_stream}format=yuv420p[v]"

    # 3b. Normalisation stricte des timestamps audio (zéro décalage avec la vidéo)
    filter_chain += ";[0:a]asetpts=PTS-STARTPTS[a_clean]"
    audio_map = "[a_clean]"
    last_audio_stream = "[a_clean]"
    if bleep and transcript_path and os.path.exists(str(transcript_path)):
        all_words = load_all_words(transcript_path)
        t_lang = None
        try:
            import json
            with open(transcript_path, "r", encoding="utf-8") as f:
                t_lang = json.load(f).get("language")
        except Exception:
            pass
        profanities = find_profanities_in_words(all_words, clip_start=start_time, clip_end=end_time, lang=t_lang)
        if profanities:
            bleep_intervals = build_bleep_intervals(profanities, clip_duration=duration)
            bleep_res = build_audio_bleep_filter(bleep_intervals, clip_duration=duration, sound_type=bleep_sound, input_stream=last_audio_stream)
            if bleep_res:
                audio_chain, audio_label = bleep_res
                filter_chain += f";{audio_chain}"
                audio_map = audio_label
                last_audio_stream = audio_label
                masked_summary = ", ".join(p["masked_word"] for p in profanities)
                sound_info = resolve_bleep_sound(bleep_sound)
                sfx_desc = f"{sound_info['name']} {sound_info['emoji']}"
                print(f"[Shorty Cutter] 🔇 Bleeping actif : {len(bleep_intervals)} {sfx_desc} inséré(s) sur {len(profanities)} juron(s) ({masked_summary}).")
        else:
            print("[Shorty Cutter] 🔇 Bleeping actif : Aucun juron détecté dans cet extrait.")

    # 3c. Accentuation sonore des montants d'argent (Cha-Ching ! 🎰💰)
    if money_sfx and transcript_path and os.path.exists(str(transcript_path)):
        all_words = load_all_words(transcript_path)
        money_matches = find_money_occurrences(all_words, clip_start=start_time, clip_end=end_time)
        if money_matches:
            money_res = build_money_sfx_filter(money_matches, clip_duration=duration, input_stream=last_audio_stream)
            if money_res:
                m_chain, m_label = money_res
                filter_chain += f";{m_chain}"
                audio_map = m_label
                last_audio_stream = m_label
                m_summary = ", ".join(m["clean"] for m in money_matches)
                print(f"[Shorty Cutter] 🎰 Sound Design Argent : {len(money_matches)} Cha-Ching 💰 inséré(s) sur les montants ({m_summary}).")
        else:
            print("[Shorty Cutter] 🎰 Sound Design Argent : Aucun montant détecté dans cet extrait.")

    # 3d. Normalisation audio Broadcast (-14 LUFS, idéal TikTok/Reels/Shorts Content Rewards)
    if loudnorm:
        filter_chain += f";{last_audio_stream}highpass=f=80,acompressor=threshold=-18dB:ratio=2.5:attack=5:release=80,loudnorm=I=-14:TP=-1.0:LRA=11[a_norm]"
        audio_map = "[a_norm]"
        last_audio_stream = "[a_norm]"

    # 3e. Micro-fondus audio transparents en entrée/sortie (supprime 100 % des clics/pops aux coupes)
    if duration >= 0.3:
        fade_in_d = min(0.035, duration * 0.1)
        fade_out_d = min(0.06, duration * 0.15)
        fade_out_st = max(0.0, duration - fade_out_d)
        filter_chain += (
            f";{last_audio_stream}afade=t=in:st=0:d={fade_in_d:.3f},"
            f"afade=t=out:st={fade_out_st:.3f}:d={fade_out_d:.3f}[a_final]"
        )
        audio_map = "[a_final]"
        last_audio_stream = "[a_final]"

    # 4. Détection de l'encodeur optimal
    # Pour un fichier intermédiaire destiné au moteur Pillow (editorial/kinetic/motion),
    # utiliser un encodage quasi sans perte (CRF 14 ultrafast) évite la double compression lossy.
    if is_editorial_mode or is_kinetic_mode or is_motion_mode:
        encoder_name, encoder_flags = "libx264", ["-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p"]
    else:
        encoder_name, encoder_flags = get_optimal_encoder(encoder)
    print(f"[Shorty Cutter] ⚡ Encodeur sélectionné : {encoder_name}")

    def _build_ffmpeg_cmd(enc_name: str, enc_flags: list) -> list:
        cmd = [
            "-y",
            "-ss", f"{start_time:.3f}",
            "-t", f"{duration:.3f}"
        ]
        cmd.extend(ffmpeg_inputs)
        cmd.extend([
            "-filter_complex", filter_chain,
            "-map", "[v]",
            "-map", audio_map,
            "-t", f"{duration:.3f}",
            "-c:v", enc_name
        ])
        cmd.extend(enc_flags)
        cmd.extend([
            "-c:a", "aac",
            "-b:a", "192k",
            "-movflags", "+faststart",
            "-shortest",
            str(intermediate_output.resolve())
        ])
        return cmd

    def _prepare_clip_words() -> tuple[list, Optional[str]]:
        t_lang_local = None
        try:
            import json as _json
            with open(transcript_path, "r", encoding="utf-8") as _f:
                t_lang_local = _json.load(_f).get("language")
        except Exception:
            pass
        all_w = load_all_words(transcript_path)
        prepared = []
        for w in all_w:
            if w["end"] >= start_time and w["start"] <= end_time:
                rel_start = max(0.0, round(w["start"] - start_time, 3))
                rel_end = max(rel_start + 0.05, round(w["end"] - start_time, 3))
                raw_w = w.get("word", "")
                if bleep and is_profanity(raw_w, lang=t_lang_local):
                    raw_w = mask_profane_word(raw_w)
                prepared.append({
                    "word": raw_w,
                    "start": rel_start,
                    "end": rel_end,
                    "score": w.get("score", 1.0)
                })
        return prepared, t_lang_local

    try:
        args = _build_ffmpeg_cmd(encoder_name, encoder_flags)
        try:
            run_ffmpeg(args)
        except RuntimeError as e:
            if encoder_name != "libx264":
                print(f"[Shorty Cutter] ⚠️ Conflit matériel '{encoder_name}'. Bascule automatique de secours sur 'libx264' (CPU)...")
                fallback_args = _build_ffmpeg_cmd("libx264", ["-preset", "veryfast", "-crf", "20"])
                run_ffmpeg(fallback_args)
            else:
                raise

        if is_editorial_mode and transcript_path and os.path.exists(str(transcript_path)):
            print(f"[Shorty Cutter] 🎨 Incrustation des sous-titres éditoriaux haute fidélité (editorial_hybrid)...", flush=True)
            from tools.editorial_subtitles import EditorialPlanner, EditorialSubtitleRenderer
            clip_words, t_lang_local = _prepare_clip_words()
            plan = _mask_plan_profanities(editorial_plan, lang=t_lang_local) if (editorial_plan and bleep) else editorial_plan
            if plan is None:
                planner = EditorialPlanner(use_api=False)
                plan = planner.plan_from_words_deterministic(clip_words)
            renderer = EditorialSubtitleRenderer(layout_mode=mode)
            render_success = renderer.render_overlay(
                input_video=str(temp_base_path.resolve()),
                output_video=str(final_output.resolve()),
                plan=plan,
                start=0.0,
                duration=duration,
                source_words=clip_words
            )
            if not render_success:
                raise RuntimeError("Échec du rendu éditorial : aucun export sans captions ne sera présenté comme réussi.")
        elif is_kinetic_mode and transcript_path and os.path.exists(str(transcript_path)):
            print(f"[Shorty Cutter] 🔥 Incrustation des sous-titres Kinetic Stack Néon ({sub_template})...", flush=True)
            from tools.kinetic_subtitles import KineticPlanner, KineticSubtitleRenderer
            clip_words, t_lang_local = _prepare_clip_words()
            plan = _mask_plan_profanities(editorial_plan, lang=t_lang_local) if (editorial_plan and bleep) else editorial_plan
            if plan is None:
                planner = KineticPlanner()
                plan = planner.plan_from_words(clip_words)
            renderer = KineticSubtitleRenderer(layout_mode=mode, fps=meta.get("fps") or 30)
            render_success = renderer.render_overlay(
                input_video=str(temp_base_path.resolve()),
                output_video=str(final_output.resolve()),
                plan=plan,
                start=0.0,
                duration=duration,
            )
            if not render_success:
                raise RuntimeError("Échec du rendu kinetic_stack : aucun export sans captions ne sera présenté comme réussi.")
        elif is_motion_mode and transcript_path and os.path.exists(str(transcript_path)):
            print(f"[Shorty Cutter] 🎬 Incrustation des sous-titres & B-Roll Typography-in-Motion ({sub_template})...", flush=True)
            from tools.motion_subtitles import MotionPlanner, MotionSubtitleRenderer
            clip_words, t_lang_local = _prepare_clip_words()
            plan = _mask_plan_profanities(editorial_plan, lang=t_lang_local) if (editorial_plan and bleep) else editorial_plan
            if plan is None:
                planner = MotionPlanner()
                plan = planner.plan_from_words(clip_words)
            renderer = MotionSubtitleRenderer(layout_mode=mode, fps=meta.get("fps") or 30)
            render_success = renderer.render_overlay(
                input_video=str(temp_base_path.resolve()),
                output_video=str(final_output.resolve()),
                plan=plan,
                start=0.0,
                duration=duration,
            )
            if not render_success:
                raise RuntimeError("Échec du rendu motion : aucun export sans captions ne sera présenté comme réussi.")
        elif temp_part_path is not None and temp_part_path.exists():
            os.replace(str(temp_part_path), str(final_output))
    finally:
        # Nettoyage automatique des intermédiaires par défaut
        if temp_part_path is not None and temp_part_path.exists():
            temp_part_path.unlink(missing_ok=True)
        if not keep_intermediates:
            if overlay_png_path and overlay_png_path.exists():
                overlay_png_path.unlink(missing_ok=True)
            if ass_path and ass_path.exists():
                ass_path.unlink(missing_ok=True)
            if temp_base_path and temp_base_path.exists():
                temp_base_path.unlink(missing_ok=True)

    print(f"[Shorty Cutter] ✅ Short généré avec succès : {final_output}")
    return str(final_output.resolve())
