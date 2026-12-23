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

from tools.decide import captions, dressing, sound
from tools.engine.graph import Graph
from tools.ffmpeg import encode, get_video_metadata, get_optimal_encoder
from tools.reframer import get_smart_reframing_filter
from tools.ffmpeg import SOURCE_AUDIO_FILTER
from tools.editorial_plan import COMPOSED_CAPTION_STYLES
from tools.boundary import load_all_words, snap_short_boundaries
from config import DEFAULT_OUTPUT_DIR, DEFAULT_TEMP_DIR, CANVAS_WIDTH, CANVAS_HEIGHT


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
    if edit_plan:
        from tools.edit_plan import validate_edit_layout, validate_edit_plan

        edit_plan = validate_edit_plan(edit_plan, start_time, end_time)
        validate_edit_layout(edit_plan, mode, width, height)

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

    spoken, language = [], None
    if transcript_path and os.path.exists(str(transcript_path)):
        import json

        spoken = load_all_words(transcript_path)
        language = json.loads(Path(transcript_path).read_text(encoding="utf-8")).get("language")

    # 3. Sous-titres
    drawn, caption_files, temp_base_path = None, [], None
    temp_part_path = final_output.with_name(f".{final_output.stem}.{render_id}.part.mp4")
    if enable_subtitles and sub_template in COMPOSED_CAPTION_STYLES:
        drawn = captions.drawn(transcript_path, language, start_time, end_time, template=sub_template, mode=mode,
                               masked=bleep, hidden=source_caption_intervals, plan=editorial_plan)
        temp_base_path = DEFAULT_TEMP_DIR / f"base_{final_output.stem}_{render_id}.mp4"
    elif enable_subtitles and sub_template != "none" and transcript_path and os.path.exists(str(transcript_path)):
        nodes, caption_files = captions.written(
            transcript_path, DEFAULT_TEMP_DIR / f"sub_{final_output.stem}_{render_id}.ass", start_time, end_time,
            duration, template=sub_template, mode=mode, size=dressing.canvas(mode), masked=bleep,
            hidden=source_caption_intervals, edit_plan=edit_plan)
        for effect in nodes:
            effect.compile(graph)
    graph.picture(f"{graph.video}format=yuv420p", "v")
    intermediate_output = temp_base_path or temp_part_path

    # 4. Son
    graph.sound(f"[0:a]{SOURCE_AUDIO_FILTER}", "a_clean")
    for effect in sound.voice(spoken, language, start_time, end_time, duration, bleep=bleep, bleep_sound=bleep_sound,
                              money_sfx=money_sfx, loudnorm=loudnorm):
        effect.compile(graph)

    try:
        starts = []
        if flash_path or podcast_sfx or intro != "none" or text_sfx != "none":
            from tools.podcast_sfx import ass_cue_starts

            starts = [t for path in caption_files for t in ass_cue_starts(path)]
            if drawn:
                starts.extend(float(scene["start"]) for scene in drawn.plan["scenes"])
            starts = [t for t in starts if not any(a <= t < b for a, b in source_caption_intervals)]
        for effect in sound.accents(
            starts, duration, intro=intro, intro_sound=intro_sound, text_sfx=text_sfx, title=bool(titled),
            podcast=podcast_sfx and not flash_path and intro == "none" and text_sfx == "none", edit_plan=edit_plan,
        ):
            effect.compile(graph)

        before = ["-y", "-ss", f"{start_time:.3f}", "-t", f"{duration:.3f}", *graph.inputs]
        if edit_plan:
            before += ["-filter_complex_threads", "2"]
        before += ["-filter_complex", graph.text, "-map", graph.video, "-map", graph.audio, "-t", f"{duration:.3f}"]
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

        if drawn:
            from tools.drawn_captions import burn_montage

            print(f"[Shorty Cutter] Incrustation des sous-titres ({sub_template})", flush=True)
            try:
                burn_montage(drawn, str(temp_base_path.resolve()), str(temp_part_path.resolve()), duration,
                             meta.get("fps"), encoder)
            except Exception as error:
                print(f"[Shorty Cutter] {error}", flush=True)
                raise RuntimeError(f"Échec du rendu des sous-titres {sub_template}.") from error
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
            for path in caption_files:
                path.unlink(missing_ok=True)
            if temp_base_path and temp_base_path.exists():
                temp_base_path.unlink(missing_ok=True)

    print(f"[Shorty Cutter] ✅ Short généré avec succès : {final_output}")
    return str(final_output.resolve())
