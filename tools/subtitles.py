"""
Générateur de sous-titres ASS professionnels pour Shorty AI.
Gère les styles Karaoké dynamique (mot-à-mot surligné) et Statique Clean Bold,
adaptés aux interfaces TikTok, Instagram Reels et YouTube Shorts.
"""

import json
import os
import re
from pathlib import Path
from typing import Dict, Any, Optional, Set

from config import SUBTITLE_TEMPLATES, OFFICIAL_YELLOW_ASS
from tools.bleeper import is_profanity, mask_profane_word
from tools.title import STOP_WORDS

def format_ass_time(seconds: float) -> str:
    """Convertit des secondes en format ASS standard : H:MM:SS.cs"""
    seconds = max(0.0, seconds)
    hours = int(seconds // 3600)
    minutes = int((seconds % 3600) // 60)
    secs = seconds % 60
    return f"{hours}:{minutes:02d}:{secs:05.2f}"

def missing_font(template: str) -> str:
    """Police demandée par un style et absente de ce PC, ou rien. Une autre la remplacerait sans prévenir."""
    from PIL import ImageFont

    asked = SUBTITLE_TEMPLATES.get(template, {}).get("font_name")
    if not asked:
        return ""
    key = asked.lower().replace(" ", "").replace("-", "")
    for path in (Path(__file__).resolve().parents[1] / "assets" / "fonts").glob("*.[to]tf"):
        family, style = ImageFont.truetype(str(path), 20).getname()
        if key in (name.lower().replace(" ", "").replace("-", "") for name in (family, f"{family} {style}", path.stem)):
            return ""
    installed = Path(os.environ.get("WINDIR", "C:/Windows")) / "Fonts"
    return "" if any(key in path.stem.lower().replace(" ", "").replace("-", "") for path in installed.glob("*.?t?")) else asked


def get_available_templates() -> Dict[str, Dict[str, Any]]:
    """Retourne le dictionnaire des templates de sous-titres disponibles."""
    return SUBTITLE_TEMPLATES

def select_rare_accent_words(
    clip_words: list,
    clip_duration: float = 15.0,
    min_cooldown: float = 3.2,
    max_rate_per_15s: int = 3
) -> Set[tuple]:
    """
    Sélectionne de manière rare et ciblée les mots les plus marquants de l'ensemble du clip :
    - Chiffres / montants / pourcentages ($40,000, 100M, 50%)
    - Ponctuation forte d'interrogation ou d'exclamation (!, ?)
    - Mots de chute ou fin de phrase marquante (.)
    - Mots porteurs de contenu sémantique fort (hors stop words)
    Garantit une présence rare et percutante (~3 mots pour 15s) avec un cooldown minimum
    (espacement temporel de 3s+) entre deux apparitions.
    """
    if not clip_words:
        return set()

    max_accents = max(1, int(round((max(1.0, clip_duration) / 15.0) * max_rate_per_15s)))

    scored_candidates = []
    NUMBER_WORDS = {
        "MILLION", "BILLION", "HUNDRED", "THOUSAND", "DOLLARS", "DOLLAR",
        "CANS", "BUCKS", "K", "CASH", "POUNDS", "EUROS", "PERCENT"
    }

    for idx, w in enumerate(clip_words):
        raw = w.get("word", "").strip()
        alnum = re.sub(r"[^\w]", "", raw).upper()
        if not alnum or alnum in STOP_WORDS or len(alnum) < 3:
            continue

        score = 0
        if any(c.isdigit() for c in raw) or alnum in NUMBER_WORDS:
            score += 100
        if any(raw.endswith(p) for p in ["!", "?", "…", "..."]):
            score += 85
        elif raw.endswith("."):
            score += 65
        else:
            score += 35

        if len(alnum) >= 7:
            score += 15

        scored_candidates.append((score, w["start"], idx, w))

    scored_candidates.sort(key=lambda x: (-x[0], x[1]))

    selected = []
    for sc, st, idx, w in scored_candidates:
        if len(selected) >= max_accents:
            break
        if all(abs(st - s_time) >= min_cooldown for _, s_time, _, _ in selected):
            selected.append((sc, st, idx, w))

    return {(round(w.get("start", 0.0), 3), w.get("word", "").strip()) for _, _, _, w in selected}


def identify_accent_words(chunk: list) -> Set[int]:
    """
    Identifie les indices des mots d'un chunk à styliser en police accent (Advercase) et couleur vive :
    1. Chiffres / montants / pourcentages (ex: 10, 1000$, 50%)
    2. Ponctuation forte de fin d'interrogation ou exclamation (!, ?, :, …)
    3. Mot-clé sémantique fort ou mot de chute du syntagme (hors stop-words)
    4. Ponctuation de fin de phrase (.)
    Garantit un contraste esthétique optimal (généralement 1 mot accentué par groupe).
    """
    if not chunk:
        return set()

    clean_words = []
    has_digit = []
    has_strong_punct = []
    has_end_punct = []

    for w in chunk:
        raw_w = w.get("word", "").strip()
        c_alnum = re.sub(r"[^\w]", "", raw_w).upper()
        clean_words.append(c_alnum)
        has_digit.append(any(c.isdigit() for c in raw_w))
        has_strong_punct.append(any(raw_w.endswith(p) for p in ["!", "?", ":", "—", "…", "..."]))
        has_end_punct.append(any(raw_w.endswith(p) for p in [".", "!", "?", ";", ":", "…", "..."]))

    # 1. Chiffres prioritaires
    digit_indices = [i for i, d in enumerate(has_digit) if d]
    if digit_indices:
        return {digit_indices[-1]}

    # 2. Ponctuation forte (!, ?)
    strong_indices = [i for i, sp in enumerate(has_strong_punct) if sp]
    if strong_indices:
        return {strong_indices[-1]}

    # 3. Mots porteurs de contenu sémantique (hors stop words)
    content_indices = [
        i for i, cw in enumerate(clean_words)
        if cw and cw not in STOP_WORDS and len(cw) >= 2
    ]
    if content_indices:
        if (len(chunk) - 1) in content_indices:
            return {len(chunk) - 1}
        return {content_indices[-1]}

    # 4. Ponctuation de fin de phrase
    end_indices = [i for i, ep in enumerate(has_end_punct) if ep]
    if end_indices:
        return {end_indices[-1]}

    # 5. Par défaut, dernier mot du chunk
    return {len(chunk) - 1}

def _by_sentence(words: list, most: int) -> list:
    """Groupes d'au plus `most` mots. Une fin de phrase, une pause ou une autre voix commence un nouveau groupe."""
    groups = []
    for word in words:
        last = groups[-1][-1] if groups else None
        if (last is None or len(groups[-1]) >= most or word.get("is_seg_start") or word["start"] - last["end"] >= 0.6
                or last["word"].strip().rstrip("\"'»)”’").endswith((".", "?", "!", "…"))):
            groups.append([])
        groups[-1].append(word)
    return groups


def generate_subtitles_ass(
    transcript_path: str | Path | Dict[str, Any],
    clip_start: float,
    clip_end: float,
    output_ass_path: str | Path = "temp/clip.ass",
    template: str = "karaoke",
    layout_mode: str = "full",
    mask_profanity: bool = False,
    **override_kwargs
) -> str:
    """
    Génère un fichier de sous-titres ASS calé au millième de seconde.
    Adapte la position verticale (MarginV) en fonction du layout (tri-zone ou plein écran).
    """
    cfg = SUBTITLE_TEMPLATES.get(template, SUBTITLE_TEMPLATES["karaoke"]).copy()

    # Surcharges ponctuelles
    for k, v in override_kwargs.items():
        if v is not None:
            cfg[k] = v

    font_name = cfg["font_name"]
    font_size = cfg["font_size"]
    margin_v = cfg["margin_v"]
    words_per_line = cfg["words_per_line"]
    style_mode = cfg["style_mode"]
    primary_color = cfg["primary_color"]
    outline_color = cfg["outline_color"]
    back_color = cfg.get("back_color", "&H80000000")
    outline = cfg.get("outline", 4)
    shadow = cfg.get("shadow", 1)
    uppercase = cfg.get("uppercase", True)
    lowercase = cfg.get("lowercase", False)
    strip_punctuation = cfg.get("strip_punctuation", False)
    highlight_color = cfg.get("highlight_color", OFFICIAL_YELLOW_ASS)
    wrap_style = cfg.get("wrap_style", 0)
    margin_l = cfg.get("margin_l", 60)
    margin_r = cfg.get("margin_r", 60)
    spacing = cfg.get("spacing", 0)
    alignment = cfg.get("alignment", 2)
    adaptive_chunking = cfg.get("adaptive_chunking", False)
    max_words = cfg.get("max_words", words_per_line)
    pause_threshold = cfg.get("pause_threshold", 0.18)
    max_chunk_duration = cfg.get("max_chunk_duration", 1.1)
    scale_x = cfg.get("scale_x", 100)
    scale_y = cfg.get("scale_y", 100)
    rare_accents = cfg.get("rare_accents", True)
    accent_alone = cfg.get("accent_alone", False)
    accent_falling = cfg.get("accent_falling_animation", False)
    accent_size = cfg.get("accent_size", None)
    accent_anim_dur = cfg.get("accent_animation_duration", 320)
    accent_anim_dist = cfg.get("accent_animation_distance", 50)
    opening_hook_3words = cfg.get("opening_hook_3words", False)
    opening_hook_font = cfg.get("opening_hook_font_name", "Times New Roman")
    opening_hook_fs = cfg.get("opening_hook_font_size", 85)
    opening_hook_acc_fs = cfg.get("opening_hook_accent_size", 145)

    # Adaptation de l'alignement et de la marge verticale selon le mode de cadrage
    is_square = layout_mode.lower() in ["square", "1:1", "square_blur", "square_black", "square_blackbars"]
    if layout_mode.lower() in [
        "card", "rounded", "rounded_corners", "crop_card_1to1", "card_1to1", "rounded_card_1to1",
        "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
    ]:
        # Règle officielle : Sous-titres confinés à l'intérieur de la carte 1:1, tiers inférieur
        alignment = cfg.get("alignment_card", 2)
        margin_v = cfg.get("margin_v_card", 490)
    elif is_square:
        # Pour le format carré natif pur 1:1 (1080x1080)
        margin_v = cfg.get("margin_v_square", 110)
    elif layout_mode.lower() in ["full", "blur", "fit"]:
        if "margin_v_full" in cfg:
            margin_v = cfg["margin_v_full"]
        elif not cfg.get("fixed_margin_v", False) and margin_v > 320:
            margin_v = 280
    elif layout_mode.lower() in ["tri-zone", "smart"]:
        # Règle officielle formats_spec.json : Sous-titres confinés dans le bandeau noir inférieur (1500px -> 1920px)
        # L'alignement doit être en bas au centre (alignment=2) pour rester dans la bande inférieure
        alignment = cfg.get("alignment_tri", 2)
        margin_v = cfg.get("margin_v_tri", 180)
        # Sécurité : Si margin_v_tri est supérieur à 350px (ex: 750px résiduel de plein écran)
        # ou inférieur à 60px, on le bride à 180px pour garantir son centrage parfait dans le bandeau noir inférieur
        if margin_v > 350 or margin_v < 60:
            margin_v = 180

    out_path = Path(output_ass_path)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if isinstance(transcript_path, (str, Path)):
        with open(transcript_path, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = transcript_path

    segments = data.get("segments", [])
    t_lang = data.get("language")

    # Extraction des mots dans l'intervalle [clip_start, clip_end]
    clip_words = []
    for seg in segments:
        words = seg.get("words", [])
        if words:
            for w_idx, w in enumerate(words):
                w_start = float(w["start"])
                w_end = float(w["end"])
                if w_end >= clip_start and w_start <= clip_end:
                    clean_w = w["word"].strip()
                    if mask_profanity and is_profanity(clean_w, lang=t_lang):
                        clean_w = mask_profane_word(clean_w)
                    if strip_punctuation:
                        clean_w = clean_w.strip(".,!?:;\"'()[]{}-—…«»")
                    if clean_w:
                        clip_words.append({
                            "word": clean_w,
                            "start": max(0.0, w_start - clip_start),
                            "end": min(clip_end - clip_start, w_end - clip_start),
                            "is_seg_start": (w_idx == 0),
                        })
        else:
            s_start = float(seg.get("start", 0.0))
            s_end = float(seg.get("end", 0.0))
            if s_end >= clip_start and s_start <= clip_end:
                clean_t = seg.get("text", "").strip()
                if mask_profanity:
                    clean_t = " ".join(mask_profane_word(t) if is_profanity(t, lang=t_lang) else t for t in clean_t.split())
                if strip_punctuation:
                    clean_t = clean_t.strip(".,!?:;\"'()[]{}-—…«»")
                if clean_t:
                    clip_words.append({
                        "word": clean_t,
                        "start": max(0.0, s_start - clip_start),
                        "end": min(clip_end - clip_start, s_end - clip_start),
                        "is_seg_start": True,
                    })

    excluded = cfg.get("excluded_intervals", ())
    clip_words = [word for word in clip_words
                  if not any(left <= (word["start"] + word["end"]) / 2 < right
                             for left, right in excluded)]

    def format_word(raw_w: str) -> str:
        if lowercase:
            return raw_w.lower()
        elif uppercase:
            return raw_w.upper()
        return raw_w

    dialogue_events = []
    last_event_end = 0.0

    accent_font = cfg.get("accent_font_name")
    if accent_font and accent_font.lower() in ("advercase", "advercase regular", "advercase-regular"):
        accent_font = "Advercase Demo"
    accent_bold = cfg.get("accent_bold", False)
    b_acc = "\\b1" if accent_bold else "\\b0"
    b_base = "\\b1"
    accent_col = cfg.get("accent_color", OFFICIAL_YELLOW_ASS)
    if accent_col and not accent_col.endswith("&"):
        accent_col += "&"
    p_tag = primary_color if primary_color.endswith("&") else primary_color + "&"

    if clip_words:
        # Accroche d'intro 3 mots compacte en léger décalage (style magazine Kallaway / Gadzhi)
        # Ne s'active QUE sur une vraie structure de hook (ex: "The" (droite) \N "difference" (gauche) \N "between" (droite))
        # Ne jamais forcer sur du blabla narratif (ex: "in the mid")
        if opening_hook_3words and len(clip_words) >= 3:
            w0 = clip_words[0]
            w1 = clip_words[1]
            w2 = clip_words[2]

            HOOK_STARTER_ARTICLES = {
                "the", "a", "an", "one", "this", "that", "these", "those",
                "le", "la", "les", "un", "une", "ce", "cet", "cette", "ces"
            }
            HOOK_CONNECTORS = {
                "between", "of", "to", "in", "for", "with", "about", "why", "that",
                "is", "are", "than", "like", "from", "on", "into",
                "entre", "de", "du", "des", "pour", "dans", "sur", "que", "qui", "comme", "avec"
            }

            w0_c = "".join(c for c in w0.get("word", "").lower() if c.isalnum())
            w1_c = "".join(c for c in w1.get("word", "").lower() if c.isalnum())
            w2_c = "".join(c for c in w2.get("word", "").lower() if c.isalnum())

            gap01 = w1["start"] - w0["end"]
            gap12 = w2["start"] - w1["end"]
            total_hook_dur = w2["end"] - w0["start"]

            # Règle stricte de sens : Starter d'article + Vrai mot-clé sémantique (hors stop-words) + Connecteur
            is_valid_hook_structure = (
                w0_c in HOOK_STARTER_ARTICLES
                and w1_c.upper() not in STOP_WORDS
                and len(w1_c) >= 4
                and (w2_c in HOOK_CONNECTORS or len(w2_c) >= 3)
            )

            if (
                w0["start"] <= 0.9
                and gap01 <= 0.45
                and gap12 <= 0.45
                and total_hook_dur <= 2.8
                and is_valid_hook_structure
            ):
                end_hook = max(w2["end"], w0["start"] + 1.2)
                if len(clip_words) > 3 and clip_words[3]["start"] > w2["end"]:
                    end_hook = min(end_hook, clip_words[3]["start"])
                end_hook = max(end_hook, w2["end"])

                t0_str = format_ass_time(w0["start"])
                t1_str = format_ass_time(w1["start"])
                t2_str = format_ass_time(w2["start"])
                end_hook_str = format_ass_time(end_hook)

                txt0 = format_word(w0["word"])
                txt1 = format_word(w1["word"])
                txt2 = format_word(w2["word"])

                # Mot 1 : légèrement à droite (X=580, Y=985), interlignage serré
                dialogue_events.append(
                    f"Dialogue: 0,{t0_str},{end_hook_str},Default,,0,0,0,,{{\\an5\\pos(580,985)\\fad(100,0)\\fn{opening_hook_font}\\fs{opening_hook_fs}\\b0}}{txt0}"
                )
                # Mot 2 : grand mot-clé au centre-gauche (X=500, Y=1055), descente subtile 30px
                dialogue_events.append(
                    f"Dialogue: 0,{t1_str},{end_hook_str},Default,,0,0,0,,{{\\an5\\fad(120,0)\\move(500,1025,500,1055,0,300)\\fn{font_name}\\fs{opening_hook_acc_fs}\\b1}}{txt1}"
                )
                # Mot 3 : légèrement à droite (X=580, Y=1125), interlignage serré
                dialogue_events.append(
                    f"Dialogue: 0,{t2_str},{end_hook_str},Default,,0,0,0,,{{\\an5\\pos(580,1125)\\fad(100,0)\\fn{opening_hook_font}\\fs{opening_hook_fs}\\b0}}{txt2}"
                )

                last_event_end = end_hook
                clip_words = clip_words[3:]

        # Sélection rare et percutante des mots-clés sur tout le clip (~3 pour 15s)
        rare_accent_keys = set()
        if accent_font and rare_accents and clip_words:
            rare_accent_keys = select_rare_accent_words(
                clip_words,
                clip_duration=clip_end - clip_start,
                min_cooldown=cfg.get("min_accent_cooldown", 3.2),
                max_rate_per_15s=cfg.get("max_accents_per_15s", 3)
            )

        if adaptive_chunking:
            word_chunks = []
            curr_chunk = []
            max_word_chars_alone = cfg.get("max_word_chars_alone", 0)
            max_chunk_chars = cfg.get("max_chunk_chars", 0)

            COMMON_STARTERS = {
                "they", "just", "all", "then", "so", "but", "and", "we", "he", "she",
                "it", "you", "i", "when", "if", "because", "well", "here", "there",
                "what", "why", "how", "who", "this", "that", "now", "my", "our", "their",
                "alors", "donc", "mais", "puis", "nous", "vous", "ils", "elles", "je", "tu", "il", "elle", "on", "c'est", "ce", "ces"
            }

            for w in clip_words:
                raw_w = w.get("word", "").strip()
                clean_w = "".join(c for c in raw_w if c.isalnum())
                is_long_word = (max_word_chars_alone > 0 and len(clean_w) >= max_word_chars_alone)
                is_accent_alone_word = accent_alone and bool(accent_font) and (
                    (round(w.get("start", 0.0), 3), raw_w) in rare_accent_keys
                )

                if is_accent_alone_word:
                    if curr_chunk:
                        word_chunks.append(curr_chunk)
                        curr_chunk = []
                    word_chunks.append([w])
                    continue

                if not curr_chunk:
                    curr_chunk.append(w)
                    if is_long_word:
                        word_chunks.append(curr_chunk)
                        curr_chunk = []
                    continue

                prev_raw = curr_chunk[-1].get("word", "").strip()
                p_stripped = prev_raw.rstrip('"\'«»()[]{}”’')
                gap = w["start"] - curr_chunk[-1]["end"]
                dur = w["end"] - curr_chunk[0]["start"]

                # Ponctuation de fin de phrase ou clause
                has_punct = any(p_stripped.endswith(p) for p in [".", "?", "!", ",", ";", "—", ":", "…", "..."])

                # Détection stricte de nouvelle phrase (changement de segment Whisper ou début de phrase capitalisé)
                is_new_seg = w.get("is_seg_start", False)
                prev_is_lower = bool(p_stripped and p_stripped[0].islower())
                is_capitalized = bool(raw_w and raw_w[0].isupper())
                is_sentence_starter = is_capitalized and (clean_w.lower() in COMMON_STARTERS or prev_is_lower or is_new_seg)

                curr_chars = sum(len("".join(c for c in x.get("word", "") if c.isalnum())) for x in curr_chunk)
                exceeds_chars = (max_chunk_chars > 0 and (curr_chars + len(clean_w)) > max_chunk_chars)

                if (
                    len(curr_chunk) >= max_words
                    or gap >= pause_threshold
                    or dur >= max_chunk_duration
                    or has_punct
                    or is_long_word
                    or exceeds_chars
                    or is_new_seg
                    or is_sentence_starter
                ):
                    word_chunks.append(curr_chunk)
                    curr_chunk = [w]
                    if is_long_word:
                        word_chunks.append(curr_chunk)
                        curr_chunk = []
                else:
                    curr_chunk.append(w)
            if curr_chunk:
                word_chunks.append(curr_chunk)
        else:
            word_chunks = _by_sentence(clip_words, words_per_line)

        fsc_acc = "\\fscx100\\fscy100" if (scale_x != 100 or scale_y != 100) else ""
        fsc_base = f"\\fscx{scale_x}\\fscy{scale_y}" if (scale_x != 100 or scale_y != 100) else ""

        for chunk_idx, chunk in enumerate(word_chunks):
            chunk_start = max(last_event_end, chunk[0]["start"])
            chunk_end = max(chunk_start + 0.3, chunk[-1]["end"])

            next_chunk_start = None
            if chunk_idx + 1 < len(word_chunks):
                next_chunk_start = word_chunks[chunk_idx + 1][0]["start"]

            if rare_accents and accent_font:
                accent_indices = {
                    j for j, w in enumerate(chunk)
                    if (round(w.get("start", 0.0), 3), w.get("word", "").strip()) in rare_accent_keys
                }
            else:
                accent_indices = identify_accent_words(chunk) if accent_font else set()

            if style_mode == "karaoke":
                h_tag = highlight_color if highlight_color.endswith("&") else highlight_color + "&"
                fsp_prefix = f"{{\\fsp{spacing}}}" if spacing != 0 else ""

                for idx, active_w in enumerate(chunk):
                    w_start = max(last_event_end, active_w["start"])
                    if idx + 1 < len(chunk):
                        w_end = chunk[idx + 1]["start"]
                        if w_end <= w_start:
                            w_end = max(w_start + 0.2, active_w["end"])
                    else:
                        w_end = max(chunk_end, w_start + 0.3)
                        if next_chunk_start is not None and next_chunk_start > w_start:
                            w_end = min(w_end, next_chunk_start)
                        elif chunk_idx == len(word_chunks) - 1:
                            # Dernier mot du dernier chunk : prolonge jusqu'à la fin du clip
                            w_end = max(w_end, clip_end - clip_start)

                    w_end = max(w_start + 0.05, w_end)
                    last_event_end = w_end

                    start_str = format_ass_time(w_start)
                    end_str = format_ass_time(w_end)

                    parts = []
                    for j, w in enumerate(chunk):
                        txt = format_word(w["word"])
                        is_acc = (j in accent_indices) and bool(accent_font)
                        if j == idx:
                            if is_acc:
                                parts.append(f"{{\\fn{accent_font}{fsc_acc}{b_acc}\\c{accent_col}}}{txt}{{\\fn{font_name}{fsc_base}{b_base}\\c{p_tag}}}")
                            else:
                                parts.append(f"{{\\c{h_tag}}}{txt}{{\\c{p_tag}}}")
                        else:
                            if is_acc:
                                parts.append(f"{{\\fn{accent_font}{fsc_acc}{b_acc}\\c{p_tag}}}{txt}{{\\fn{font_name}{fsc_base}{b_base}\\c{p_tag}}}")
                            else:
                                parts.append(txt)

                    line_text = f"{fsp_prefix}{' '.join(parts).strip()}"
                    dialogue_events.append(
                        f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{line_text}"
                    )
            else:
                # Mode statique (mot-à-mot, cadence adaptative ou multi-mots)
                if words_per_line == 1 and chunk_idx + 1 < len(word_chunks):
                    next_w_start = word_chunks[chunk_idx + 1][0]["start"]
                    # Comble les micro-pauses (< 0.35s) pour un enchaînement fluide sans clignotement
                    if 0 < next_w_start - chunk_end <= 0.35:
                        chunk_end = next_w_start

                if next_chunk_start is not None and next_chunk_start > chunk_start:
                    if 0 < next_chunk_start - chunk_end <= 0.20:
                        chunk_end = next_chunk_start
                    elif chunk_end > next_chunk_start:
                        chunk_end = next_chunk_start
                elif chunk_idx == len(word_chunks) - 1:
                    # Dernier chunk du clip : reste affiché jusqu'à la fin de la vidéo
                    # pour offrir une persistance visuelle confortable au spectateur
                    chunk_end = max(chunk_end, clip_end - clip_start)

                chunk_end = max(chunk_start + 0.1, chunk_end)
                last_event_end = chunk_end

                start_str = format_ass_time(chunk_start)
                end_str = format_ass_time(chunk_end)

                is_accent_alone_chunk = (
                    accent_alone
                    and len(chunk) == 1
                    and bool(accent_font)
                    and (
                        (round(chunk[0].get("start", 0.0), 3), chunk[0].get("word", "").strip()) in rare_accent_keys
                        or 0 in accent_indices
                    )
                )

                if is_accent_alone_chunk:
                    txt = format_word(chunk[0]["word"])
                    fs_tag = f"\\fs{accent_size}" if accent_size else ""
                    if accent_falling:
                        if is_square:
                            tgt_y = 1080 - margin_v
                        elif alignment == 5:
                            tgt_y = 960 if margin_v == 0 else (1920 - margin_v)
                        else:
                            tgt_y = 1920 - margin_v
                        st_y = tgt_y - accent_anim_dist
                        anim_tag = f"\\an{alignment}\\fad(180,0)\\move(540,{st_y},540,{tgt_y},0,{accent_anim_dur})"
                        line_text = f"{{{anim_tag}\\fn{accent_font}{fs_tag}{b_acc}\\c{accent_col}}}{txt}"
                    else:
                        line_text = f"{{\\fn{accent_font}{fs_tag}{b_acc}\\c{accent_col}}}{txt}"
                    dialogue_events.append(
                        f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{line_text}"
                    )
                    continue

                if spacing != 0 and (len(chunk) > 1 or adaptive_chunking):
                    parts = []
                    for w_i, w in enumerate(chunk):
                        w_txt = format_word(w["word"])
                        if w_i in accent_indices and accent_font:
                            parts.append(
                                f"{{\\fsp{spacing}}}{{\\fn{accent_font}{fsc_acc}{b_acc}\\c{accent_col}}}{w_txt}{{\\fn{font_name}{fsc_base}{b_base}\\c{p_tag}}}{{\\fsp0}}"
                            )
                        else:
                            parts.append(f"{{\\fsp{spacing}}}{w_txt}{{\\fsp0}}")
                    line_text = " ".join(parts).strip()
                else:
                    parts = []
                    fsp_prefix = f"{{\\fsp{spacing}}}" if spacing != 0 else ""
                    for w_i, w in enumerate(chunk):
                        w_txt = format_word(w["word"])
                        if w_i in accent_indices and accent_font:
                            parts.append(
                                f"{{\\fn{accent_font}{fsc_acc}{b_acc}\\c{accent_col}}}{w_txt}{{\\fn{font_name}{fsc_base}{b_base}\\c{p_tag}}}"
                            )
                        else:
                            parts.append(w_txt)
                    line_text = f"{fsp_prefix}{' '.join(parts).strip()}"

                dialogue_events.append(
                    f"Dialogue: 0,{start_str},{end_str},Default,,0,0,0,,{line_text}"
                )

    style_spacing = spacing if (words_per_line == 1 and not adaptive_chunking) else 0

    play_res_y = 1080 if is_square else 1920

    ass_header = f"""[Script Info]
ScriptType: v4.00+
PlayResX: 1080
PlayResY: {play_res_y}
ScaledBorderAndShadow: yes
WrapStyle: {wrap_style}

[V4+ Styles]
Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding
Style: Default,{font_name},{font_size},{primary_color},&H000000FF,{outline_color},{back_color},-1,0,0,0,{scale_x},{scale_y},{style_spacing},0,1,{outline},{shadow},{alignment},{margin_l},{margin_r},{margin_v},1

[Events]
Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text
"""
    ass_body = "\n".join(dialogue_events)
    full_ass = ass_header + ass_body + "\n"

    with open(out_path, "w", encoding="utf-8") as f:
        f.write(full_ass)

    return str(out_path.resolve())
