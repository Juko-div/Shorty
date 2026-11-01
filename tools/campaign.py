"""
Module de gestion des Campagnes de Clipping (Whop Content Rewards, sponsors, marques).
Permet de charger les profils de campagne, synchroniser les briefs depuis Notion,
et appliquer automatiquement les règles de validation (durée, hashtags, watermark, CTA).
"""

import os
import json
import random
from pathlib import Path
from typing import Optional, Dict, Any, List

CAMPAIGNS_DIR = Path("campaigns")
ASSETS_CAMPAIGNS_DIR = Path("assets/campaigns")

def get_campaign_path(campaign_identifier: str) -> Optional[Path]:
    """Résout le chemin d'un fichier de campagne JSON."""
    p = Path(campaign_identifier)
    if p.exists() and p.is_file():
        return p
    
    cand = CAMPAIGNS_DIR / f"{campaign_identifier}.json"
    if cand.exists():
        return cand
    
    cand_raw = CAMPAIGNS_DIR / campaign_identifier
    if cand_raw.exists() and cand_raw.is_file():
        return cand_raw

    # Recherche partielle
    matches = list(CAMPAIGNS_DIR.glob(f"*{campaign_identifier}*.json"))
    if matches:
        return matches[0]

    return None

def load_campaign_profile(campaign_identifier: str) -> Optional[Dict[str, Any]]:
    """Charge un profil de campagne JSON."""
    c_path = get_campaign_path(campaign_identifier)
    if not c_path:
        return None
    try:
        with open(c_path, "r", encoding="utf-8") as f:
            data = json.load(f)
            data["_file_path"] = str(c_path.resolve())
            return data
    except Exception as e:
        print(f"[Shorty Campaign] ⚠️ Erreur lors de la lecture de la campagne : {e}")
        return None

def format_campaign_caption(
    campaign_data: Dict[str, Any],
    hook_title: str,
    custom_caption_hook: Optional[str] = None
) -> str:
    """
    Formate la légende TikTok/Reels selon les règles exactes du brief Whop.
    Alterne les lignes de redirection pour éviter les posts dupliqués.
    """
    hook_line = custom_caption_hook or hook_title.upper()
    lines = campaign_data.get("caption_lines", [])
    selected_line = random.choice(lines) if lines else "Watch the full episode on YouTube"

    hashtags = " ".join(campaign_data.get("hashtags", []))
    mentions = " ".join(campaign_data.get("mentions", []))

    fmt = campaign_data.get("caption_format")
    if fmt:
        caption = fmt.format(
            hook_line=hook_line,
            random_caption_line=selected_line,
            hashtags=hashtags,
            mentions=mentions
        )
    else:
        parts = [hook_line, selected_line]
        tags = f"{mentions} {hashtags}".strip()
        if tags:
            parts.append(tags)
        caption = "\n\n".join(parts)

    return caption.strip()
