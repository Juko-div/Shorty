"""
Rendu d'un clip à partir des options de la CLI, des campagnes et du studio podcast.
Prend les décisions une par une (tools/decide), en fait un montage, puis le rend (tools/render.py).
"""

import json
import os
from dataclasses import replace
from uuid import uuid4
from pathlib import Path
from typing import Optional, List

from tools.boundary import load_all_words, snap_short_boundaries
from tools.decide import captions, dressing, extras, framing, sound, sound_design
from tools.decide.words import MARGIN, heard
from tools.editorial_plan import ANIMATED, COMPOSED_CAPTION_STYLES
from tools.engine import caption_styles
from tools.decide.picture import complete
from tools.engine.capabilities import node
from tools.engine.montage import Montage
from tools.ffmpeg import get_video_metadata
from tools.manifest import file_identity, save_montage
from tools.render import render
from config import DEFAULT_OUTPUT_DIR, DEFAULT_TEMP_DIR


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
    sfx: Optional[list | str] = None,
    color: Optional[dict] = None,
    windows: Optional[list] = None,
    caption_choices: Optional[dict] = None,
    former_framing: bool = False,
) -> str:
    """
    Découpe et exporte un Short vertical 9:16 (1080x1920) haute rétention.
    Garantit zéro mot coupé, cadrage intelligent des intervenants et encodage matériel.
    """
    if podcast_sfx and not is_podcast:
        raise ValueError("Les effets audio podcast nécessitent le mode podcast.")
    animated = ANIMATED.get(sub_template, sub_template)
    if caption_choices and animated not in caption_styles.names():
        raise ValueError(f"« captions » règle les styles animés : {', '.join(caption_styles.names())}. « {sub_template} » n'en est pas un.")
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
    scanned = enable_subtitles and source_caption_policy
    if scanned:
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
        from tools.podcast import prepare_podcast

        transcript = {}
        if framing_focus == "speaker" and transcript_path and Path(transcript_path).is_file():
            transcript = json.loads(Path(transcript_path).read_text(encoding="utf-8"))
        _, _, edit_plan = prepare_podcast(
            v_path, start_time, end_time, transcript, meta, align=False,
            captions=enable_subtitles and sub_template not in COMPOSED_CAPTION_STYLES,
            preserve_illustrations=preserve_illustrations, framing_focus=framing_focus,
            duo_mode=duo_mode, mode=mode,
        )
    if edit_plan:
        from tools.edit_plan import validate_edit_layout, validate_edit_plan

        edit_plan = validate_edit_plan(edit_plan, start_time, end_time)
        validate_edit_layout(edit_plan, mode, width, height)

    flash_file = final_output.with_name(f".{final_output.stem}.{render_id}.part.rgba")
    has_words = bool(transcript_path) and Path(transcript_path).is_file()
    words, language, longer = (), None, end_time - start_time < duration
    listened = has_words and (bleep or money_sfx or sfx or windows or (enable_subtitles and sub_template != "none"))
    if listened:
        words, language = heard(transcript_path, start_time, end_time)
        if longer:  # A very short cut is lengthened. What is said after it stays out.
            words = tuple(word for word in words if word["start"] <= end_time)
    try:
        # Cadrage
        options = dict(is_podcast=is_podcast, duo_mode=duo_mode, square_bg=square_bg, former=former_framing)
        if edit_plan:
            nodes, strategy = framing.planned(edit_plan, v_path, start_time, end_time, width, height, meta.get("fps"),
                                              mode=mode, has_title=bool(enable_title and hook_title), **options)
        else:
            nodes, strategy = framing.automatic(v_path, start_time, end_time, width, height, mode=mode, fps=meta.get("fps"), **options)
        print(f"[Shorty Cutter] 🎯 Stratégie : {strategy}")

        # Habillage
        nodes += [*extras.windows(windows, words, start_time, duration), *dressing.colour(exposure, sharpen, video_filter), *extras.colors(color)]
        clip = Montage(str(v_path.resolve()), start_time, duration, tuple(nodes), encoder=encoder, fps=meta.get("fps"),
                       words=words, language=language)
        opened = dressing.opening(intro, clip, mode, flash_file)
        titled = dressing.title(hook_title, mode, enabled=enable_title, duration=title_duration,
                                guest=guest_name, keywords=title_keywords, font=title_font, template=sub_template)
        nodes += [*opened, *titled, *dressing.logo(watermark_path, watermark_config),
                  *dressing.end_card(end_cta, duration)]

        # Sous-titres
        drawn, caption_starts = None, []
        composed = enable_subtitles and sub_template in COMPOSED_CAPTION_STYLES and not caption_choices
        if composed and (editorial_plan or not has_words):  # A plan written for the old drawing keeps it.
            drawn = captions.drawn(has_words, language, template=sub_template, mode=mode, masked=bleep,
                                   hidden=source_caption_intervals, plan=editorial_plan)
        elif enable_subtitles and animated in caption_styles.names() and has_words:
            nodes.append(node("captions.animated", style=animated, layout=mode, masked=bleep, hidden=source_caption_intervals,
                              **extras.captions(caption_choices, words, start_time, duration)))
        elif enable_subtitles and sub_template != "none" and has_words:
            nodes.append(captions.written(
                words, template=sub_template, mode=mode, masked=bleep, hidden=source_caption_intervals, edit_plan=edit_plan,
                until={"from": "end", "offset": end_time - start_time - duration} if longer else None))
        if podcast_sfx or text_sfx != "none":
            written = [item for item in nodes if item.type in ("captions.written", "captions.animated")]
            caption_starts = captions.starts(replace(clip, nodes=tuple(written), captions=drawn))

        # Son
        nodes += sound.voice(words, language, start_time, end_time, duration, bleep=bleep, bleep_sound=bleep_sound,
                             money_sfx=money_sfx, loudnorm=loudnorm)
        visible = [t for t in caption_starts if not any(a <= t < b for a, b in source_caption_intervals)]
        nodes += sound.accents(
            visible, words, start_time, duration, intro=intro if opened else "none", intro_sound=intro_sound, text_sfx=text_sfx,
            title=bool(titled), podcast=podcast_sfx and intro == "none" and text_sfx == "none", edit_plan=edit_plan)
        if sfx == "auto":
            picture = replace(clip, nodes=tuple(nodes))
            strong = {name for item in nodes if item.type == "captions.animated" for name in item.strong}
            nodes += sound_design.design(words, strong, sound_design.shots(picture, sound_design.cuts(picture)), start_time, duration)
        else:
            nodes += extras.sfx(sfx, words, start_time, duration)

        campaign = edit_plan and edit_plan.get("montage_version")
        analysed = longer or edit_plan or editorial_plan or scanned or strategy not in framing.FIXED
        margin = 0.0 if analysed else MARGIN if listened else float("inf")
        montage = complete(replace(
            clip, nodes=tuple(nodes), captions=drawn, output_fps=meta.get("fps") if campaign else None,
            planned=bool(edit_plan), known=(max(0.0, min(start_time, start_time - margin)),
                                            max(start_time + duration, min(end_time + margin, meta.get("duration") or 0)))))
        render(montage, final_output, DEFAULT_TEMP_DIR, keep_intermediates)
    finally:
        flash_file.unlink(missing_ok=True)
    try:
        save_montage(final_output, montage, {
            "mode": mode, "is_podcast": is_podcast, "duo_mode": duo_mode, "square_bg": square_bg,
            "framing_focus": framing_focus, "preserve_illustrations": preserve_illustrations,
            "framer": None if former_framing or edit_plan else "people",
            "source_captions": bool(scanned), "bleep": bleep, "bleep_sound": bleep_sound, "money_sfx": money_sfx,
            **({"transcript": file_identity(transcript_path),
                "heard": [start_time - MARGIN, end_time if longer else end_time + MARGIN]} if listened else {})})
    except (OSError, ValueError) as error:  # The clip is good. It only cannot be corrected later.
        print(f"[Shorty Cutter] ⚠️ Montage non gardé, ce clip ne pourra pas être corrigé : {error}")

    print(f"[Shorty Cutter] ✅ Short généré avec succès : {final_output}")
    return str(final_output.resolve())
