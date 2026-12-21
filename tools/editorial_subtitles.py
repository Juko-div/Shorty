"""
Shorty AI - Moteur de Sous-titres Éditoriaux & Direction Typographique Dynamique.
Implémente la composition asymétrique Zig-Zag (Amorce, Climax Héroïque, Résolution),
le flux narratif mot-à-mot centré, le rendu vectoriel FreeType haute fidélité,
la glissade latérale et le clignotement néon, sans zoom ni rebond.
"""

import os
import json
import math
import time
import threading
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
import numpy as np
from PIL import Image, ImageDraw, ImageFont, ImageFilter
from tools.ffmpeg import get_ffmpeg_exe

# Chemins des polices officielles
# Liste des mots de liaison / stop words bannis du rôle de Mot Héros
STOP_WORDS_HERO = {
    "so", "and", "the", "a", "an", "to", "of", "in", "it", "is", "was",
    "that", "this", "these", "those", "for", "with", "as", "at", "by",
    "from", "on", "or", "but", "not", "what", "all", "were", "we", "you",
    "your", "my", "our", "their", "they", "he", "she", "his", "her", "him"
}

def is_valid_hero_word(word: str) -> bool:
    """Vérifie qu'un mot est sémantiquement fort et éligible comme Héros (exclut 'So', 'and', etc.)."""
    clean = word.strip().strip("><.,!?:;\"'—-").lower()
    if clean in STOP_WORDS_HERO or len(clean) < 3:
        return False
    return True
FONT_STIX_REGULAR = "assets/fonts/Roboto-Bold.ttf"
FONT_STIX_MEDIUM = "assets/fonts/Roboto-Bold.ttf"
FONT_STIX_BOLD = "assets/fonts/Roboto-Bold.ttf"
FONT_STIX_ITALIC = "assets/fonts/Roboto-Bold.ttf"

FONT_TIMES_REGULAR = FONT_STIX_REGULAR                      # Redirection officielle vers Roboto-Bold
FONT_TIMES_BD = FONT_STIX_BOLD
FONT_RELATIONSHIP = "assets/fonts/RelationshipOfMelodrame.ttf"
FONT_HELVETICA_BOLD = "assets/fonts/Helvetica-Bold.ttf"
FONT_INTER_BOLD = "assets/fonts/Roboto-Bold.ttf"            # Redirection vers Roboto-Bold
FONT_ROBOTO_BOLD = "assets/fonts/Roboto-Bold.ttf"           # Police Héros Climax interne & Amorces
FONT_SF_PRO_BOLD = "assets/fonts/SF-Pro-Display-Bold.otf"   # Police « word by word » (narrative_flow)
FONT_DUBELLAY = "assets/fonts/dubellay.ttf"                 # Du Bellay pour les annotations percutantes
FONT_CAVEAT_BD = "assets/fonts/dubellay.ttf"                # Caveat redirigé vers Du Bellay
FONT_PLAYFAIR = "assets/fonts/PlayfairDisplay.ttf"

# Alias officiel pour amorces et résolutions sobres
FONT_TIMES = FONT_ROBOTO_BOLD

# Palette de couleurs officielles
COLOR_WHITE = (255, 255, 255, 255)          # Blanc pur #ffffff
from tools.editorial_style import load_editorial_style, build_editorial_prompt

EDITORIAL_STYLE = load_editorial_style()
COLOR_ACCENT = tuple(EDITORIAL_STYLE["palette"]["crimson_accent"]["rgba"])
COLOR_CRIMSON = COLOR_ACCENT  # Legacy import alias; current color comes from the guide.
COLOR_CORAL_GOLD = (255, 255, 255, 255)       # Blanc pur (pas de jaune)

# Dimensions et paramètres typographiques
SIZE_TIMES = EDITORIAL_STYLE["typography"]["amorce"]["size"]
SIZE_HELV_HERO = EDITORIAL_STYLE["typography"]["hero_keywords"]["hook_hero"]["size"]
SIZE_TIMES_HERO = 180
SIZE_RELAT_HERO = 185
SIZE_RELAT_EMPHASIS = EDITORIAL_STYLE["typography"]["phrase_ender_emphasis"]["size"]
SIZE_CAVEAT = EDITORIAL_STYLE["typography"]["handwritten_resolution"]["size"]
SIZE_INTER_MID = EDITORIAL_STYLE["typography"]["narrative_flow"]["size"]  # Legacy constant name
SIZE_INTER_PUNCH = EDITORIAL_STYLE["typography"]["hero_keywords"]["climax_hero"]["size"]

STRETCH_Y_INTER = EDITORIAL_STYLE["typography"]["hero_keywords"]["climax_hero"]["stretch_y"]
TRACKING_INTER = 0       # Espacement naturel pour les amorces et résolutions
TRACKING_HELV = EDITORIAL_STYLE["typography"]["hero_keywords"]["hook_hero"].get("tracking", -8)       # Charte officielle du hook resserré
TRACKING_MID = -2        # Tracking aéré pour Inter narratif (zéro collision)
TRACKING_STIX = 0        # Alias naturel pour amorces/résolutions
TRACKING_ROBOTO_CLIMAX = EDITORIAL_STYLE["typography"]["hero_keywords"]["climax_hero"].get("tracking_em", -0.07)  # -7% sur Roboto Climax


def roboto_tracking(size: float) -> float:
    """Tracking Roboto Climax = -7 % de la taille de police."""
    return size * TRACKING_ROBOTO_CLIMAX

# Schéma stroboscopique clignotement néon
FLICKER_PATTERN = [True, False, True, True, False, True, True, True]


def spring_pop(prog: float) -> float:
    """Courbe élastique CapCut : départ 0.85x -> pic 1.08x -> stabilisation 1.00x sur ~0.16s."""
    prog = max(0.0, min(1.0, prog))
    if prog < 0.6:
        p = prog / 0.6
        return 0.85 + 0.23 * (1.0 - (1.0 - p) ** 2)
    else:
        p = (prog - 0.6) / 0.4
        return 1.08 - 0.08 * math.sin(p * math.pi / 2)


def sf_tracking(size: float) -> float:
    """Tracking SF Pro = -5 % de la taille de police (word by word / sf_pro_stretch)."""
    return -0.05 * size


def narrative_tracking(size: float) -> float:
    """Tracking du flux narratif piloté par la charte éditoriale."""
    return size * EDITORIAL_STYLE["typography"]["narrative_flow"].get("tracking_em", -0.05)


def ease_out(t: float) -> float:
    """Décélération cubique douce pour glissades fluides."""
    t = max(0.0, min(1.0, t))
    return 1.0 - (1.0 - t) ** 3


class EditorialSubtitleRenderer:
    """
    Moteur de rendu vectoriel et spatial pour les sous-titres éditoriaux Shorty AI.
    """

    def __init__(self, width: int = 1080, height: int = 1920, fps: int = 24, layout_mode: str = "card"):
        self.width = width
        self.height = height
        self.fps = fps
        self.layout_mode = (layout_mode or "card").lower()
        self.is_card = self.layout_mode in [
            "card", "crop_card_1to1", "rounded", "rounded_corners", "card_1to1", "rounded_card_1to1",
            "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"
        ]
        self.font_cache: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}
        self.ffmpeg_exe = get_ffmpeg_exe()

    def get_font(self, font_path: str, size: float) -> ImageFont.FreeTypeFont:
        """Récupère une police FreeType vectorielle avec cache et repli sécurisé si une police locale manque."""
        size_int = max(8, int(round(size)))
        key = (font_path, size_int)
        if key not in self.font_cache:
            root_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            candidates = [
                font_path,
                os.path.join(root_dir, font_path),
            ]
            # Repli uniquement si la police locale demandée n'existe pas sur cette machine
            lower_p = str(font_path).lower()
            if any(k in lower_p for k in ("melodrame", "dubellay", "caveat", "yellowtail")):
                fallback_names = ["Caveat-Bold.ttf", "InstrumentSerif-Italic.ttf", "PlayfairDisplay.ttf", "Inter-Bold.ttf"]
            elif any(k in lower_p for k in ("stix", "serif", "belgiano", "times", "playfair")):
                fallback_names = ["PlayfairDisplay.ttf", "InstrumentSerif-Regular.ttf", "times.ttf", "Inter-Bold.ttf"]
            else:
                fallback_names = ["Inter-Bold.ttf", "Helvetica-Bold.ttf", "GoogleSans-Bold.ttf", "Montserrat-ExtraBold.ttf"]
            for fb in fallback_names:
                candidates.append(os.path.join(root_dir, "assets", "fonts", fb))

            loaded = None
            for cand in candidates:
                if cand and os.path.exists(cand):
                    try:
                        loaded = ImageFont.truetype(cand, size_int)
                        break
                    except OSError:
                        continue
            if loaded is None:
                loaded = ImageFont.load_default()
            self.font_cache[key] = loaded
        return self.font_cache[key]

    def measure_text_width(self, font: ImageFont.FreeTypeFont, text: str, letter_spacing: float = 0) -> int:
        """Mesure la largeur exacte d'une chaîne de texte en pixels avec espacement."""
        if not text:
            return 0
        if letter_spacing == 0:
            bbox = font.getbbox(text)
            return bbox[2] - bbox[0]
        total = 0.0
        for char in text:
            # Advance includes spaces and side bearings; ink width does not.
            char_w = font.getlength(char)
            total += char_w + letter_spacing
        return int(math.ceil(total - letter_spacing))

    def draw_text_spaced(self, draw: ImageDraw.ImageDraw, pos: Tuple[int, int], text: str,
                          font: ImageFont.FreeTypeFont, fill: Any, letter_spacing: float = 0,
                         stroke_width: int = 0, stroke_fill: Any = None):
        """Dessine du texte avec un tracking (espacement inter-lettres) et stroke_width précis."""
        x, y = pos
        s_fill = stroke_fill if stroke_fill is not None else fill
        if letter_spacing == 0:
            if stroke_width > 0:
                draw.text((x, y), text, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=s_fill)
            else:
                draw.text((x, y), text, font=font, fill=fill)
            return
        for char in text:
            if stroke_width > 0:
                draw.text((x, y), char, font=font, fill=fill, stroke_width=stroke_width, stroke_fill=s_fill)
            else:
                draw.text((x, y), char, font=font, fill=fill)
            char_w = font.getlength(char)
            x += char_w + letter_spacing

    def render_elements(self, elements: List[Tuple], shadow_blur: int = 8, shadow_alpha: float = 0.85) -> Tuple[Image.Image, Optional[Image.Image]]:
        """
        Rend une liste d'éléments vectoriels sur :
        1. un calque transparent RGBA (normal)
        2. un masque RGB noir et blanc (diff_mask) si un élément est en mode 'difference'.
        Éléments : (x, y, text, font_path, base_size, fill, letter_spacing, has_shadow, stretch_y, scale_pop, blend_mode, stroke_width)
        """
        img = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        shadow_mask = Image.new("L", (self.width, self.height), 0)
        s_draw = ImageDraw.Draw(shadow_mask)

        off_x, off_y = 2, 5
        has_any_shadow = False

        text_layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        t_draw = ImageDraw.Draw(text_layer)

        diff_mask = None
        d_draw = None

        for item in elements:
            ex, ey, etxt, font_path, base_size, efill, espacing, has_shadow = item[:8]
            stretch_y = item[8] if len(item) > 8 else 1.0
            scale_pop = item[9] if len(item) > 9 else 1.0
            blend_mode = item[10] if len(item) > 10 else "normal"
            stroke_width = item[11] if len(item) > 11 else 0

            effective_size = base_size * scale_pop

            if blend_mode == "difference":
                if diff_mask is None:
                    diff_mask = Image.new("RGB", (self.width, self.height), (0, 0, 0))
                    d_draw = ImageDraw.Draw(diff_mask)
                v_font = self.get_font(font_path, effective_size)
                eff_spacing = espacing * scale_pop
                self.draw_text_spaced(d_draw, (ex, ey), etxt, v_font, (255, 255, 255), eff_spacing, stroke_width=stroke_width)
                continue

            if stretch_y == 1.0:
                v_font = self.get_font(font_path, effective_size)
                eff_spacing = espacing * scale_pop

                w_orig = self.measure_text_width(self.get_font(font_path, base_size), etxt, espacing)
                w_new = self.measure_text_width(v_font, etxt, eff_spacing)
                dx = (w_new - w_orig) // 2

                pos_x = ex - dx
                pos_y = ey

                if has_shadow:
                    has_any_shadow = True
                    self.draw_text_spaced(s_draw, (pos_x + off_x, pos_y + off_y), etxt, v_font, 255, eff_spacing, stroke_width=stroke_width)
                    self.draw_text_spaced(s_draw, (pos_x, pos_y + 2), etxt, v_font, 180, eff_spacing, stroke_width=stroke_width)

                self.draw_text_spaced(t_draw, (pos_x, pos_y), etxt, v_font, efill, eff_spacing, stroke_width=stroke_width)

            else:
                # Étirement vertical vectoriel (posture condensed / tall)
                v_font_tall = self.get_font(font_path, effective_size * stretch_y)
                eff_spacing = espacing * scale_pop

                w_tall = self.measure_text_width(v_font_tall, etxt, eff_spacing)
                bbox = v_font_tall.getbbox(etxt)
                h_tall = bbox[3] - bbox[1] + 20

                buf = Image.new("RGBA", (w_tall + 20, h_tall + 20), (0, 0, 0, 0))
                b_draw = ImageDraw.Draw(buf)
                self.draw_text_spaced(b_draw, (10, 10 - bbox[1]), etxt, v_font_tall, efill, eff_spacing, stroke_width=stroke_width)

                v_font_natural = self.get_font(font_path, effective_size)
                target_w = self.measure_text_width(v_font_natural, etxt, eff_spacing)

                buf_condensed = buf.resize((target_w + 20, h_tall + 20), Image.Resampling.BILINEAR)

                pos_x = ex - 10
                pos_y = ey - 10
                text_layer.alpha_composite(buf_condensed, (pos_x, pos_y))

                if has_shadow:
                    has_any_shadow = True
                    s_buf = Image.new("L", (w_tall + 20, h_tall + 20), 0)
                    s_b_draw = ImageDraw.Draw(s_buf)
                    self.draw_text_spaced(s_b_draw, (10, 10 - bbox[1]), etxt, v_font_tall, 255, eff_spacing, stroke_width=stroke_width)
                    s_buf_condensed = s_buf.resize((target_w + 20, h_tall + 20), Image.Resampling.BILINEAR)
                    shadow_mask.paste(s_buf_condensed, (pos_x + off_x, pos_y + off_y), s_buf_condensed)

        if has_any_shadow:
            blurred_shadow = shadow_mask.filter(ImageFilter.GaussianBlur(shadow_blur))
            shadow_layer = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
            alpha_channel = blurred_shadow.point(lambda p: int(p * shadow_alpha))
            shadow_layer.putalpha(alpha_channel)
            img = Image.alpha_composite(img, shadow_layer)

        img = Image.alpha_composite(img, text_layer)
        if self.is_card:
            # Clip shadows/animated masks too, not only text coordinates.
            from PIL import ImageChops
            safe = Image.new("L", (self.width, self.height), 0)
            is_title_card = self.layout_mode in ["crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"]
            card_top = 520 if is_title_card else 460
            ImageDraw.Draw(safe).rectangle((90, card_top + 20, 989, card_top + 979), fill=255)
            img.putalpha(ImageChops.multiply(img.getchannel("A"), safe))
            if diff_mask is not None:
                diff_mask = ImageChops.multiply(diff_mask, safe.convert("RGB"))
        return img, diff_mask

    def get_frame_elements(self, plan: Dict[str, Any], t: float) -> List[Tuple]:
        """
        Calcule les éléments visuels actifs à l'instant t selon le plan éditorial.
        """
        elements = []
        scenes = plan.get("scenes", [])

        # Références de calcul pour centrage & calibrage selon le format
        is_title_card = self.layout_mode in ["crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"]
        if self.is_card:
            size_times = 42
            size_helv_hero = 135
            size_times_hero = 135
            size_relat_hero = 140
            size_relat_emphasis = 135
            size_caveat = 70
            size_inter_mid = 85
            size_inter_punch = 152  # 1.6x plus grand (95 * 1.6 = 152)
            max_safe_w = 900
            # Si card_title, la carte est décalée à y=520 (centre=1020), sinon y=460 (centre=960)
            y_base_hero = 995 if is_title_card else 935
        else:
            size_times = SIZE_TIMES
            size_helv_hero = SIZE_HELV_HERO
            size_times_hero = SIZE_TIMES_HERO
            size_relat_hero = SIZE_RELAT_HERO
            size_relat_emphasis = SIZE_RELAT_EMPHASIS
            size_caveat = SIZE_CAVEAT
            size_inter_mid = SIZE_INTER_MID
            size_inter_punch = SIZE_INTER_PUNCH
            max_safe_w = 980
            y_base_hero = 970

        f_times_ref = self.get_font(FONT_TIMES, size_times)
        f_helv_ref = self.get_font(FONT_HELVETICA_BOLD, size_helv_hero)
        f_caveat_ref = self.get_font(FONT_CAVEAT_BD, size_caveat)

        for scene in scenes:
            s_type = scene.get("type", "")
            s_start = float(scene.get("start", 0.0))
            s_end = float(scene.get("end", 0.0))

            if not (s_start <= t < s_end):
                continue

            if s_type == "zigzag":
                hero_data = scene.get("hero", {})
                hero_text = hero_data.get("text", "")
                hero_font_type = hero_data.get("font", "sf_pro_stretch")
                hero_color_type = hero_data.get("color", "crimson")
                hero_anim = hero_data.get("animation", "bottom_rise")
                hero_start = float(hero_data.get("start", s_start))

                # Typographie et posture du mot héros
                if hero_font_type in ("relationship", "melodrame"):
                    font_hero = FONT_RELATIONSHIP
                    size_hero = size_relat_hero
                    color_hero = COLOR_WHITE if hero_color_type == "white" else COLOR_CRIMSON
                    tracking_hero = 0
                    stretch_hero = 1.0
                    shadow_hero = (hero_color_type == "white")
                    y_hero = y_base_hero
                    hero_text = hero_text.strip().capitalize()
                    f_ref = self.get_font(font_hero, size_hero)
                    w_hero = self.measure_text_width(f_ref, hero_text, tracking_hero)

                elif hero_font_type in ("times_regular", "times", "times_hero", "stix"):
                    font_hero = FONT_STIX_BOLD
                    size_hero = size_times_hero if hero_color_type == "white" else int(size_times_hero * 0.95)
                    color_hero = COLOR_WHITE if hero_color_type == "white" else COLOR_CRIMSON
                    tracking_hero = TRACKING_STIX
                    stretch_hero = 1.0
                    shadow_hero = (hero_color_type == "white")
                    y_hero = y_base_hero
                    hero_text = hero_text.strip().upper()
                    f_ref = self.get_font(font_hero, size_hero)
                    w_hero = self.measure_text_width(f_ref, hero_text, tracking_hero)

                elif hero_font_type == "helvetica_bold":
                    font_hero = FONT_HELVETICA_BOLD
                    size_hero = size_helv_hero
                    c_hex = EDITORIAL_STYLE["typography"]["hero_keywords"]["hook_hero"].get("color", "#00998A").lstrip("#")
                    color_helv = (int(c_hex[0:2], 16), int(c_hex[2:4], 16), int(c_hex[4:6], 16), 255) if len(c_hex) == 6 else (0, 153, 138, 255)
                    if hero_color_type in ("default", "#00998A", "#00998a", "teal", "cyan", "white"):
                        color_hero = color_helv
                    elif hero_color_type.startswith("#") and len(hero_color_type) == 7:
                        color_hero = (int(hero_color_type[1:3], 16), int(hero_color_type[3:5], 16), int(hero_color_type[5:7], 16), 255)
                    elif hero_color_type == "crimson":
                        color_hero = COLOR_CRIMSON
                    else:
                        color_hero = color_helv
                    tracking_hero = TRACKING_HELV
                    stretch_hero = 1.0
                    shadow_hero = True
                    y_hero = y_base_hero
                    hero_text = hero_text.strip().upper()
                    f_ref = self.get_font(font_hero, size_hero)
                    w_hero = self.measure_text_width(f_ref, hero_text, tracking_hero)

                elif hero_font_type in ("sf_pro_stretch", "sf_pro"):
                    font_hero = FONT_SF_PRO_BOLD
                    size_hero = size_inter_punch
                    color_hero = COLOR_CRIMSON if hero_color_type != "white" else COLOR_WHITE
                    tracking_hero = sf_tracking(size_hero)
                    stretch_hero = STRETCH_Y_INTER
                    shadow_hero = (hero_color_type == "white")
                    y_hero = y_base_hero
                    hero_text = hero_text.strip().upper()
                    f_ref = self.get_font(font_hero, size_hero)
                    w_hero = self.measure_text_width(f_ref, hero_text, tracking_hero)

                else:
                    font_hero = EDITORIAL_STYLE["typography"]["hero_keywords"]["climax_hero"].get("font_path", FONT_ROBOTO_BOLD)
                    size_hero = size_inter_punch
                    color_hero = COLOR_CRIMSON if hero_color_type != "white" else COLOR_WHITE
                    tracking_hero = roboto_tracking(size_hero)
                    stretch_hero = STRETCH_Y_INTER
                    shadow_hero = (hero_color_type == "white")
                    y_hero = y_base_hero
                    hero_text = hero_text.strip().upper()
                    f_ref = self.get_font(font_hero, size_hero)
                    w_hero = self.measure_text_width(f_ref, hero_text, tracking_hero)

                # Plafonnement strict anti-débordement
                while w_hero > max_safe_w and size_hero > 35:
                    size_hero = int(size_hero * 0.9)
                    if font_hero == FONT_ROBOTO_BOLD:
                        tracking_hero = roboto_tracking(size_hero)
                    elif font_hero == FONT_SF_PRO_BOLD:
                        tracking_hero = sf_tracking(size_hero)
                    f_ref = self.get_font(font_hero, size_hero)
                    w_hero = self.measure_text_width(f_ref, hero_text, tracking_hero)

                x_hero = (self.width - w_hero) // 2

                # Hauteur visuelle du mot héros pour espacements verticaux resserrés
                hero_bbox = f_ref.getbbox(hero_text)
                hero_top = y_hero if stretch_hero != 1 else y_hero + hero_bbox[1]
                hero_bottom = y_hero + int((hero_bbox[3] - hero_bbox[1]) * stretch_hero) if stretch_hero != 1 else y_hero + hero_bbox[3]

                # 1. Amorce (Top-Left : Fer à gauche strict sur le bord gauche du Héros, espacement vertical resserré de 8px)
                amorce_words = scene.get("amorce", [])
                active_amorce = [w.get("text", "") for w in amorce_words if t >= float(w.get("start", 0.0))]
                if active_amorce:
                    txt_amorce = " ".join(active_amorce)
                    s_amorce = size_times
                    f_amorce = self.get_font(FONT_TIMES, s_amorce)
                    w_amorce = self.measure_text_width(f_amorce, txt_amorce, TRACKING_STIX)
                    while w_amorce > max_safe_w and s_amorce > 20:
                        s_amorce = int(s_amorce * 0.9)
                        f_amorce = self.get_font(FONT_TIMES, s_amorce)
                        w_amorce = self.measure_text_width(f_amorce, txt_amorce, TRACKING_STIX)
                    x_amorce = max(40, x_hero)
                    if x_amorce + w_amorce > self.width - 40:
                        x_amorce = self.width - 40 - w_amorce

                    # Espacement resserré : l'amorce est à seulement 8px au-dessus du mot héros
                    y_amorce = hero_top - 12 - f_amorce.getbbox(txt_amorce)[3]

                    # Animation progressive douce et visible de l'amorce
                    first_am_start = min(float(w.get("start", 0.0)) for w in amorce_words if t >= float(w.get("start", 0.0)))
                    dt_am = max(0.0, t - first_am_start)
                    prog_am = min(1.0, dt_am / 0.35)
                    ease_am = ease_out(prog_am)
                    dy_am = int(14 * (1.0 - ease_am))
                    alpha_am = int(255 * min(1.0, dt_am / 0.20))
                    color_amorce = (255, 255, 255, alpha_am)
                    if scene.get("amorce_animation", "none") == "none":
                        dy_am = 0
                        color_amorce = COLOR_WHITE

                    elements.append((x_amorce, y_amorce - dy_am, txt_amorce, FONT_TIMES, s_amorce, color_amorce, TRACKING_STIX, True, 1.0, 1.0, "normal", 0))

                # 2. Mot Héros (Climax central avec animation élégante, visible et posée)
                if t >= hero_start:
                    dt_hero = t - hero_start
                    dx_hero = 0
                    dy_hero = 0
                    pop_hero = 1.0
                    alpha_hero = 255
                    visible_hero = True

                    if hero_anim == "neon_flicker":
                        f_idx = int(dt_hero * self.fps)
                        if f_idx < len(FLICKER_PATTERN):
                            visible_hero = FLICKER_PATTERN[f_idx]
                        pop_hero = 1.0
                    elif hero_anim == "side_slide":
                        slide_dur = float(hero_data.get("slide_duration", 0.45))
                        prog = min(1.0, dt_hero / max(0.05, slide_dur))
                        ease = ease_out(prog)
                        slide_amp = float(hero_data.get("slide_dx", -45 if " " in hero_text else -40))
                        dx_hero = int(slide_amp * (1.0 - ease))
                        alpha_hero = int(255 * min(1.0, dt_hero / 0.22))
                        pop_hero = 1.0
                    elif hero_anim == "bottom_rise":
                        # Animation 'bottom_rise' visible et douce (montée fluide + fondu)
                        prog = min(1.0, dt_hero / 0.38)
                        ease = ease_out(prog)
                        dy_hero = int(22 * (1.0 - ease))
                        alpha_hero = int(255 * min(1.0, dt_hero / 0.20))
                        pop_hero = 1.0
                    else:
                        # "none" : AUCUNE animation (entrée nette et directe à l'échelle 1.0)
                        dx_hero = 0
                        dy_hero = 0
                        alpha_hero = 255
                        pop_hero = 1.0

                    if visible_hero:
                        stroke_w_hero = 1 if font_hero in (FONT_INTER_BOLD, FONT_ROBOTO_BOLD, FONT_SF_PRO_BOLD) else 0
                        color_hero_alpha = (color_hero[0], color_hero[1], color_hero[2], alpha_hero)
                        elements.append((
                            x_hero + dx_hero,
                            y_hero + dy_hero,
                            hero_text,
                            font_hero,
                            size_hero,
                            color_hero_alpha,
                            tracking_hero,
                            shadow_hero,
                            stretch_hero,
                            pop_hero,
                            "normal",
                            stroke_w_hero
                        ))

                # 3. Résolution (Bottom-Right, espacement vertical resserré de 10-12px)
                res_data = scene.get("resolution", {})
                res_words = res_data.get("words", [])
                active_res = [w.get("text", "") for w in res_words if t >= float(w.get("start", 0.0))]

                if active_res:
                    txt_res = " ".join(active_res)
                    # Fit and anchor using the complete line: new words never move existing ones.
                    full_res = " ".join(w.get("text", "") for w in res_words)
                    res_font_type = res_data.get("font", "times")
                    res_anim = res_data.get("animation", "bottom_rise")

                    # Premier mot prononcé dans la résolution
                    first_res_start = min(float(w.get("start", 0.0)) for w in res_words if t >= float(w.get("start", 0.0)))
                    dt_res = max(0.0, t - first_res_start)

                    if res_font_type in ("caveat", "dubellay", "handwritten"):
                        font_res = FONT_CAVEAT_BD
                        s_res = size_caveat
                        color_res = COLOR_CORAL_GOLD
                        shadow_res = False
                        f_res = self.get_font(font_res, s_res)
                        w_res = self.measure_text_width(f_res, full_res)
                        while w_res > max_safe_w and s_res > 25:
                            s_res = int(s_res * 0.9)
                            f_res = self.get_font(font_res, s_res)
                            w_res = self.measure_text_width(f_res, full_res)
                        x_res = min(self.width - 40 - w_res, max(40, x_hero + w_hero - w_res))
                        y_res = hero_bottom + 12 - f_res.getbbox(full_res)[1]
                    else:
                        font_res = FONT_TIMES
                        s_res = size_times
                        color_res = COLOR_WHITE
                        shadow_res = True
                        f_res = self.get_font(font_res, s_res)
                        w_res = self.measure_text_width(f_res, full_res, TRACKING_STIX)
                        while w_res > max_safe_w and s_res > 20:
                            s_res = int(s_res * 0.9)
                            f_res = self.get_font(font_res, s_res)
                            w_res = self.measure_text_width(f_res, full_res, TRACKING_STIX)
                        x_res = min(self.width - 40 - w_res, max(40, x_hero + w_hero - w_res))
                        y_res = hero_bottom + 12 - f_res.getbbox(full_res)[1]

                    # Animation progressive visible et douce de la résolution
                    prog_res = min(1.0, dt_res / 0.36)
                    ease_res = ease_out(prog_res)
                    dy_res = int(18 * (1.0 - ease_res))
                    alpha_res = int(255 * min(1.0, dt_res / 0.20))
                    pop_res = 1.0
                    dx_res = 0
                    if res_anim == "none" or res_anim == "spring_pop":
                        dy_res, alpha_res = 0, 255
                    elif res_anim == "side_slide":
                        dx_res = int(-25 * (1.0 - ease_res))
                        dy_res = 0
                    else:
                        # bottom_rise starts BELOW its final position.
                        dy_res = -dy_res
                    color_res_alpha = (color_res[0], color_res[1], color_res[2], alpha_res)

                    elements.append((
                        x_res + dx_res,
                        y_res - dy_res,
                        txt_res,
                        font_res,
                        s_res,
                        color_res_alpha,
                        TRACKING_STIX if font_res == FONT_TIMES else 0,
                        shadow_res,
                        1.0,
                        pop_res,
                        "normal",
                        0
                    ))

            elif s_type == "narrative_flow":
                words = scene.get("words", [])
                for idx_w, w in enumerate(words):
                    w_st = float(w.get("start", 0.0))
                    w_en = float(w.get("end", 0.0))
                    w_txt = w.get("text", "")
                    if w_st <= t < w_en:
                        font_choice = w.get("font", "").lower()
                        is_diff = (w.get("blend_mode") == "difference") or (font_choice in ("relationship", "melodrame", "difference"))

                        dt_w = max(0.0, t - w_st)
                        prog_w = min(1.0, dt_w / 0.28)
                        ease_w = ease_out(prog_w)
                        dy_w = int(14 * (1.0 - ease_w))
                        alpha_w = int(255 * min(1.0, dt_w / 0.16))
                        pop_w = 0.94 + 0.06 * ease_w

                        if font_choice in ("relationship", "melodrame") or is_diff:
                            f_path = FONT_RELATIONSHIP
                            f_size = float(w.get("size", size_relat_emphasis))
                            f_font = self.get_font(f_path, f_size)
                            w_w = self.measure_text_width(f_font, w_txt, 0)
                            while w_w > max_safe_w and f_size > 30:
                                f_size = int(f_size * 0.9)
                                f_font = self.get_font(f_path, f_size)
                                w_w = self.measure_text_width(f_font, w_txt, 0)
                            x_mid = (self.width - w_w) // 2
                            y_mid = y_base_hero - int(f_size * 0.25)

                            # Animation visible uniquement pour les fins de phrase et mots en grand
                            dt_w = max(0.0, t - w_st)
                            prog_diff = min(1.0, dt_w / 0.38)
                            ease_diff = ease_out(prog_diff)
                            dy_diff = int(24 * (1.0 - ease_diff))

                            animation = w.get("animation", "bottom_rise")
                            dx_diff = int(-25 * (1.0 - ease_diff)) if animation == "side_slide" else 0
                            dy_diff = dy_diff if animation == "bottom_rise" else 0
                            elements.append((
                                x_mid + dx_diff,
                                y_mid + dy_diff,
                                w_txt,
                                f_path,
                                f_size,
                                (255, 255, 255, 255),
                                0,
                                False,  # Pas d'ombre en mode différence
                                1.0,
                                1.0,
                                "difference" if is_diff else "normal",
                                0
                            ))
                        elif font_choice in ("inter_punch", "inter_bold_stretch", "sf_pro_stretch", "sf_pro", "roboto_stretch", "roboto"):
                            # Grand accent étiré ; honore explicitement sf_pro_stretch ou pilote via la charte (Roboto-Bold).
                            is_sf_pro = font_choice in ("sf_pro_stretch", "sf_pro")
                            f_path = FONT_SF_PRO_BOLD if is_sf_pro else EDITORIAL_STYLE["typography"]["hero_keywords"]["climax_hero"].get("font_path", FONT_ROBOTO_BOLD)
                            track_fn = sf_tracking if is_sf_pro else roboto_tracking
                            f_size = size_inter_punch
                            if w.get("color") and w.get("color", "").upper() not in ("#FFFFFF", "WHITE"):
                                c_hex = w["color"].strip()
                                if c_hex.startswith("#") and len(c_hex) == 7:
                                    f_color = (int(c_hex[1:3], 16), int(c_hex[3:5], 16), int(c_hex[5:7], 16), 255)
                                else:
                                    f_color = COLOR_ACCENT
                            else:
                                f_color = COLOR_WHITE
                            f_anim = w.get("animation", "none")
                            f_font = self.get_font(f_path, f_size)
                            tracking_accent = track_fn(f_size)
                            w_w = self.measure_text_width(f_font, w_txt, tracking_accent)
                            while w_w > max_safe_w and f_size > 30:
                                f_size = int(f_size * 0.9)
                                f_font = self.get_font(f_path, f_size)
                                tracking_accent = track_fn(f_size)
                                w_w = self.measure_text_width(f_font, w_txt, tracking_accent)
                            x_mid = (self.width - w_w) // 2
                            y_mid = y_base_hero

                            visible_p = True
                            dt_f = max(0.0, t - w_st)
                            dx_p = int(-40 * (1.0 - ease_out(min(1.0, dt_f / 0.45)))) if f_anim == "side_slide" else 0
                            dy_p = int(22 * (1.0 - ease_out(min(1.0, dt_f / 0.38)))) if f_anim == "bottom_rise" else 0
                            if f_anim == "neon_flicker":
                                f_idx = int(dt_f * self.fps)
                                if f_idx < len(FLICKER_PATTERN):
                                    visible_p = FLICKER_PATTERN[f_idx]
                            elif f_anim == "glitch":
                                if dt_f < 0.22:
                                    dx_p = int(math.sin(dt_f * 55.0) * 14.0 * (1.0 - dt_f / 0.22))
                            
                            if visible_p:
                                elements.append((
                                    x_mid + dx_p,
                                    y_mid + dy_p,
                                    w_txt,
                                    f_path,
                                    f_size,
                                    f_color,
                                    tracking_accent,
                                    False if f_color == COLOR_CRIMSON else True,
                                    STRETCH_Y_INTER,
                                    1.0,
                                    "normal",
                                    1
                                ))
                        else:
                            # Mots réguliers du mot-à-mot (police pilotée par la charte)
                            f_path = EDITORIAL_STYLE["typography"]["narrative_flow"].get("font_path", FONT_SF_PRO_BOLD)
                            f_size = size_inter_mid
                            f_font = self.get_font(f_path, f_size)
                            tracking_sf = narrative_tracking(f_size)
                            w_w = self.measure_text_width(f_font, w_txt, tracking_sf)
                            while w_w > max_safe_w and f_size > 25:
                                f_size = int(f_size * 0.9)
                                f_font = self.get_font(f_path, f_size)
                                tracking_sf = narrative_tracking(f_size)
                                w_w = self.measure_text_width(f_font, w_txt, tracking_sf)
                            x_mid = (self.width - w_w) // 2
                            y_mid = y_base_hero
                            elements.append((
                                x_mid,
                                y_mid,
                                w_txt,
                                f_path,
                                f_size,
                                COLOR_WHITE,
                                tracking_sf,
                                True,
                                1.0,
                                1.0,
                                "normal",
                                1       # Boost de poids (+1px stroke)
                            ))
                        break

            # 1 seule scène affichée à la fois
            break

        return elements

    def render_overlay(self, input_video: str, output_video: str, plan: Dict[str, Any],
                       start: float = 0.0, duration: Optional[float] = None,
                       reframe: bool = False, source_words=None, excluded_intervals=(),
                       preferred_encoder: str = "auto") -> bool:
        """
        Rend les sous-titres éditoriaux et compose directement la vidéo finale via FFmpeg.
        Diffuse les calques RGBA vectoriels directement en flux mémoire (stdin rawvideo),
        sans aucune écriture de PNG temporaires sur disque.
        """
        from tools.editorial_plan import validate_editorial_plan
        from tools.ffmpeg import get_optimal_encoder

        validate_editorial_plan(plan)
        from tools.editorial_plan import apply_animation_policy
        plan = apply_animation_policy(plan, source_words)

        if duration is None:
            scenes = plan.get("scenes", [])
            if scenes:
                duration = max(float(s.get("end", 0.0)) for s in scenes)
            else:
                duration = 15.0

        if duration <= 0 or not math.isfinite(duration) or start < 0:
            raise ValueError("Expected positive duration and non-negative start")
        total_frames = math.ceil(duration * self.fps)
        os.makedirs(os.path.dirname(os.path.abspath(output_video)), exist_ok=True)

        has_any_diff = any(
            (scene.get("type") == "narrative_flow" and any(
                w.get("blend_mode") == "difference" or w.get("font") in ("relationship", "melodrame", "difference")
                for w in scene.get("words", [])
            )) or (
                scene.get("hero", {}).get("blend_mode") == "difference"
            )
            for scene in plan.get("scenes", [])
        )

        pipe_h = self.height * 2 if has_any_diff else self.height

        try:
            if has_any_diff:
                print(f"[Editorial Renderer] Streaming mémoire direct ({total_frames} frames vectorielles avec Différence GBRP vers FFmpeg)...", flush=True)
                filter_complex = (
                    f"[1:v]split=2[raw_diff][raw_norm];"
                    f"[raw_diff]crop={self.width}:{self.height}:0:0,format=gbrp[diff_rgb];"
                    f"[raw_norm]crop={self.width}:{self.height}:0:{self.height}[norm_rgba];"
                    f"[0:v]setpts=PTS-STARTPTS,format=gbrp[vid_rgb];"
                    f"[vid_rgb][diff_rgb]blend=all_mode=difference,format=yuv420p[v_diff];"
                    f"[v_diff][norm_rgba]overlay=0:0:shortest=1,format=yuv420p[v_out]"
                )
            else:
                print(f"[Editorial Renderer] Streaming mémoire direct ({total_frames} frames vectorielles vers FFmpeg)...", flush=True)
                filter_complex = "[0:v]setpts=PTS-STARTPTS[base];[base][1:v]overlay=0:0:shortest=1,format=yuv420p[v_out]"

            cmd = [
                self.ffmpeg_exe, "-y",
                "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", "-i", input_video,
                "-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{self.width}x{pipe_h}", "-r", str(self.fps), "-i", "pipe:0",
                "-filter_complex", filter_complex,
                "-map", "[v_out]",
                "-map", "0:a?",
                "-c:v", "libx264", "-preset", "fast", "-crf", "18",
                "-c:a", "aac", "-b:a", "192k",
                output_video
            ]

            if reframe:
                from tools.ffmpeg import get_video_metadata
                from tools.reframer import get_smart_reframing_filter
                metadata = get_video_metadata(input_video)
                graph, strategy = get_smart_reframing_filter(input_video, start, start + duration,
                    metadata["width"], metadata["height"], mode=self.layout_mode, duo_mode="speaker")
                graph = "[0:v]setpts=PTS-STARTPTS[source];" + graph.replace("[0:v]", "[source]").replace("[v]", "[framed]")
                graph_index = cmd.index("-filter_complex") + 1
                cmd[graph_index] = graph + ";" + cmd[graph_index].replace("[0:v]", "[framed]")
                print(f"[Editorial Renderer] Cadrage: {strategy}", flush=True)

            encoder, flags = get_optimal_encoder(preferred_encoder)
            video_flag_index = cmd.index("-c:v")
            cmd[video_flag_index:video_flag_index + 6] = ["-c:v", encoder] + flags
            cmd[-1:-1] = ["-t", f"{duration:.3f}", "-r", str(self.fps), "-movflags", "+faststart"]
            from tools.ffmpeg import get_video_metadata
            if get_video_metadata(input_video).get("has_audio"):
                cmd[-1:-1] = ["-af", "asetpts=PTS-STARTPTS"]

            def _render_and_stream_to_ffmpeg(command_list):
                stderr_lines = []
                def _drain_stderr(pipe):
                    try:
                        for line in iter(pipe.readline, b""):
                            stderr_lines.append(line.decode("utf-8", errors="ignore"))
                    except Exception:
                        pass

                proc = subprocess.Popen(
                    command_list,
                    stdin=subprocess.PIPE,
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.PIPE
                )
                t_err = threading.Thread(target=_drain_stderr, args=(proc.stderr,), daemon=True)
                t_err.start()

                # Streaming à la volée frame-par-frame : empreinte RAM ultra-légère (< 20 Mo)
                # Idéal pour les PC portables à mémoire modeste (ThinkPad 8 Go de RAM)
                raw_cache = {}
                empty_norm = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
                empty_diff = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 255)) if has_any_diff else None

                try:
                    for i in range(total_frames):
                        t = i / self.fps
                        elements = (
                            [] if any(left <= t < right for left, right in excluded_intervals)
                            else self.get_frame_elements(plan, t)
                        )
                        key = tuple(elements)
                        if key in raw_cache:
                            raw_bytes = raw_cache[key]
                        else:
                            if elements:
                                frame_img, diff_img = self.render_elements(elements)
                            else:
                                frame_img = empty_norm
                                diff_img = empty_diff

                            if has_any_diff:
                                if diff_img is None:
                                    diff_img = empty_diff
                                stacked_img = Image.new("RGBA", (self.width, pipe_h), (0, 0, 0, 0))
                                stacked_img.paste(diff_img, (0, 0))
                                stacked_img.paste(frame_img, (0, self.height))
                                raw_bytes = stacked_img.tobytes()
                            else:
                                raw_bytes = frame_img.tobytes()

                            # Cache restreint en taille pour préserver la RAM
                            if len(raw_cache) < 40:
                                raw_cache[key] = raw_bytes

                        proc.stdin.write(raw_bytes)

                    proc.stdin.close()
                except (BrokenPipeError, OSError):
                    pass
                finally:
                    proc.wait()
                    t_err.join(timeout=2.0)
                    try:
                        proc.stderr.close()
                    except Exception:
                        pass

                return proc.returncode, "".join(stderr_lines)

            returncode, err = _render_and_stream_to_ffmpeg(cmd)
            if returncode != 0 and encoder != "libx264":
                # Fallback immédiat vers libx264
                fallback_cmd = list(cmd)
                v_idx = fallback_cmd.index("-c:v")
                fallback_cmd[v_idx:v_idx + 2 + len(flags)] = ["-c:v", "libx264", "-preset", "fast", "-crf", "18"]
                returncode, err = _render_and_stream_to_ffmpeg(fallback_cmd)

            if returncode != 0:
                print(f"[Editorial Renderer Error] FFmpeg code {returncode} : {err[-400:]}", flush=True)
                return False

            print(f"[Editorial Renderer] Export réussi : {output_video}", flush=True)
            return True

        except Exception as e:
            print(f"[Editorial Renderer Exception] Erreur : {e}")
            return False


class EditorialPlanner:
    """
    Planificateur de captions API ; les échecs exigent une reprise éditoriale.
    Le générateur déterministe reste uniquement un brouillon d'essai explicite.
    """

    def __init__(self, api_key: Optional[str] = None, use_api: bool = False):
        self.SYSTEM_PROMPT = build_editorial_prompt()
        if use_api and os.environ.get("SHORTY_ALLOW_CLOUD") != "1":
            raise RuntimeError("API éditoriale désactivée : SHORTY_ALLOW_CLOUD=1 est requis explicitement.")
        if use_api and not api_key:
            env_path = Path(__file__).resolve().parents[1] / ".env"
            if env_path.exists():
                from dotenv import load_dotenv
                load_dotenv(dotenv_path=env_path)
            api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        self.api_key = api_key if use_api else None

    def plan_from_words(self, words: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Génère le plan via API ; en cas d'échec, écrit une demande de reprise.
        """
        if self.api_key:
            try:
                from google import genai
                from google.genai import types

                client = genai.Client(api_key=self.api_key, http_options=types.HttpOptions(timeout=60000))
                models_to_try = [
                    "gemini-2.5-flash-lite",
                    "gemini-2.5-flash",
                    "gemini-flash-latest",
                ]

                user_prompt = f"Analyse ces mots avec timestamps Whisper et génère le plan éditorial JSON optimal :\n{json.dumps(words)}"

                for m in models_to_try:
                    try:
                        print(f"[Editorial Planner] Sollicitation de l'API Gemini ({m})...", flush=True)
                        response = client.models.generate_content(
                            model=m,
                            contents=[
                                types.Content(role="user", parts=[
                                    types.Part.from_text(text=self.SYSTEM_PROMPT + "\n\n" + user_prompt)
                                ])
                            ],
                            config=types.GenerateContentConfig(
                                response_mime_type="application/json"
                            )
                        )
                        raw_json = response.text.strip()
                        plan = json.loads(raw_json)
                        if isinstance(plan, list):
                            plan = {"scenes": plan}
                        from tools.editorial_plan import validate_editorial_plan, apply_animation_policy
                        validate_editorial_plan(plan)
                        plan = apply_animation_policy(plan, words)
                        if "scenes" in plan and len(plan["scenes"]) > 0:
                            print(f"[Editorial Planner] Plan généré avec succès via {m} ({len(plan['scenes'])} scènes).", flush=True)
                            return plan
                    except Exception as err:
                        print(f"[Editorial Planner API Warning] Modèle {m} indisponible : {err}", flush=True)
                        time.sleep(0.5)

            except Exception as e:
                print(f"[Editorial Planner API Warning] Exception générale Gemini API : {e}", flush=True)

        # Do not silently turn an API failure into an approved editorial decision.
        from config import DEFAULT_TEMP_DIR
        DEFAULT_TEMP_DIR.mkdir(parents=True, exist_ok=True)
        import uuid
        handover = DEFAULT_TEMP_DIR / f"editorial_review_{uuid.uuid4().hex[:8]}.json"
        handover.write_text(json.dumps({"words": words, "requires_editorial_review": True}, ensure_ascii=False, indent=2), encoding="utf-8")
        raise RuntimeError(f"Plan éditorial requis : API indisponible. Transcript sauvegardé dans {handover}. Fournir --plan ; --no-api autorise un brouillon local explicite.")

    def plan_from_words_deterministic(self, words: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Générateur de repli déterministe 100% conforme à AGENTS.md :
        - Phase 1 : Hook Zig-Zag d'ouverture (0.0s à <= 2.0s) Helvetica-Bold 180px blanc sans animation.
        - Phase 2 : Climax Hook avec mot lourd stroboscope neon_flicker + Du Bellay #ffc300.
        - Phase 3 : Corps narratif mot-à-mot SANS animation pour le flux, et fin de phrase / question
                    en Relationship of Melodrame à 175px/135px en mode DIFFÉRENCE avec animation visible.
        - Phase 4 : Climax internes Zig-Zag sélectifs uniquement sur pause très marquée (>= 0.50s, max 1x).
        - Phase 5 : Clôture finale avec mot en Relationship Différence ou punchline.
        """
        if not words:
            return {"scenes": []}

        # Sanitize words: enforce strictly ordered non-overlapping intervals
        sanitized = []
        for idx, w in enumerate(words):
            w_copy = dict(w)
            w_text = w_copy.get("word", "").strip().lstrip(">").lstrip("<").strip()
            w_st = round(float(w_copy["start"]), 3)
            w_en = round(float(w_copy["end"]), 3)
            if w_en <= w_st:
                w_en = round(w_st + 0.1, 3)
            w_copy["word"] = w_text
            w_copy["start"] = w_st
            w_copy["end"] = w_en
            sanitized.append(w_copy)

        for idx in range(len(sanitized) - 1):
            if sanitized[idx]["end"] > sanitized[idx + 1]["start"]:
                sanitized[idx]["end"] = max(sanitized[idx]["start"] + 0.05, sanitized[idx + 1]["start"])
        words = sanitized

        scenes = []
        i = 0
        n = len(words)
        internal_climax_done = False
        accent_effect_idx = 0

        while i < n:
            # -------------------------------------------------------------
            # PHASE 1 : HOOK D'OUVERTURE OBLIGATOIRE (t = 0.0s à <= 2.0s)
            # -------------------------------------------------------------
            if i == 0 and n >= 3:
                # Sélectionner le vrai mot conceptuel choc pour le Héros (JAMAIS 'So', 'and', etc.)
                hero_k = -1
                for cand in range(min(5, n)):
                    if is_valid_hero_word(words[cand]["word"]):
                        hero_k = cand
                        break
                if hero_k == -1 or hero_k >= 3:
                    # Do not invent a hero or skip transcript words.
                    hero_k = -1

                if hero_k == -1:
                    scenes.append({"type": "narrative_flow", "start": words[0]["start"],
                                   "end": words[0]["end"], "words": [{"text": words[0]["word"].strip(),
                                   "start": words[0]["start"], "end": words[0]["end"], "animation": "none"}]})
                    i += 1
                    continue
                amorce_sub = words[:hero_k]
                hero_word = words[hero_k]
                res_sub = words[hero_k + 1:min(hero_k + 3, n)]
                s_end = res_sub[-1]["end"] if res_sub else hero_word["end"]

                scenes.append({
                    "type": "zigzag",
                    "start": words[0]["start"],
                    "end": s_end,
                    "amorce": [{"text": w["word"].strip(), "start": w["start"], "end": w["end"]} for w in amorce_sub] if amorce_sub else [],
                    "hero": {
                        "text": hero_word["word"].strip().strip("><.,!?\"'—-").upper(),
                        "start": hero_word["start"],
                        "end": s_end,
                        "font": "helvetica_bold",
                        "color": EDITORIAL_STYLE["typography"]["hero_keywords"]["hook_hero"].get("color", "#00998A"),
                        "animation": "none"
                    },
                    "resolution": {
                        "font": "times",
                        "color": "white",
                        "animation": "none",
                        "words": [{"text": w["word"].strip(), "start": w["start"], "end": w["end"]} for w in res_sub]
                    }
                })
                i = (hero_k + 1 + len(res_sub)) if res_sub else (hero_k + 1)
                continue

            # -------------------------------------------------------------
            # PHASE 2 : CLIMAX HOOK INTERMÉDIAIRE (t ≈ 2.0s à 4.5s) AVEC NEON FLICKER
            # -------------------------------------------------------------
            if i < min(10, n - 2) and (words[i]["start"] <= 4.5) and is_valid_hero_word(words[i]["word"]) and words[i + 1]["start"] - words[i]["end"] >= 0.35:
                cand_idx = -1
                for k in range(i, min(i + 3, n)):
                    p_gap = (words[k + 1]["start"] - words[k]["end"]) if k + 1 < n else 0.0
                    if is_valid_hero_word(words[k]["word"]) and p_gap >= 0.35:
                        cand_idx = k
                        break
                if cand_idx == -1:
                    cand_idx = i

                amorce_sub = words[i:cand_idx]
                h_word = words[cand_idx]
                res_sub = words[cand_idx + 1:min(cand_idx + 3, n)]

                s_st = words[i]["start"]
                s_en = res_sub[-1]["end"] if res_sub else h_word["end"]

                scenes.append({
                    "type": "zigzag",
                    "start": s_st,
                    "end": s_en,
                    "amorce": [{"text": w["word"].strip(), "start": w["start"], "end": w["end"]} for w in amorce_sub] if amorce_sub else [],
                    "hero": {
                        "text": h_word["word"].strip().strip("><.,!?\"'—-").upper(),
                        "start": h_word["start"],
                        "end": s_en,
                        "font": "roboto_stretch",
                        "color": EDITORIAL_STYLE["palette"]["crimson_accent"]["hex"],
                        "animation": "neon_flicker"
                    },
                    "resolution": {
                        "font": "caveat",  # Mappe vers dubellay.ttf
                        "color": "#ffc300",
                        "animation": "bottom_rise",
                        "words": [{"text": w["word"].strip(), "start": w["start"], "end": w["end"]} for w in res_sub]
                    }
                })
                i = (cand_idx + 1 + len(res_sub)) if res_sub else (cand_idx + 1)
                continue

            # -------------------------------------------------------------
            # PHASE 4 : CLIMAX INTERNE SÉLECTIF (Pause profonde >= 0.50s, max 1 fois)
            # -------------------------------------------------------------
            is_deep_pause = False
            if not internal_climax_done and (i + 3 < n - 3):
                for k in range(i, min(i + 3, n - 1)):
                    if words[k + 1]["start"] - words[k]["end"] >= 0.50:
                        is_deep_pause = True
                        break

            if is_deep_pause and not internal_climax_done:
                subgroup = words[i:min(i + 4, n)]
                eligible = [k for k in range(len(subgroup)) if k <= 2 and len(subgroup) - k - 1 <= 2 and is_valid_hero_word(subgroup[k]["word"])]
                hero_idx = max(eligible, key=lambda k: len(subgroup[k]["word"].strip())) if eligible else -1
                if hero_idx == -1:
                    internal_climax_done = True
                    continue
                amorce_sub = subgroup[:hero_idx]
                hero_sub = subgroup[hero_idx]
                res_sub = subgroup[hero_idx + 1:]
                s_start = subgroup[0]["start"]
                s_end = subgroup[-1]["end"]

                scenes.append({
                    "type": "zigzag",
                    "start": s_start,
                    "end": s_end,
                    "amorce": [{"text": w["word"].strip(), "start": w["start"], "end": w["end"]} for w in amorce_sub] if amorce_sub else [],
                    "hero": {
                        "text": hero_sub["word"].strip().strip("><.,!?\"'—-").upper(),
                        "start": hero_sub["start"],
                        "end": s_end,
                        "font": "roboto_stretch",
                        "color": EDITORIAL_STYLE["palette"]["crimson_accent"]["hex"],
                        "animation": "none"
                    },
                    "resolution": {
                        "font": "times",
                        "color": "white",
                        "animation": "none",
                        "words": [{"text": w["word"].strip(), "start": w["start"], "end": w["end"]} for w in res_sub]
                    }
                })
                internal_climax_done = True
                i += len(subgroup)
                continue

            # -------------------------------------------------------------
            # PHASE 3 & 5 : CORPS NARRATIF MOT-À-MOT (1BY1 DÈS QUE LE PATTERN ZIG-ZAG EST COMPLET)
            # + MOTS DE PAUSE & FINS DE PHRASE ANIMÉS EN GRAND AVEC ALTERNANCE D'EFFETS
            # -------------------------------------------------------------
            narrative_words = []
            # Counter is shared across scenes, not reset at each sentence.

            while i < n:
                w_obj = words[i]
                w_str = w_obj["word"].strip()
                is_pause_or_end = False
                is_deep_pause = False

                pause_gap = (words[i + 1]["start"] - w_obj["end"]) if i + 1 < n else 0.0

                if w_str.endswith((".", "!", "?")):
                    is_pause_or_end = True
                elif w_str.endswith((",", ";", ":", "-", "—")) and pause_gap >= 0.16:
                    is_pause_or_end = True
                elif pause_gap >= 0.22:
                    is_pause_or_end = True
                    if pause_gap >= 0.35:
                        is_deep_pause = True
                elif i == n - 1:
                    is_pause_or_end = True

                if is_pause_or_end:
                    # Alternance d'effets visuels sur les mots de pause et fins de phrase :
                    # 1. Relationship of Melodrame en grand en mode DIFFÉRENCE avec bottom_rise
                    # 2. Grand mot en Inter étiré avec clignotement néon (neon_flicker)
                    # 3. Grand mot avec glissade latérale douce (side_slide)
                    chosen_effect = accent_effect_idx % 3

                    if chosen_effect == 0:
                        narrative_words.append({
                            "text": w_str,
                            "start": w_obj["start"],
                            "end": w_obj["end"],
                            "font": "relationship",
                            "blend_mode": "difference",
                            "animation": "bottom_rise"
                        })
                    elif chosen_effect == 1:
                        hero_anims = ["glitch", "side_slide", "neon_flicker", "bottom_rise"]
                        anim_h = hero_anims[(accent_effect_idx // 3) % len(hero_anims)]
                        narrative_words.append({
                            "text": w_str.strip("><.,!?\"'—-").upper(),
                            "start": w_obj["start"],
                            "end": w_obj["end"],
                            "font": "roboto_stretch",
                            "blend_mode": "normal",
                            "color": EDITORIAL_STYLE["palette"]["crimson_accent"]["hex"],
                            "animation": anim_h
                        })
                    else:
                        narrative_words.append({
                            "text": w_str,
                            "start": w_obj["start"],
                            "end": w_obj["end"],
                            "font": "relationship",
                            "blend_mode": "difference",
                            "animation": "side_slide"
                        })

                    accent_effect_idx += 1
                    i += 1
                    break
                else:
                    # Mots réguliers du mot-à-mot (1by1 fluide sans saut)
                    narrative_words.append({
                        "text": w_str,
                        "start": w_obj["start"],
                        "end": w_obj["end"],
                        "font": "roboto",
                        "blend_mode": "normal",
                        "animation": "none"
                    })
                    i += 1

            if narrative_words:
                scenes.append({
                    "type": "narrative_flow",
                    "start": min(w["start"] for w in narrative_words),
                    "end": max(w["end"] for w in narrative_words),
                    "words": narrative_words
                })

        from tools.editorial_plan import apply_animation_policy
        return apply_animation_policy({"scenes": scenes, "selection_method": "deterministic_fallback", "requires_editorial_review": True}, words)


def render_editorial_clip(
    input_video: str,
    output_video: str,
    words: Optional[List[Dict[str, Any]]] = None,
    plan: Optional[Dict[str, Any]] = None,
    start: float = 0.0,
    duration: Optional[float] = None,
    api_key: Optional[str] = None,
    save_plan_path: Optional[str] = None,
    layout_mode: str = "card",
    use_api: bool = False
) -> bool:
    """
    Fonction tout-en-un pour générer une vidéo aux sous-titres éditoriaux.
    """
    if plan is None:
        if words is None:
            # Récupération automatique des mots via Transcriber
            from tools.transcriber import transcribe_audio
            print(f"[Editorial Clip] Transcription Whisper de {input_video}...")
            transcribe_result = transcribe_audio(input_video, gemini_refine=use_api)
            # Aplatissement robuste des mots depuis les segments si 'words' n'est pas à la racine
            words = transcribe_result.get("words", [])
            if not words and "segments" in transcribe_result:
                for seg in transcribe_result["segments"]:
                    for w in seg.get("words", []):
                        words.append(w)
            print(f"[Editorial Clip] {len(words)} mots extraits pour la planification.")

        # Source words are absolute; the plan and overlays are clip-relative.
        clip_end = start + duration if duration is not None else float("inf")
        words = [{**w, "start": max(0.0, float(w["start"]) - start),
                  "end": min(clip_end, float(w["end"])) - start}
                 for w in words if float(w["start"]) >= start and float(w["start"]) < clip_end and float(w["end"]) > start]
        planner = EditorialPlanner(api_key=api_key, use_api=use_api)
        plan = planner.plan_from_words(words) if use_api else planner.plan_from_words_deterministic(words)

        if save_plan_path:
            os.makedirs(os.path.dirname(os.path.abspath(save_plan_path)), exist_ok=True)
            with open(save_plan_path, "w", encoding="utf-8") as f:
                json.dump(plan, f, indent=2)
            print(f"[Editorial Clip] Plan sauvegardé dans {save_plan_path}")

    from tools.ffmpeg import get_video_metadata
    renderer = EditorialSubtitleRenderer(layout_mode=layout_mode, fps=get_video_metadata(input_video)["fps"])
    return renderer.render_overlay(
        input_video=input_video,
        output_video=output_video,
        plan=plan,
        start=start,
        duration=duration,
        reframe=True
    )
