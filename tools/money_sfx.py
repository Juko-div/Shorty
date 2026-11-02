"""
Module de détection des montants d'argent et sound design d'accentuation (Shorty SFX).
Permet de repérer les sommes financières et montants chocs dans une transcription Whisper
(ex: '$100,000', '50k', '10 million dollars', '100 euros', 'cent mille euros') et d'insérer
automatiquement le son culte de la caisse enregistreuse ('Cha-Ching !' / 'Ka-Ching !')
par-dessus la voix sans couper ni altérer la parole des intervenants.
"""

import re
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple

DEFAULT_CHA_CHING_PATH = Path(__file__).resolve().parent.parent / "assets" / "audio" / "cha_ching.wav"

# Mots-clés et devises financières
CURRENCY_WORDS = {
    "dollar", "dollars", "buck", "bucks", "cent", "cents",
    "euro", "euros", "pound", "pounds", "yen", "yens", "k", "grand", "m",
    "million", "millions", "billion", "billions", "milliard", "milliards",
    "balles", "thous", "thousand", "thousands", "mille"
}

# Regex pour détecter les montants formatés (ex: $100,000, 50k, 10M, 100€, etc.)
MONEY_REGEX = re.compile(
    r"""(?xi)
    (?:
        [\$€£¥]\s*\d+(?:[.,]\d+)*(?:\s*(?:k|grand|m|million|millions|billion|billions|milliard|milliards))?
        |
        \b\d+(?:[.,]\d+)*\s*(?:[\$€£¥]|dollars?|bucks?|cents?|euros?|pounds?|yens?|k|grand|m|millions?|billions?|milliards?|balles)\b
        |
        \b(?:hundred|thousand|million|billion|cent|mille|milliard)\s+(?:dollars?|bucks?|euros?|pounds?|yen|yens?)\b
        |
        \b(?:hundred\s+thousand|a\s+hundred\s+thousand)\s+(?:dollars?|bucks?|euros?|pounds?|yen|yens?)\b
    )
    """
)


def find_money_occurrences(
    words: List[Dict[str, Any]],
    clip_start: float = 0.0,
    clip_end: Optional[float] = None
) -> List[Dict[str, Any]]:
    """
    Parcourt la liste des mots d'un extrait et détecte les mentions de sommes d'argent
    ou chiffres financiers.
    Retourne la liste des occurrences horodatées (relatives au début de l'extrait).
    """
    found: List[Dict[str, Any]] = []
    end_bound = clip_end if clip_end is not None else float("inf")

    # Regex pour les mots de début de triplets parlés (ex: hundred thousand yen, ten thousand dollars)
    SPOKEN_NUMBER_STARTS = {"hundred", "thousand", "million", "billion", "one", "two", "three", "four", "five", "six", "seven", "eight", "nine", "ten", "twenty", "thirty", "fifty", "a"}

    # 1. Analyse par mot individuel (ex: "$100,000", "50k", "10M", "100€")
    for i, w in enumerate(words):
        w_start = float(w.get("start", 0.0))
        w_end = float(w.get("end", 0.0))
        if w_end < clip_start or w_start > end_bound:
            continue

        raw = w.get("word", "").strip()
        clean = raw.strip(".,!?:;\"'()[]{}-—…«»~_`^/#")

        # 1. Correspondance directe par regex (ex: $100, 50k, $1M)
        if MONEY_REGEX.search(clean):
            rel_time = max(0.0, w_start - clip_start)
            found.append({
                "word": raw,
                "clean": clean,
                "start": round(w_start, 3),
                "rel_start": round(rel_time, 3),
                "type": "exact_token"
            })
            continue

        # 2. Analyse des tokens splités par Whisper (ex: '100' suivi de ',000' -> '100,000')
        if i + 1 < len(words):
            w_next = words[i + 1]
            raw_next = w_next.get("word", "").strip()
            # Whisper token split : '100' + ',000'
            if raw_next.startswith(",") and raw_next.lstrip(",").isdigit():
                merged_num = clean + raw_next.strip(".,!?:;\"'()[]{}-—…«»~_`^/#")
                val_int = int(merged_num.replace(",", "")) if merged_num.replace(",", "").isdigit() else 0
                if val_int >= 1000:
                    rel_time = max(0.0, w_start - clip_start)
                    found.append({
                        "word": f"{raw}{raw_next}",
                        "clean": f"${merged_num}",
                        "start": round(w_start, 3),
                        "rel_start": round(rel_time, 3),
                        "type": "split_large_number"
                    })
                    continue

        # 3. Analyse des paires ou triplets consécutifs (ex: "100" + "thousand" + "dollars")
        if i + 1 < len(words):
            w_next = words[i + 1]
            raw_next = w_next.get("word", "").strip()
            clean_next = raw_next.strip(".,!?:;\"'()[]{}-—…«»~_`^/#").lower()

            # Chiffre suivi d'un mot monétaire (ex: "100" "dollars", "50" "thousand")
            num_clean = clean.replace(",", "").replace(".", "")
            if num_clean.isdigit() and clean_next in CURRENCY_WORDS:
                rel_time = max(0.0, w_start - clip_start)
                found.append({
                    "word": f"{raw} {raw_next}",
                    "clean": f"{clean} {clean_next}",
                    "start": round(w_start, 3),
                    "rel_start": round(rel_time, 3),
                    "type": "number_currency_pair"
                })
                continue

            # Triplet parlé (ex: "hundred" + "thousand" + "yen" / "dollars")
            if clean.lower() in SPOKEN_NUMBER_STARTS and i + 2 < len(words):
                w_third = words[i + 2]
                raw_third = w_third.get("word", "").strip()
                clean_third = raw_third.strip(".,!?:;\"'()[]{}-—…«»~_`^/#").lower()
                triplet_text = f"{clean.lower()} {clean_next} {clean_third}"
                if MONEY_REGEX.search(triplet_text):
                    rel_time = max(0.0, w_start - clip_start)
                    found.append({
                        "word": f"{raw} {raw_next} {raw_third}",
                        "clean": triplet_text,
                        "start": round(w_start, 3),
                        "rel_start": round(rel_time, 3),
                        "type": "spoken_money_triplet"
                    })
                    continue

    # Dédoublonnage des occurrences très proches (< 1.2s d'intervalle)
    # pour éviter qu'un même montant déclenche 2 sons coup sur coup
    merged: List[Dict[str, Any]] = []
    for occ in found:
        if not merged:
            merged.append(occ)
        else:
            prev = merged[-1]
            if occ["rel_start"] - prev["rel_start"] >= 1.2:
                merged.append(occ)

    return merged


def build_money_sfx_filter(
    money_occurrences: List[Dict[str, Any]],
    clip_duration: float,
    sfx_path: Optional[Path] = None,
    volume: float = 0.55,
    input_stream: str = "[0:a]"
) -> Optional[Tuple[str, str]]:
    """
    Génère un filtre audio FFmpeg mixant le son du Cha-Ching par-dessus la voix existante
    sans couper ni réduire la voix des intervenants.
    Retourne (filter_string, output_label) ou None si aucune occurrence.
    """
    if not money_occurrences:
        return None

    actual_sfx = sfx_path or DEFAULT_CHA_CHING_PATH
    if not actual_sfx.exists():
        return None

    escaped_sfx = str(actual_sfx.resolve()).replace("\\", "/").replace(":", r"\:")
    n = len(money_occurrences)

    sfx_parts: List[str] = []
    delayed_labels: List[str] = []

    for i, occ in enumerate(money_occurrences):
        ms = max(0, int(round(occ["rel_start"] * 1000)))
        sfx_parts.append(
            f"amovie='{escaped_sfx}',volume={volume:.2f},adelay=delays={ms}|{ms}[msfx{i}]"
        )
        delayed_labels.append(f"[msfx{i}]")

    if n == 1:
        sfx_mix = sfx_parts[0].replace("[msfx0]", "[a_money]")
    else:
        all_delayed = "".join(delayed_labels)
        sfx_mix = ";".join(sfx_parts) + f";{all_delayed}amix=inputs={n}:dropout_transition=0:normalize=0[a_money]"

    # Mixage final du SFX avec la piste audio principale sans couper la parole
    final_filter = (
        f"{sfx_mix};"
        f"{input_stream}[a_money]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[a_enhanced]"
    )

    return final_filter, "[a_enhanced]"
