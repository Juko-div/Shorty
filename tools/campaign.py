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

from config import DEFAULT_CAPTIONS
from tools.edit_plan import CARD_TITLE_MODES

CAMPAIGNS_DIR = Path("campaigns")
ASSETS_CAMPAIGNS_DIR = Path("assets/campaigns")
FRAMING_FOCUS_CHOICES = ("auto", "scene")
ADAPTIVE_FRAMING_MODES = {"full", "smart", "card", "crop_card_title"}

def get_campaign_path(campaign_identifier: str) -> Optional[Path]:
    """Résout le chemin d'un fichier de campagne JSON."""
    p = Path(campaign_identifier)
    if p.exists() and p.is_file():
        return p
    
    for folder in (p, CAMPAIGNS_DIR / campaign_identifier):
        if (folder / "profile.json").is_file():
            return folder / "profile.json"

    cand = CAMPAIGNS_DIR / f"{campaign_identifier}.json"
    if cand.exists():
        return cand
    
    cand_raw = CAMPAIGNS_DIR / campaign_identifier
    if cand_raw.exists() and cand_raw.is_file():
        return cand_raw

    # Recherche partielle
    matches = list(CAMPAIGNS_DIR.glob(f"*{campaign_identifier}*.json"))
    if len(matches) > 1:
        raise ValueError(f"Profil de campagne ambigu : {campaign_identifier}")
    if matches:
        return matches[0]

    return None

def campaign_sources(profile):
    """Resolve a new lot's local paths relative to the original profile."""
    path = Path(profile["_file_path"])
    inputs = profile.get("inputs", [])
    urls = profile.get("source_urls", [])
    if any(not isinstance(items, list) or any(not isinstance(item, str) or not item.strip() for item in items)
           for items in (inputs, urls)):
        raise ValueError("inputs et source_urls doivent contenir des listes de chemins ou de liens.")
    sources = [str((path.parent / item).resolve()) for item in inputs] + urls
    if not sources and path.name == "profile.json":
        root = path.parent / "input"
        extensions = {".mp4", ".mov", ".mkv", ".webm", ".avi", ".m4v", ".ts"}
        sources = [str(item.resolve()) for item in sorted(root.rglob("*"))
                   if item.is_file() and item.suffix.lower() in extensions
                   and not any(part.startswith(".") for part in item.relative_to(root).parts)]
    return sources


def load_campaign_profile(campaign_identifier: str) -> Optional[Dict[str, Any]]:
    """Charge un profil de campagne JSON."""
    c_path = get_campaign_path(campaign_identifier)
    if not c_path:
        raise FileNotFoundError(f"Profil de campagne introuvable : {campaign_identifier}")
    with c_path.open(encoding="utf-8-sig") as stream:
        data = json.load(stream)
    if not isinstance(data, dict) or not data.get("name"):
        raise ValueError(f"Profil de campagne invalide : {c_path}")
    if data.get("framing_focus", "auto") not in FRAMING_FOCUS_CHOICES:
        raise ValueError(f"{c_path}: framing_focus attend auto ou scene")
    from tools.engine import caption_styles

    if data.get("sub_template") and data["sub_template"] not in (*caption_styles.names(), "none"):
        raise ValueError(f"{c_path}: aucun style de sous-titres ne s'appelle « {data['sub_template']} ». Styles : {', '.join(caption_styles.names())}, none")
    data["_file_path"] = str(c_path.resolve())
    return data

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


def resolve_framing_focus(args: Any, campaign_data: Optional[Dict[str, Any]]) -> Optional[str]:
    focus = getattr(args, "framing_focus", None) or (campaign_data or {}).get("framing_focus")
    return focus if focus != "auto" else None


TITLE_STYLES = {"none": "pas de titre", "hook": "un titre au-dessus des sous-titres", "pov": "un titre seul au début, puis les sous-titres"}
POV_SECONDS = 5.0


def title_style(args, campaign, mode):
    """Pas de titre sans demande : celle de la commande d'abord, puis celle de la campagne. Un format avec bandeau en a toujours un."""
    asked = getattr(args, "title_style", None)
    if getattr(args, "no_title", False):
        return "none"
    if asked:
        return asked
    if getattr(args, "title", None) or getattr(args, "title_duration", None) is not None:
        return campaign.get("title_style") or "hook"
    if campaign.get("no_title"):
        return "none"
    if campaign.get("title_style"):
        return campaign["title_style"]
    # Un profil écrit avant ce réglage garde son titre s'il en parlait.
    wanted = campaign.get("no_title") is False or campaign.get("title_duration") is not None or campaign.get("title_font")
    return "hook" if wanted or str(mode).lower() in CARD_TITLE_MODES else "none"


def apply_campaign_and_layout_defaults(
    args: Any,
    campaign_data: Optional[Dict[str, Any]],
    is_vertical: bool = False,
    is_json: bool = False,
) -> Dict[str, Any]:
    """
    Fusionne les options de campagne avec les arguments CLI (les flags CLI explicites prévalent)
    et valide/assainit les paramètres de format selon formats_spec.json.
    """
    from tools.layout_specs import validate_and_sanitize_layout_options

    explicit_duo = getattr(args, "duo_mode", None)
    args.sub_template = getattr(args, "sub_template", None) or (campaign_data or {}).get("sub_template") or DEFAULT_CAPTIONS
    if campaign_data:
        if not is_json:
            print(f"\n📢 [Shorty Campaign] Profil appliqué : {campaign_data.get('name', getattr(args, 'campaign', ''))}")
        if getattr(args, "duo_mode", None) is None and "duo_mode" in campaign_data:
            args.duo_mode = campaign_data["duo_mode"]
        if campaign_data.get("bleep"):
            args.bleep = True
        if campaign_data.get("bleep_sound") and getattr(args, "bleep_sound", "duck") in (None, "duck"):
            args.bleep_sound = campaign_data.get("bleep_sound")
        for key in ("intro", "intro_sound", "text_sfx"):
            if getattr(args, key, None) is None and key in campaign_data:
                setattr(args, key, campaign_data[key])
        if campaign_data.get("money_sfx"):
            args.money_sfx = True
        if campaign_data.get("initial_prompt") and not getattr(args, "prompt", None):
            args.prompt = campaign_data.get("initial_prompt")
        if campaign_data.get("genre") and getattr(args, "genre", "auto") in (None, "auto"):
            args.genre = campaign_data.get("genre")

    if getattr(args, "mode", None) is None:
        args.mode = campaign_data.get("default_mode", "full") if campaign_data else "full"
    elif args.mode == "1:1":
        args.mode = "square"

    if is_vertical and args.mode == "smart":
        args.mode = "full"

    style = title_style(args, campaign_data or {}, args.mode)
    if style not in TITLE_STYLES:
        raise ValueError(f"title_style attend {', '.join(TITLE_STYLES)}")
    args.no_title = style == "none"
    t_dur = getattr(args, "title_duration", None)
    if t_dur is None and campaign_data:
        t_dur = campaign_data.get("title_duration")
    if t_dur is None and style == "pov":
        t_dur = POV_SECONDS

    fmt_mode, fmt_duo, fmt_enable_title, args.title_duration, fmt_warnings = validate_and_sanitize_layout_options(
        mode=args.mode,
        duo_mode=getattr(args, "duo_mode", "speaker"),
        enable_title=not getattr(args, "no_title", False),
        title_duration=t_dur,
    )
    if not is_json:
        for w in fmt_warnings:
            print(f"⚠️ [Shorty Formats] {w}")
    framing_focus = resolve_framing_focus(args, campaign_data)
    if fmt_mode not in ADAPTIVE_FRAMING_MODES or (
        framing_focus == "scene" and getattr(args, "framing_focus", None) is None
        and explicit_duo in ("split", "smart") and fmt_duo == "split"
    ):
        framing_focus = None

    args.mode = fmt_mode
    args.duo_mode = fmt_duo
    if not fmt_enable_title:
        args.no_title = True

    watermark_path = getattr(args, "watermark", None)
    watermark_config = None
    if campaign_data and campaign_data.get("watermark"):
        wm_info = campaign_data["watermark"]
        if isinstance(wm_info, dict):
            watermark_path = watermark_path or wm_info.get("file")
            watermark_config = wm_info
        elif isinstance(wm_info, str):
            watermark_path = watermark_path or wm_info

    end_cta = getattr(args, "end_cta", None)
    if end_cta is None and campaign_data:
        end_cta = campaign_data.get("end_cta")

    guest_name = getattr(args, "guest_name", None)
    if guest_name is None and campaign_data:
        guest_name = campaign_data.get("guest_name")

    permanent_title_modes = {
        "tri-zone", "smart", "1:1", "square", "square_blur", "square_black", "square_blackbars",
        "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
    }
    resolved_title_duration = None if args.mode.lower() in permanent_title_modes else args.title_duration
    caption_policy = getattr(args, "source_captions", None) or (campaign_data or {}).get("source_captions", "complement")
    if caption_policy not in {"preserve", "complement"}:
        raise ValueError("source_captions attend preserve ou complement")

    return {
        "mode": args.mode,
        "duo_mode": args.duo_mode,
        "framing_focus": framing_focus,
        "enable_title": fmt_enable_title,
        "title_duration": resolved_title_duration,
        "title_alone": style == "pov" and bool(resolved_title_duration),
        "source_caption_policy": caption_policy,
        "watermark_path": watermark_path,
        "watermark_config": watermark_config,
        "end_cta": end_cta,
        "guest_name": guest_name,
        "exposure": getattr(args, "exposure", None) if getattr(args, "exposure", None) is not None else (campaign_data.get("exposure") if campaign_data else None),
        "sharpen": getattr(args, "sharpen", False) or (campaign_data.get("sharpen", False) if campaign_data else False),
        "video_filter": getattr(args, "video_filter", None) or (campaign_data.get("video_filter") if campaign_data else None),
        "title_font": getattr(args, "title_font", None) or (campaign_data.get("title_font") if campaign_data else None),
        "square_bg": getattr(args, "square_bg", None) or (campaign_data.get("square_bg") if campaign_data else "blur") or "blur",
    }
