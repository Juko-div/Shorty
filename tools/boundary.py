"""
Module Boundary Snapper pour Shorty AI.
Calibre au millième de seconde les bornes de début et fin d'un Short :
- ZÉRO mot coupé au début (marge d'attaque naturelle dans le silence).
- ZÉRO coupure en plein mot ou sur un mot de liaison suspendu.
- Fin posée au cœur d'un vrai silence (respiration) avant la phrase suivante.
- Support multilingue (Français, Anglais, Espagnol, Allemand, etc.).
"""

import json
from pathlib import Path
from typing import List, Dict, Any, Tuple, Optional, Set

from config import (
    ALL_DANGLING_WORDS, DANGLING_WORDS_BY_LANG,
    ALL_THROAT_CLEARING_WORDS, THROAT_CLEARING_WORDS_BY_LANG
)

def clean_word(word: str) -> str:
    """Nettoie la ponctuation d'un mot pour vérification lexicale."""
    return "".join(c for c in word.lower() if c.isalnum() or c == "'")

def load_all_words(transcript_data_or_path: str | Path | Dict[str, Any]) -> List[Dict[str, Any]]:
    """Extrait la liste ordonnée et indexée de tous les mots horodatés d'une vidéo."""
    if isinstance(transcript_data_or_path, (str, Path)):
        p = Path(transcript_data_or_path)
        if not p.exists():
            return []
        with open(p, "r", encoding="utf-8") as f:
            data = json.load(f)
    else:
        data = transcript_data_or_path

    all_words: List[Dict[str, Any]] = []
    for s_idx, seg in enumerate(data.get("segments", [])):
        words = seg.get("words", [])
        if words:
            for w in words:
                clean = clean_word(w["word"])
                all_words.append({
                    "word": w["word"].strip(),
                    "clean": clean,
                    "start": float(w["start"]),
                    "end": float(w["end"]),
                    "seg_id": s_idx,
                    "index": len(all_words)
                })
        else:
            # Fallback si le segment ne contient pas de mots individuels
            text = seg.get("text", "").strip()
            clean = clean_word(text)
            all_words.append({
                "word": text,
                "clean": clean,
                "start": float(seg.get("start", 0.0)),
                "end": float(seg.get("end", 0.0)),
                "seg_id": s_idx,
                "index": len(all_words)
            })
    return all_words

def get_dangling_words(language: Optional[str] = None) -> Set[str]:
    """Retourne l'ensemble des mots de liaison suspendus pour la langue demandée ou global."""
    if language and language.lower() in DANGLING_WORDS_BY_LANG:
        return DANGLING_WORDS_BY_LANG[language.lower()]
    return ALL_DANGLING_WORDS

def get_throat_clearing_words(language: Optional[str] = None) -> Set[str]:
    """Retourne l'ensemble des mots d'hésitation et d'amorce parasite à éliminer du début."""
    if language and language.lower() in THROAT_CLEARING_WORDS_BY_LANG:
        return THROAT_CLEARING_WORDS_BY_LANG[language.lower()]
    return ALL_THROAT_CLEARING_WORDS

def snap_short_boundaries(
    all_words: List[Dict[str, Any]],
    target_start: float,
    target_end: float,
    language: Optional[str] = None,
    min_silence_gap: float = 0.28,
    min_duration: Optional[float] = None,
    max_duration: Optional[float] = None,
    strip_leading_fillers: bool = True
) -> Tuple[float, float]:
    """
    Calibre intelligemment le début et la fin d'un extrait :
    - S'adapte à n'importe quelle durée souhaitée (10s, 30s, 60s, 90s).
    - Élimine le bafouillage et l'hésitation initiale (strip_leading_fillers=True).
    - Empêche toute coupure de consonne initiale.
    - Évite de terminer sur une conjonction ou mot orphelin.
    - Positionne le 'Hard Cut' chirurgical dès la fin de la punchline.
    """
    if not all_words:
        return round(target_start, 2), round(target_end, 2)

    target_dur = max(1.0, target_end - target_start)
    # Tolérance étroite (1.2s à 2.5s) pour respecter scrupuleusement le découpage éditorial
    # et interdire tout débordement sur une question ou phrase suivante
    tolerance = min(2.5, max(1.2, target_dur * 0.15))
    if min_duration is None:
        min_duration = max(0.5, target_dur - tolerance)
    if max_duration is None:
        max_duration = target_dur + tolerance

    dangling = get_dangling_words(language)
    throat_fillers = get_throat_clearing_words(language)

    # 1. SNAP DU DÉBUT (ZÉRO HÉSITATION / ATTACK ON PUNCHLINE)
    # Trouver le mot cible qui commence à ou immédiatement après target_start
    start_candidates = [w for w in all_words if w["end"] > target_start]
    if start_candidates:
        first_w = start_candidates[0]
        f_idx = first_w["index"]

        # Élimination des bafouillages et amorces molles ("so", "yeah", "it's", "well", "like", etc.)
        if strip_leading_fillers:
            curr_idx = f_idx
            while curr_idx < len(all_words):
                cand_w = all_words[curr_idx]
                if cand_w["clean"] in throat_fillers and (cand_w["start"] - target_start) <= 2.2:
                    curr_idx += 1
                else:
                    break
            if curr_idx < len(all_words) and curr_idx != f_idx:
                first_w = all_words[curr_idx]
                f_idx = curr_idx

        if f_idx > 0:
            prev_w = all_words[f_idx - 1]
            pre_silence = max(0.0, first_w["start"] - prev_w["end"])
            # Caler le début dans le silence précédant l'attaque du mot (entre 30ms et 90ms avant)
            snapped_start = first_w["start"] - min(0.09, max(0.03, pre_silence / 2.0))
        else:
            snapped_start = max(0.0, first_w["start"] - 0.05)
    else:
        snapped_start = target_start

    # 2. SNAP DE LA FIN (CHIRURGICAL HARD CUT)
    valid_end_candidates = []
    num_words = len(all_words)

    for i, w in enumerate(all_words):
        dur = w["end"] - snapped_start
        if min_duration <= dur <= max_duration:
            clean = w["clean"]
            has_punct = any(w["word"].endswith(p) for p in [".", "!", "?", "...", ":", ";"])
            # Un mot avec ponctuation forte terminale ne peut PAS être un mot suspendu (ex: "again.", "done.")
            if clean in dangling and not has_punct:
                continue

            # Silence après ce mot
            if i + 1 < num_words:
                next_w = all_words[i + 1]
                gap = max(0.0, next_w["start"] - w["end"])
            else:
                gap = 1.0

            # Si le mot se termine par une ponctuation forte, un silence minime suffit (>= 0.0s)
            # Sinon, exiger un vrai silence de fin de clause (>= min_silence_gap)
            req_gap = 0.0 if has_punct else min_silence_gap

            if gap >= req_gap:
                dist = abs(w["end"] - target_end)
                # Score : pénalise fortement l'éloignement par rapport à target_end
                # pour préserver rigoureusement la chute de la punchline
                score = dist * 3.0 - (6.0 if has_punct else 0.0) - (min(1.0, gap) * 2.0)
                valid_end_candidates.append((score, w, gap))

    if valid_end_candidates:
        valid_end_candidates.sort(key=lambda x: x[0])
        _, best_w, gap = valid_end_candidates[0]

        # Marge acoustique naturelle (vocal decay) : laisse la voix, la consonne et la réverbération
        # s'éteindre complètement sans jamais couper de syllabe ni empiéter sur la phrase suivante.
        # Garde au moins 100ms de silence de sécurité avant le mot suivant.
        safe_margin = max(0.0, gap - 0.10)
        buffer_in_silence = min(0.35, max(0.18, gap * 0.45))
        buffer_in_silence = min(buffer_in_silence, safe_margin)
        snapped_end = best_w["end"] + buffer_in_silence
        try:
            print(f"[Boundary Snapper] [OK] Fin naturelle sur '{best_w['word']}' (pause: {gap:.2f}s, coupure a {snapped_end:.2f}s)")
        except Exception:
            pass
        return round(snapped_start, 2), round(snapped_end, 2)

    # Repli de secours : chercher le dernier silence convenable dans la fenêtre
    fallback_words = [
        w for w in all_words
        if (snapped_start + min_duration) <= w["end"] <= (snapped_start + max_duration)
    ]
    for w in reversed(fallback_words):
        i = w["index"]
        gap = (all_words[i + 1]["start"] - w["end"]) if (i + 1 < num_words) else 1.0
        has_p = any(w["word"].endswith(p) for p in [".", "!", "?", "...", ":", ";"])
        if gap >= 0.20 and (w["clean"] not in dangling or has_p):
            safe_margin = max(0.0, gap - 0.10)
            buffer_in_silence = min(0.35, max(0.18, gap * 0.45))
            buffer_in_silence = min(buffer_in_silence, safe_margin)
            snapped_end = w["end"] + buffer_in_silence
            return round(snapped_start, 2), round(snapped_end, 2)

    return round(snapped_start, 2), round(target_end, 2)
