"""Shared machine-readable editorial settings for planners and renderers."""

import json
from pathlib import Path

STYLE_PATH = Path(__file__).resolve().parents[1] / "styles" / "editorial.json"
_STYLE_CACHE: dict | None = None
_STYLE_MTIME: float | None = None


def load_editorial_style(force_reload: bool = False) -> dict:
    """Charge et met en cache la charte éditoriale (rechargée si le fichier change sur disque)."""
    global _STYLE_CACHE, _STYLE_MTIME
    try:
        mtime = STYLE_PATH.stat().st_mtime
    except OSError:
        mtime = None
    if force_reload or _STYLE_CACHE is None or mtime != _STYLE_MTIME:
        _STYLE_CACHE = json.loads(STYLE_PATH.read_text(encoding="utf-8"))
        _STYLE_MTIME = mtime
    return _STYLE_CACHE


def build_editorial_prompt():
    return (
        "Tu es shorty-editorial-director. Produis uniquement un plan JSON {scenes: [...]} "
        "depuis les mots Whisper, timestamps relatifs au clip. Conserve tous les mots et "
        "leurs attaques acoustiques, sans invention. Chaque scène possède type/start/end. "
        "zigzag: amorce=[{text,start,end}], hero={text,start,end,font,color,animation}, "
        "resolution={font,color,animation,words:[{text,start,end}]}. narrative_flow: "
        "words=[{text,start,end,font,animation}]. Un héros significatif unique et au plus "
        "deux mots par amorce/résolution. Utilise roboto pour le corps (word-by-word) et l'amorce/résolution, "
        "roboto_stretch (tracking -7%) pour les grands accents héros de climax, "
        "relationship avec blend_mode=difference pour les chutes. "
        "Pas de mot avant sa prononciation. Une clôture locale satisfaisante suffit, "
        "sans résoudre tout le sujet ni rallonger le clip. Respecte cette charte commune :\n"
        + json.dumps(load_editorial_style(), ensure_ascii=False)
    )
