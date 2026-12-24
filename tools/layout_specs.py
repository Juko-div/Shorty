"""
Module de gestion et de validation des spécifications de formats et invariants vidéo.
Charge et applique les règles définies dans formats_spec.json pour garantir
la cohérence de chaque format (full, smart, card, blur, split, native_vertical).
"""

import json
from pathlib import Path
from tools.engine.windows import WINDOWS
from typing import Dict, Any, Optional, Tuple, List

FORMATS_SPEC_FILE = Path(__file__).parent.parent / "formats_spec.json"

_CACHED_FORMATS_SPEC: Optional[Dict[str, Any]] = None

def load_formats_spec(force_reload: bool = False) -> Dict[str, Any]:
    """Charge le fichier JSON des spécifications de formats avec cache mémoire."""
    global _CACHED_FORMATS_SPEC
    if _CACHED_FORMATS_SPEC is not None and not force_reload:
        return _CACHED_FORMATS_SPEC

    if not FORMATS_SPEC_FILE.exists():
        raise FileNotFoundError(f"Fichier de spécifications des formats introuvable : {FORMATS_SPEC_FILE}")

    with open(FORMATS_SPEC_FILE, "r", encoding="utf-8") as f:
        data = json.load(f)
    for name, window in WINDOWS.items():
        data["formats"][name] = {"id": name, "name": name, "description": window.help, "capabilities": {}, "rules": {}}

    _CACHED_FORMATS_SPEC = data
    return data

def resolve_format_id(mode: str) -> str:
    """Résout l'identifiant standard d'un format à partir de son nom ou alias."""
    m_lower = (mode or "full").strip().lower()
    spec = load_formats_spec()
    formats = spec.get("formats", {})

    # 1. Correspondance exacte par clé
    if m_lower in formats:
        return m_lower

    # 2. Recherche par alias
    for f_id, f_data in formats.items():
        aliases = [a.lower() for a in f_data.get("aliases", [])]
        if m_lower in aliases:
            return f_id

    # Fallback standard
    return "full"

def get_format_spec(mode: str) -> Dict[str, Any]:
    """Retourne la spécification complète d'un format donné."""
    f_id = resolve_format_id(mode)
    spec = load_formats_spec()
    return spec.get("formats", {}).get(f_id, {})

def get_all_formats() -> Dict[str, Dict[str, Any]]:
    """Retourne l'ensemble des formats enregistrés dans formats_spec.json."""
    spec = load_formats_spec()
    return spec.get("formats", {})

def get_elements_spec() -> Dict[str, Any]:
    """Retourne les invariants des éléments vidéo (titres, sous-titres, watermark, audio)."""
    spec = load_formats_spec()
    return spec.get("elements", {})

def validate_and_sanitize_layout_options(
    mode: str,
    duo_mode: str = "split",
    enable_title: bool = True,
    title_duration: Optional[float] = None
) -> Tuple[str, str, bool, Optional[float], List[str]]:
    """
    Vérifie les combinaisons de paramètres selon la matrice d'incompatibilité de formats_spec.json.
    Retourne : (mode_assaini, duo_mode_assaini, enable_title_assaini, title_duration_assaini, alertes)
    """
    f_id = resolve_format_id(mode)
    fmt = get_format_spec(f_id)
    caps = fmt.get("capabilities", {})
    rules = fmt.get("rules", {})
    warnings = []

    clean_duo = duo_mode.lower() if duo_mode else "speaker"

    # Invariant 1 : Compatibilité Duo Mode & Split Screen
    allowed_duo_modes = caps.get("supported_duo_modes", ["speaker"])
    if clean_duo not in allowed_duo_modes:
        default_duo = caps.get("default_duo_mode", "speaker")
        warnings.append(
            f"Format '{f_id}' : duo_mode='{clean_duo}' non supporté "
            f"(autorisés : {allowed_duo_modes}). Ajusté automatiquement sur '{default_duo}'."
        )
        clean_duo = default_duo

    # Invariant 2 : Titre et bandeau selon le mode
    clean_enable_title = enable_title
    clean_title_duration = title_duration

    title_rules = rules.get("title", {})
    title_allowed = title_rules.get("allowed", True)
    perm_allowed = title_rules.get("permanent_banner_allowed", True)

    if clean_enable_title and not title_allowed:
        clean_enable_title = False
        clean_title_duration = None
        warnings.append(
            f"Format '{f_id}' : titre interdit (bandes noires strictement vierges). "
            f"Titre désactivé automatiquement (utilisez --mode crop_card_title pour la version avec titre)."
        )
    elif clean_enable_title and not perm_allowed:
        if clean_title_duration is not None and clean_title_duration <= 0:
            # Durée <= 0 spécifiée explicitement : titre permanent autorisé sans bandeau opaque
            clean_title_duration = None
        elif clean_title_duration is None:
            max_dur = title_rules.get("max_duration_seconds", 3.0)
            clean_title_duration = max_dur
            warnings.append(
                f"Format '{f_id}' : titre permanent interdit (masquerait les visages). "
                f"Durée temporaire de {clean_title_duration}s appliquée automatiquement."
            )

    return f_id, clean_duo, clean_enable_title, clean_title_duration, warnings
