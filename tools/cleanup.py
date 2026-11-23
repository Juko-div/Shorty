"""
Module de nettoyage et gestion des fichiers temporaires pour Shorty AI.
Détecte les changements de vidéo et purge automatiquement les fichiers temporaires
(images de titres, fichiers ASS, WAV intermédiaires, previews) pour garder l'espace disque propre.
"""

import os
import sys
from pathlib import Path
from typing import Optional, Tuple

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8")
        sys.stderr.reconfigure(encoding="utf-8")
    except Exception:
        pass

from config import DEFAULT_TEMP_DIR

MARKER_FILE = DEFAULT_TEMP_DIR / ".current_video"

def get_last_processed_video() -> Optional[str]:
    """Retourne le nom (stem) de la dernière vidéo traitée."""
    if MARKER_FILE.exists():
        try:
            return MARKER_FILE.read_text(encoding="utf-8").strip()
        except Exception:
            return None
    return None

def set_current_video(video_stem: str) -> None:
    """Enregistre la vidéo actuellement en cours de traitement."""
    try:
        DEFAULT_TEMP_DIR.mkdir(parents=True, exist_ok=True)
        MARKER_FILE.write_text(video_stem.strip(), encoding="utf-8")
    except Exception:
        pass

def cleanup_temp_files(
    current_video_stem: Optional[str] = None,
    force_all: bool = False,
    keep_transcripts: bool = True,
    verbose: bool = False
) -> Tuple[int, float]:
    """
    Nettoie les fichiers temporaires dans temp/.
    """
    if not DEFAULT_TEMP_DIR.exists():
        return 0, 0.0

    count = 0
    total_bytes = 0

    INTERMEDIATE_PATTERNS = [
        "title_*.png",
        "sub_*.ass",
        "*.wav",
        "*.aac",
        "preview_*.mp4",
        "preview_*.png",
        "preview_*.jpg",
        "temp_*.mp4",
        "base_*.mp4",
        "rounded_mask_*.png",
        "*.part.mp4",
    ]

    for pattern in INTERMEDIATE_PATTERNS:
        for f in DEFAULT_TEMP_DIR.glob(pattern):
            try:
                size = f.stat().st_size
                f.unlink(missing_ok=True)
                count += 1
                total_bytes += size
            except Exception:
                pass

    if force_all:
        for f in DEFAULT_TEMP_DIR.iterdir():
            if f.name == ".current_video":
                continue
            if keep_transcripts and f.name.endswith("_transcript.json"):
                continue
            try:
                if f.is_file():
                    size = f.stat().st_size
                    f.unlink(missing_ok=True)
                    count += 1
                    total_bytes += size
            except Exception:
                pass

    total_mb = total_bytes / (1024 * 1024)
    if verbose and count > 0:
        msg = f"[Shorty Cleaner] Purge : {count} fichiers temporaires nettoyes ({total_mb:.1f} Mo liberes)."
        try:
            print(msg)
        except Exception:
            pass

    return count, total_mb

def check_and_clean_on_video_switch(new_video_stem: str, verbose: bool = True) -> None:
    """
    Vérifie si la vidéo demandée diffère de la précédente.
    Si oui, déclenche un nettoyage automatique des résidus de la précédente.
    """
    last_stem = get_last_processed_video()
    new_stem_clean = new_video_stem.strip()

    if last_stem and last_stem.lower() != new_stem_clean.lower():
        if verbose:
            msg1 = f"\n[Shorty Cleaner] Changement de video detecte : '{last_stem}' -> '{new_stem_clean}'"
            msg2 = "[Shorty Cleaner] Purge automatique des fichiers temporaires de la session precedente..."
            try:
                print(msg1)
                print(msg2)
            except Exception:
                pass
        cleanup_temp_files(current_video_stem=new_stem_clean, force_all=False, keep_transcripts=True, verbose=verbose)

    set_current_video(new_stem_clean)
