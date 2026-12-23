"""
Moteur d'assemblage et de découpage vidéo pour Shorty AI.
Coordonne le recadrage adaptatif, les titres d'accroche, les sous-titres ASS
et l'encodage matériel haute performance (Intel QuickSync, NVENC ou CPU).
"""

import os
import sys
from uuid import uuid4
from pathlib import Path
from typing import Optional, List

from tools.decide import dressing, sound
from tools.engine.graph import Graph
from tools.ffmpeg import encode, get_video_metadata, get_optimal_encoder
from tools.reframer import get_smart_reframing_filter
from tools.ffmpeg import SOURCE_AUDIO_FILTER
from tools.subtitles import generate_subtitles_ass
from tools.editorial_plan import EDITORIAL_STYLES, KINETIC_STYLES, MOTION_STYLES
from tools.boundary import load_all_words, snap_short_boundaries
from tools.bleeper import is_profanity, mask_profane_word
from config import DEFAULT_OUTPUT_DIR, DEFAULT_TEMP_DIR, CANVAS_WIDTH, CANVAS_HEIGHT, SUBTITLE_TEMPLATES


def _compose_ass(input_stream: str, output_label: str, ass_filters: list[str], caption_enable: str) -> str:
    filters = ",".join(ass_filters)
    if not caption_enable:
        return f"{input_stream}{filters}[{output_label}]"

    # ASS has no timeline support. Blend passes through the clean video when disabled.
    return (
        f"{input_stream}split[{output_label}_clean][{output_label}_ass];"
        f"[{output_label}_ass]{filters}[{output_label}_rendered];"
        f"[{output_label}_clean][{output_label}_rendered]"
        f"blend=all_mode=normal:all_opacity=0{caption_enable}[{output_label}]"
    )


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
    source_caption_policy=None,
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
    loudnorm: bool = True,
    edit_plan: Optional[dict] = None,
    podcast_sfx: bool = False,
    intro: str = "none",
    intro_sound: bool = True,
    text_sfx: str = "none",
    framing_focus: Optional[str] = None,
    preserve_illustrations: bool = False,
) -> str:
    """
    Découpe et exporte un Short vertical 9:16 (1080x1920) haute rétention.
    Garantit zéro mot coupé, cadrage intelligent des intervenants et encodage matériel.
    """
    if podcast_sfx and not is_podcast:
        raise ValueError("Les effets audio podcast nécessitent le mode podcast.")
    v_path = Path(video_path)
    if editorial_plan is not None:
        from tools.editorial_plan import validate_caption_plan

        validate_caption_plan(editorial_plan, sub_template if enable_subtitles else None)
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
    source_caption_intervals = ()
    if enable_subtitles and source_caption_policy:
        from tools.subtitles_detector import detect_caption_intervals

        source_caption_intervals = detect_caption_intervals(video_path, start_time, end_time)
        if source_caption_intervals:
            if source_caption_policy == "preserve":
                enable_subtitles = False

    # Détermination du fichier de sortie
    if output_path is None:
        sub_dir = DEFAULT_OUTPUT_DIR / clean_base
        sub_dir.mkdir(parents=True, exist_ok=True)
        final_output = sub_dir / f"{clean_base}_{int(start_time)}_{int(end_time)}.mp4"
    else:
        final_output = Path(output_path)
        final_output.parent.mkdir(parents=True, exist_ok=True)

    render_id = uuid4().hex
    print(f"\n[Shorty Cutter] ✂️  Clip : {start_time:.2f}s -> {end_time:.2f}s (Durée: {duration:.2f}s)")
    print(f"[Shorty Cutter] 📐 Mode : {mode.upper()} | Titre : {hook_title or '(Aucun)'}")

    # Métadonnées vidéo source
    meta = get_video_metadata(v_path)
    width = meta["width"]
    height = meta["height"]
    if edit_plan is None and framing_focus:
        import json

        from tools.editorial_plan import COMPOSED_CAPTION_STYLES
        from tools.podcast import prepare_podcast

        transcript = {}
        if framing_focus == "speaker" and transcript_path and Path(transcript_path).is_file():
            transcript = json.loads(Path(transcript_path).read_text(encoding="utf-8"))
        _, _, edit_plan = prepare_podcast(
            v_path, start_time, end_time, transcript, meta, align=False,
            captions=enable_subtitles and sub_template not in COMPOSED_CAPTION_STYLES,
            preserve_illustrations=preserve_illustrations, framing_focus=framing_focus,
            duo_mode=duo_mode,
        )
    special_captions = []
    caption_source = transcript_path
    if edit_plan:
        from tools.edit_plan import validate_edit_layout, validate_edit_plan

        edit_plan = validate_edit_plan(edit_plan, start_time, end_time)
        validate_edit_layout(edit_plan, mode, width, height)
        special_captions = [(i["start"], i["end"]) for i in edit_plan["intervals"]
                            if i["frame"] in ("panels", "typography")]
        notes = edit_plan.get("audio_boundaries", {})
        if transcript_path and Path(transcript_path).is_file() and (
                special_captions or any(key in notes for key in ("start_word", "end_word"))):
            import json

            caption_source = json.loads(Path(transcript_path).read_text(encoding="utf-8"))
            if "approved_bounds" in edit_plan:
                approved_start, approved_end = edit_plan["approved_bounds"]
                for segment in caption_source.get("segments", []):
                    if not segment.get("words"):
                        continue
                    segment["words"] = [word for word in segment["words"]
                                        if word["end"] > approved_start and word["start"] < approved_end]
                caption_source["segments"] = [s for s in caption_source["segments"] if s.get("words")]
            for segment in caption_source.get("segments", []):
                for word in segment.get("words", []):
                    for side in ("start", "end"):
                        anchor = notes.get(side + "_word")
                        if anchor and (word[side] == anchor[side]
                                       and word["word"].strip() == anchor["word"]):
                            word[side] = anchor["time"]
                    word["start"] = min(word["start"], word["end"] - 0.01)

    # 1. Base : Filtre de recadrage visuel
    if edit_plan and all(item["frame"] != "auto" for item in edit_plan["intervals"]):
        base_filter = (
            f"[0:v]scale={CANVAS_WIDTH}:{CANVAS_HEIGHT}:"
            "force_original_aspect_ratio=decrease:force_divisible_by=2,"
            f"pad={CANVAS_WIDTH}:{CANVAS_HEIGHT}:(ow-iw)/2:(oh-ih)/2,setsar=1[v]"
        )
        strategy = "director_edit_plan"
    else:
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
    graph = Graph(str(v_path.resolve()))
    if edit_plan:
        from tools.edit_plan import compile_edit_plan

        shots, last_stream, edit_inputs = compile_edit_plan(
            edit_plan, base_filter, width, height, meta.get("fps"), mode,
            reserve_title=bool(enable_title and hook_title),
        )
        at = [i for i, item in enumerate(edit_inputs) if item == "-i"]
        for first, last in zip([0, *(i + 2 for i in at)], at):
            graph.input(*edit_inputs[first:last + 2])
        graph.add(shots)
        graph.video = last_stream
    else:
        graph.add(base_filter.replace("[0:v]", graph.source()).replace("[v]", "[base]"))
        graph.video = "[base]"

    # 2. Habillage
    flash_path = final_output.with_name(f".{final_output.stem}.{render_id}.part.rgba") if intro == "flash" else None
    for effect in dressing.colour(exposure, sharpen, video_filter):
        effect.compile(graph)
    opened = dressing.opening(intro, graph, start_time, duration, mode, meta.get("fps"), flash_path)
    if not opened:
        intro = "none"
    overlay_png_path = DEFAULT_TEMP_DIR / f"title_{final_output.stem}_{render_id}.png"
    titled = dressing.title(hook_title, overlay_png_path, mode, enabled=enable_title, duration=title_duration,
                            guest=guest_name, keywords=title_keywords, font=title_font, template=sub_template)
    for effect in [*opened, *titled, *dressing.logo(watermark_path, watermark_config),
                   *dressing.end_card(end_cta, duration)]:
        effect.compile(graph)
    canvas_w, canvas_h = dressing.canvas(mode)

    # 3. Sous-titres dynamiques (ASS, Éditoriaux, Kinetic ou Motion B-Roll)
    ass_path = None
    montage_ass = None
    is_editorial_mode = enable_subtitles and sub_template in EDITORIAL_STYLES
    is_kinetic_mode = enable_subtitles and sub_template in KINETIC_STYLES
    is_motion_mode = enable_subtitles and sub_template in MOTION_STYLES
    temp_base_path = None
    temp_part_path = final_output.with_name(f".{final_output.stem}.{render_id}.part.mp4")
    if is_editorial_mode or is_kinetic_mode or is_motion_mode:
        import uuid
        slug = final_output.stem
        temp_base_path = DEFAULT_TEMP_DIR / f"base_{slug}_{uuid.uuid4().hex[:6]}.mp4"
        intermediate_output = temp_base_path
    else:
        intermediate_output = temp_part_path

    caption_files = []
    if not (is_editorial_mode or is_kinetic_mode or is_motion_mode) and enable_subtitles and sub_template != "none" and transcript_path and os.path.exists(str(transcript_path)):
        import uuid
        slug = final_output.stem
        ass_path = DEFAULT_TEMP_DIR / f"sub_{slug}_{uuid.uuid4().hex[:6]}.ass"
        generate_subtitles_ass(
            transcript_path=caption_source,
            clip_start=start_time,
            clip_end=end_time,
            output_ass_path=ass_path,
            template=sub_template,
            layout_mode=mode,
            mask_profanity=bleep,
            excluded_intervals=[*special_captions, *source_caption_intervals],
        )
        caption_files.append(ass_path)
        ass_escaped = str(ass_path.resolve()).replace("\\", "/").replace(":", "\\:")
        user_fonts = os.path.expanduser('~/AppData/Local/Microsoft/Windows/Fonts').replace('\\', '/')
        assets_fonts = str(Path("assets/fonts").resolve()).replace('\\', '/')
        font_dir = assets_fonts if os.path.exists(assets_fonts) else user_fonts
        fonts_arg = f":fontsdir='{font_dir.replace(':', chr(92) + ':')}'" if os.path.exists(font_dir) else ""

        ass_filter = f"ass='{ass_escaped}'{fonts_arg}"
        ass_layers = []
        if special_captions:
            from tools.montage_captions import write_montage_captions

            montage_ass = ass_path.with_name(ass_path.stem + "_montage.ass")
            write_montage_captions(montage_ass, caption_source, edit_plan, mode, sub_template, bleep)
            caption_files.append(montage_ass)
            montage_path = montage_ass.resolve().as_posix().replace(":", "\\:")
            ass_layers.append(f"ass='{montage_path}'{fonts_arg}")

        source_visible = "+".join(f"gte(t,{a:.3f})*lt(t,{b:.3f})" for a, b in source_caption_intervals)
        caption_enable = f":enable='not({source_visible})'" if source_visible else ""
        cfg_template = SUBTITLE_TEMPLATES.get(sub_template, {})
        is_diff_mode = sub_template.startswith("difference") or cfg_template.get("style_mode") == "difference"

        if is_diff_mode:
            if ass_layers:
                graph.add(_compose_ass(graph.video, "montage_text", ass_layers, caption_enable))
                graph.video = "[montage_text]"
            graph.add(
                f"color=c=black:s={canvas_w}x{canvas_h}:r=30:d={duration:.3f},{ass_filter},format=gbrp[subs];"
                f"{graph.video}format=gbrp[vid];"
                f"[vid][subs]blend=all_mode=difference{caption_enable},format=yuv420p[v]"
            )
        else:
            ass_layers.append(ass_filter)
            graph.add(_compose_ass(graph.video, "with_captions", ass_layers, caption_enable))
            graph.add("[with_captions]format=yuv420p[v]")
    else:
        graph.add(f"{graph.video}format=yuv420p[v]")

    # 4. Son
    graph.sound(f"[0:a]{SOURCE_AUDIO_FILTER}", "a_clean")
    spoken, language = [], None
    if transcript_path and os.path.exists(str(transcript_path)):
        import json

        spoken = load_all_words(transcript_path)
        language = json.loads(Path(transcript_path).read_text(encoding="utf-8")).get("language")
    for effect in sound.voice(spoken, language, start_time, end_time, duration, bleep=bleep, bleep_sound=bleep_sound,
                              money_sfx=money_sfx, loudnorm=loudnorm):
        effect.compile(graph)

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
        renderer = None
        plan = None
        if is_editorial_mode or is_kinetic_mode or is_motion_mode:
            if not transcript_path or not Path(transcript_path).is_file():
                raise ValueError("Les sous-titres avancés nécessitent une transcription.")
            clip_words, language = _prepare_clip_words()
            plan = _mask_plan_profanities(editorial_plan, lang=language) if editorial_plan and bleep else editorial_plan
            overlay_options = {"excluded_intervals": source_caption_intervals, "preferred_encoder": encoder}
            if is_editorial_mode and sub_template == "spatial":
                from tools.spatial_subtitles import SpatialRenderer, spatial_plan

                if plan is None:
                    plan = spatial_plan(clip_words)
                renderer = SpatialRenderer(layout_mode=mode)
                overlay_options["source_words"] = clip_words
            elif is_editorial_mode:
                from tools.editorial_subtitles import EditorialPlanner, EditorialSubtitleRenderer

                if plan is None:
                    plan = EditorialPlanner(use_api=False).plan_from_words_deterministic(clip_words)
                renderer = EditorialSubtitleRenderer(layout_mode=mode)
                overlay_options["source_words"] = clip_words
            elif is_kinetic_mode:
                from tools.kinetic_subtitles import KineticPlanner, KineticSubtitleRenderer

                if plan is None:
                    plan = KineticPlanner().plan_from_words(clip_words)
                renderer = KineticSubtitleRenderer(layout_mode=mode, fps=meta.get("fps") or 30)
            else:
                from tools.motion_subtitles import MotionPlanner, MotionSubtitleRenderer

                if plan is None:
                    plan = MotionPlanner().plan_from_words(clip_words)
                renderer = MotionSubtitleRenderer(layout_mode=mode, fps=meta.get("fps") or 30)

        starts = []
        if flash_path or podcast_sfx or intro != "none" or text_sfx != "none":
            from tools.podcast_sfx import ass_cue_starts

            starts = [t for path in caption_files for t in ass_cue_starts(path)]
            if plan:
                starts.extend(float(scene["start"]) for scene in plan.get("scenes", []))
            starts = [t for t in starts if not any(a <= t < b for a, b in source_caption_intervals)]
        for effect in sound.accents(
            starts, duration, intro=intro, intro_sound=intro_sound, text_sfx=text_sfx, title=bool(titled),
            podcast=podcast_sfx and not flash_path and intro == "none" and text_sfx == "none", edit_plan=edit_plan,
        ):
            effect.compile(graph)

        before = ["-y", "-ss", f"{start_time:.3f}", "-t", f"{duration:.3f}", *graph.inputs]
        if edit_plan:
            before += ["-filter_complex_threads", "2"]
        before += ["-filter_complex", graph.text, "-map", "[v]", "-map", graph.audio, "-t", f"{duration:.3f}"]
        after = ["-c:a", "aac", "-b:a", "192k", "-movflags", "+faststart", "-shortest", str(intermediate_output.resolve())]
        if edit_plan and edit_plan.get("montage_version") and meta.get("fps"):
            after = ["-r", str(meta["fps"]), *after]
        if temp_base_path:
            # Presque sans perte : les sous-titres dessinés demandent un second encodage.
            selected = ("libx264", ["-preset", "ultrafast", "-crf", "14", "-pix_fmt", "yuv420p"])
        else:
            selected = get_optimal_encoder(encoder)
        print(f"[Shorty Cutter] ⚡ Encodeur sélectionné : {selected[0]}")
        encode(before, selected, after, spare=["-preset", "veryfast", "-crf", "20"],
               cpu_threads=3 if edit_plan else None)

        if renderer is not None:
            print(f"[Shorty Cutter] Incrustation des sous-titres ({sub_template})", flush=True)
            if not renderer.render_overlay(
                input_video=str(temp_base_path.resolve()),
                output_video=str(temp_part_path.resolve()),
                plan=plan,
                start=0.0,
                duration=duration,
                **overlay_options,
            ):
                raise RuntimeError(f"Échec du rendu des sous-titres {sub_template}.")
        if not temp_part_path.is_file() or temp_part_path.stat().st_size == 0:
            raise RuntimeError("Le moteur n’a pas produit de vidéo exploitable.")
        os.replace(temp_part_path, final_output)
    finally:
        if flash_path:
            flash_path.unlink(missing_ok=True)
        # Nettoyage automatique des intermédiaires par défaut
        if temp_part_path is not None and temp_part_path.exists():
            temp_part_path.unlink(missing_ok=True)
        if not keep_intermediates:
            overlay_png_path.unlink(missing_ok=True)
            if montage_ass:
                montage_ass.unlink(missing_ok=True)
            if ass_path and ass_path.exists():
                ass_path.unlink(missing_ok=True)
            if temp_base_path and temp_base_path.exists():
                temp_base_path.unlink(missing_ok=True)

    print(f"[Shorty Cutter] ✅ Short généré avec succès : {final_output}")
    return str(final_output.resolve())
