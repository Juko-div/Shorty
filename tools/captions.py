"""
Module de génération intelligente de légendes et gestion des captions pour Shorty AI.
Génère automatiquement des descriptions haute rétention, accroches virales et hashtags
ciblés (TikTok, Reels, Shorts) à chaque export vidéo (auto, render, batch).
"""

import os
import re
import json
from pathlib import Path
from typing import List, Dict, Any, Optional

from tools.editorial_policy import NARRATIVE_GENRES


# Mots-clés thématiques et hashtags associés
THEMATIC_HASHTAGS = {
    "love": ["#loveisblind", "#dating", "#relationships", "#love", "#realitytv"],
    "marry": ["#loveisblind", "#marriage", "#wedding", "#dating", "#relationship"],
    "dating": ["#dating", "#relationshiptips", "#couples", "#datingadvice"],
    "music": ["#music", "#artist", "#musician", "#hitmaker", "#musicindustry"],
    "money": ["#money", "#business", "#success", "#mindset", "#entrepreneur"],
    "million": ["#millionaire", "#argent", "#money", "#business", "#success"],
    "podcast": ["#podcast", "#interview", "#podcasts", "#realtalk"],
    "entertainment": ["#entertainment", "#tvshow", "#talkshow", "#highlight"],
    "reaction": ["#reaction", "#reactionvideo", "#hilarious", "#funny"],
    "snack": ["#snackwars", "#foodchallenge", "#tastetest", "#food"],
    "challenge": ["#challenge", "#showdown", "#vs", "#game"],
    "funny": ["#funny", "#comedy", "#hilarious", "#lol", "#relatable"],
    "joke": ["#funny", "#comedy", "#humour", "#blague"],
    "argent": ["#argent", "#business", "#succes", "#entrepreneur"],
    "amour": ["#amour", "#couple", "#relation", "#love"],
    "france": ["#france", "#tiktokfrance", "#french"],
}

UNIVERSAL_HASHTAGS = ["#shorts", "#viral", "#reels", "#tiktok", "#fyp"]

def extract_text_from_transcript(
    transcript_path: str | Path | Dict[str, Any],
    start_time: float,
    end_time: float,
    max_words: int = 35
) -> str:
    """Extrait le texte prononcé dans un intervalle [start, end] depuis un transcript."""
    try:
        if isinstance(transcript_path, (str, Path)):
            p = Path(transcript_path)
            if not p.exists():
                return ""
            with open(p, "r", encoding="utf-8") as f:
                data = json.load(f)
        else:
            data = transcript_path

        words = []
        for seg in data.get("segments", []):
            seg_words = seg.get("words", [])
            if seg_words:
                for w in seg_words:
                    if float(w.get("end", 0)) >= start_time and float(w.get("start", 0)) <= end_time:
                        word_str = w.get("word", "").strip()
                        if word_str:
                            words.append(word_str)
            else:
                s_st = float(seg.get("start", 0))
                s_et = float(seg.get("end", 0))
                if s_et >= start_time and s_st <= end_time:
                    text_str = seg.get("text", "").strip()
                    if text_str:
                        words.extend(text_str.split())

        if words:
            selected = words[:max_words]
            res = " ".join(selected).strip()
            if len(words) > max_words:
                res += "..."
            return res
    except Exception:
        pass
    return ""

def clean_topic_name(stem: str) -> str:
    """Nettoie le nom d'une vidéo pour en déduire le sujet principal."""
    s = stem.lower()
    if "lib" in s or "loveisblind" in s or "love_is_blind" in s:
        return "Love Is Blind"
    if "akon" in s:
        return "Akon"
    if "nicolas" in s and "vans" in s:
        return "Nicolas Vans"
    # Nettoyage standard des séparateurs et suffixes
    cleaned = re.sub(r'[_.-]+', ' ', stem)
    cleaned = re.sub(r'\b(screener|1080p|720p|h264|x264|webrip|hdrip)\b', '', cleaned, flags=re.I)
    return cleaned.strip().title() or "Podcast"

def select_emoji(title: str, text: str) -> str:
    """Sélectionne un emoji expressif en fonction de la tonalité."""
    combined = (title + " " + text).lower()
    if "?" in title:
        return "👀"
    if any(k in combined for k in ["crazy", "insane", "shocking", "incroyable", "dingue", "4k"]):
        return "🤯"
    if any(k in combined for k in ["million", "money", "argent", "dollar", "bank"]):
        return "💰"
    if any(k in combined for k in ["love", "marry", "husband", "wife", "dating", "amour"]):
        return "❤️"
    if any(k in combined for k in ["funny", "laugh", "joke", "cringe", "hilarious", "drôle"]):
        return "😂"
    if any(k in combined for k in ["warning", "mistake", "danger", "dead", "prison", "grave"]):
        return "⚠️"
    return "🔥"

def generate_social_caption(
    title: str,
    text: Optional[str] = None,
    topic: Optional[str] = None,
    language: Optional[str] = None,
    genre: Optional[str] = None
) -> str:
    """
    Génère une légende complète prête à publier avec accroche, résumé et hashtags.
    Optimisée pour TikTok, Instagram Reels et YouTube Shorts selon le genre.
    """
    t_clean = (title or "").strip()
    # Si le titre est tout en majuscules, on l'adoucit pour l'accroche ou on le garde percutant
    emoji = select_emoji(t_clean, text or "")

    lang = (language or "en").lower()
    if not language and text:
        # Détection rapide fr vs en
        fr_words = {"le", "la", "les", "des", "pourquoi", "comment", "dans", "avec", "est", "c'est"}
        words_in_text = set(text.lower().split())
        if len(words_in_text.intersection(fr_words)) >= 2:
            lang = "fr"
        else:
            lang = "en"

    # Construction du corps de la légende
    lines = []
    lines.append(f"{t_clean} {emoji}")
    lines.append("")

    # Teaser ou citation marquante si disponible
    if text and text.strip():
        # Première phrase propre
        first_sentence = re.split(r'[.!?]', text.strip())[0].strip()
        if len(first_sentence) > 10:
            if lang == "fr":
                lines.append(f"« {first_sentence} »")
            else:
                lines.append(f'"{first_sentence}"')
            lines.append("")

    # Call-to-action adapté au genre et à la langue
    is_entertainment = genre in NARRATIVE_GENRES
    if is_entertainment:
        if lang == "fr":
            lines.append("Regarde leur réaction jusqu'au bout 😂 Ton avis en commentaire 👇")
        else:
            lines.append("Wait for the reaction at the end 😂 Drop your thoughts below 👇")
    elif lang == "fr":
        lines.append("Tu en penses quoi ? Dis-le en commentaire 👇")
    else:
        lines.append("What are your thoughts on this? Drop a comment below 👇")

    lines.append("")

    # Construction des hashtags ciblés (ordre déterministe)
    combined_search = (t_clean + " " + (topic or "") + " " + (text or "")).lower()
    
    selected_tags = []
    seen = set()

    def add_tag(tag: str):
        if tag not in seen:
            seen.add(tag)
            selected_tags.append(tag)

    if topic:
        clean_tag = "#" + "".join(c for c in topic.lower() if c.isalnum())
        if len(clean_tag) > 1:
            add_tag(clean_tag)

    if is_entertainment:
        add_tag("#entertainment")
        add_tag("#reaction")

    for keyword, kw_tags in THEMATIC_HASHTAGS.items():
        if keyword in combined_search:
            for tg in kw_tags:
                add_tag(tg)

    for ut in UNIVERSAL_HASHTAGS:
        add_tag(ut)

    # 8 à 10 hashtags optimaux pour les algorithmes
    ordered_tags = selected_tags[:10]
    lines.append(" ".join(ordered_tags))

    return "\n".join(lines).strip()

def save_or_update_caption_file(
    captions_file: Path | str,
    video_path: Path | str,
    title: str,
    caption: str,
    index: Optional[int] = None
) -> List[Dict[str, Any]]:
    """
    Sauvegarde ou met à jour de façon incrémentale une entrée dans captions_ready_to_post.json.
    Ne supprime jamais les entrées déjà existantes des autres vidéos du dossier.
    """
    cap_path = Path(captions_file)
    cap_path.parent.mkdir(parents=True, exist_ok=True)

    v_p = Path(video_path)
    file_str = str(v_p)
    slug = v_p.stem

    existing_entries: List[Dict[str, Any]] = []
    if cap_path.exists():
        try:
            with open(cap_path, "r", encoding="utf-8") as f:
                data = json.load(f)
                if isinstance(data, list):
                    existing_entries = data
        except Exception:
            existing_entries = []

    # Vérifier si l'entrée existe déjà (par slug ou nom de fichier)
    found_idx = -1
    for i, entry in enumerate(existing_entries):
        entry_slug = entry.get("slug")
        entry_file = entry.get("file") or entry.get("video") or ""
        if (entry_slug and entry_slug == slug) or Path(entry_file).name == v_p.name:
            found_idx = i
            break

    entry_data = {
        "index": index if index is not None else (len(existing_entries) + 1),
        "slug": slug,
        "title": title,
        "file": file_str,
        "caption": caption
    }

    if found_idx >= 0:
        # Mise à jour
        if index is None and "index" in existing_entries[found_idx]:
            entry_data["index"] = existing_entries[found_idx]["index"]
        existing_entries[found_idx] = entry_data
    else:
        existing_entries.append(entry_data)

    # Tri par index ou par nom de fichier
    existing_entries.sort(key=lambda x: (x.get("index", 999), x.get("slug", "")))

    with open(cap_path, "w", encoding="utf-8") as f:
        json.dump(existing_entries, f, ensure_ascii=False, indent=2)

    return existing_entries
