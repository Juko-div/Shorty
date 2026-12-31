"""
Générateur de calques PNG de titre d'accroche (Hook Headline) pour Shorty AI.
Génération avec Pillow, police officielle Inter-Bold, espacement naturel,
coloration dynamique des mots-clés/sujets principaux, ombres portées et contours contrastés.
"""

import os
import re
import textwrap
from pathlib import Path
from typing import Optional, List, Tuple, Set
from PIL import Image, ImageDraw, ImageFilter, ImageFont

from config import (
    CANVAS_WIDTH,
    CANVAS_HEIGHT,
    TOP_BAND_HEIGHT,
    DEFAULT_TITLE_FONT,
    FONTS_DIR,
    OFFICIAL_YELLOW_RGBA
)
from tools.emoji import (
    split_title_tokens,
    is_emoji,
    get_apple_emoji_image,
    measure_token_width
)

# ==============================================================================
# STOP WORDS MULTILINGUES POUR EXTRACTION INTELLIGENTE DU MOT-CLÉ PRINCIPAL
# ==============================================================================

STOP_WORDS: Set[str] = {
    # Articles & Déterminants
    "A", "AN", "THE", "THIS", "THAT", "THESE", "THOSE",
    # Pronoms
    "I", "YOU", "HE", "SHE", "IT", "WE", "THEY", "ME", "HIM", "HER", "US", "THEM",
    "MY", "YOUR", "HIS", "ITS", "OUR", "THEIR", "MINE", "YOURS", "OURS",
    # Auxiliaires & Verbes d'état
    "AM", "IS", "ARE", "WAS", "WERE", "BE", "BEEN", "BEING",
    "HAVE", "HAS", "HAD", "DO", "DOES", "DID", "DOING",
    "CAN", "COULD", "WILL", "WOULD", "SHALL", "SHOULD", "MAY", "MIGHT", "MUST",
    # Négations & Contractions
    "DOESNT", "DONT", "DIDNT", "WASN'T", "WEREN'T", "CANT", "COULDNT", "WONT", "NOT", "NO", "NEVER",
    "VE", "T", "S", "D", "LL", "M", "RE",
    # Prépositions & Conjonctions
    "IN", "ON", "AT", "TO", "FOR", "WITH", "ABOUT", "OF", "OFF", "OVER", "UNDER",
    "AND", "BUT", "OR", "NOR", "SO", "YET", "IF", "BECAUSE", "AS", "UNTIL", "WHILE", "THAN",
    "INTO", "THROUGH", "DURING", "BEFORE", "AFTER", "ABOVE", "BELOW", "FROM", "UP", "DOWN",
    # Mots interrogatifs
    "WHAT", "WHO", "WHOM", "WHICH", "WHEN", "WHERE", "WHY", "HOW",
    # Verbes courants / Verbes fonctionnels non-sujets
    "LOOK", "LOOKS", "LOOKED", "SEE", "SEEN", "SAW", "KNOW", "KNOWS", "KNEW",
    "GET", "GETS", "GOT", "GO", "GOES", "WENT", "THINK", "THINKS", "THOUGHT",
    "LIKE", "LIKES", "LIKED", "WANT", "WANTS", "WANTED", "MAKE", "MAKES", "MADE",
    "SAY", "SAYS", "SAID", "TELL", "TELLS", "TOLD", "TRY", "TRIES", "TRIED",
    "EAT", "EATS", "ATE", "GUY", "GUYS",
    # Français : Articles, pronoms, prépositions
    "LE", "LA", "LES", "UN", "UNE", "DES", "DU", "DE", "D", "L",
    "JE", "TU", "IL", "ELLE", "ON", "NOUS", "VOUS", "ILS", "ELLES",
    "MON", "TON", "SON", "MA", "TA", "SA", "MES", "TES", "SES", "NOTRE", "VOTRE", "LEUR",
    "EST", "SONT", "ET", "OU", "MAIS", "DONC", "POUR", "AVEC", "DANS", "SUR", "PAR", "SANS"
}

# Choisi par l'utilisateur le 31 décembre 2026 : Advercase plus grand, lettres serrées, jaune beurre, sans bordure.
TITLE_SIZES = (88, 82, 76, 70, 64, 58, 52, 46, 40, 36)
TITLE_COLOR = (255, 233, 138, 255)
TITLE_TIGHT = -0.025              # Entre les lettres, en part de la taille. À -0.04, elles se touchent.
TITLE_SHADOW = (0.10, 0.03, 190)  # Flou et décalage en part de la taille, force. Sans elle, le jaune se perd sur un mur blanc.


def letters(text, font, size):
    """Chaque lettre et sa place depuis le début du mot, puis la largeur du mot. L'approche de la police est gardée."""
    ends = [font.getlength(text[:index]) for index in range(1, len(text) + 1)]
    placed = [(letter, end - font.getlength(letter) + index * TITLE_TIGHT * size) for index, (letter, end) in enumerate(zip(text, ends))]
    return placed, (ends[-1] if ends else 0.0) + max(0, len(text) - 1) * TITLE_TIGHT * size


def _write(picture, words, font, size):
    """Écrit des mots (texte, x, y, couleur) sur une image, avec une ombre douce et sans bordure."""
    placed = [(letter, x + left, y, color) for word, x, y, color in words for letter, left in letters(word, font, size)[0]]
    (blur, shift, strength), shadow = TITLE_SHADOW, Image.new("L", picture.size, 0)
    under = ImageDraw.Draw(shadow)
    for letter, x, y, _ in placed:
        under.text((x, y + shift * size), letter, font=font, fill=strength)
    shadow = shadow.filter(ImageFilter.GaussianBlur(blur * size)).point(lambda value: min(255, round(value * 1.5)))
    picture.alpha_composite(Image.merge("RGBA", (*Image.new("RGB", picture.size).split(), shadow)))
    over = ImageDraw.Draw(picture)
    for letter, x, y, color in placed:
        over.text((x, y), letter, font=font, fill=color)


def bold_font_paths() -> tuple[Path, ...]:
    """Candidates for the standard headline, in historical selection order."""
    repo_fonts = Path(__file__).resolve().parent.parent / "assets" / "fonts"
    return (
        DEFAULT_TITLE_FONT,
        repo_fonts / "Inter-Bold.ttf",
        # Inter installée dans le système
        Path("C:/Windows/Fonts/Inter-Bold.ttf"),
        Path("/usr/share/fonts/truetype/inter/Inter-Bold.ttf"),
        Path("/Library/Fonts/Inter-Bold.ttf"),
        # Windows fallbacks
        Path("C:/Windows/Fonts/ariblk.ttf"),    # Arial Black
        Path("C:/Windows/Fonts/arialbd.ttf"),   # Arial Bold
        Path("C:/Windows/Fonts/segoeuib.ttf"),  # Segoe UI Bold
        Path("C:/Windows/Fonts/impact.ttf"),    # Impact
        # Linux fallbacks
        Path("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf"),
        Path("/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf"),
        Path("/usr/share/fonts/TTF/DejaVuSans-Bold.ttf"),
        # macOS fallbacks
        Path("/System/Library/Fonts/Supplemental/Arial Black.ttf"),
        Path("/System/Library/Fonts/Supplemental/Arial Bold.ttf"),
        Path("/Library/Fonts/Arial Bold.ttf"),
    )


def get_bold_font(size: int = 44, font_path: Optional[str | Path] = None) -> ImageFont.FreeTypeFont:
    """Charge la police des titres, ou Inter puis une police du système si elle manque."""
    # 0. Chemin explicite si spécifié ou alias dans assets/fonts/
    if font_path:
        explicit_p = Path(font_path)
        if explicit_p.exists():
            try:
                return ImageFont.truetype(str(explicit_p), size)
            except Exception:
                pass
        # Recherche par nom de fichier ou alias dans assets/fonts/
        alias_norm = str(font_path).strip().lower().replace(" ", "").replace("-", "").replace("_", "")
        for f in FONTS_DIR.glob("*.*"):
            if f.suffix.lower() in [".ttf", ".otf"]:
                f_norm = f.stem.lower().replace(" ", "").replace("-", "").replace("_", "")
                if alias_norm in f_norm:
                    try:
                        return ImageFont.truetype(str(f), size)
                    except Exception:
                        pass

    for path in bold_font_paths():
        if path.exists():
            try:
                return ImageFont.truetype(str(path), size)
            except Exception:
                pass

    try:
        return ImageFont.truetype("Arial", size)
    except Exception:
        pass

    return ImageFont.load_default()


def format_title_casing(text: str) -> str:
    """
    Formate un titre en casse éditoriale moderne (Title Case soigné)
    au lieu de forcer du 100% TOUT-MAJUSCULE.
    Préserve les acronymes, montants et chiffres ($4.5M, $100M, 9-to-5, CEO, WWE, GPA, etc.).
    """
    if not text:
        return ""

    if text.upper().startswith("POV"):  # Une phrase, pas un titre : elle garde la casse de l'auteur.
        return "POV" + text[3:].replace("’", "'").replace("‘", "'")

    # Normalisation des apostrophes et guillemets typographiques pour un rendu homogène
    text = text.replace("’", "'").replace("‘", "'").replace("“", '"').replace("”", '"')

    LOWERCASE_WORDS = {
        "a", "an", "the", "and", "but", "or", "for", "nor", "on", "at", "to",
        "from", "by", "with", "in", "of", "off", "as", "via",
        # Français
        "le", "la", "les", "un", "une", "des", "du", "de", "d", "l",
        "et", "ou", "mais", "donc", "pour", "avec", "dans", "sur", "par", "en"
    }

    ACRONYMS = {
        "WWE", "CEO", "AI", "IA", "USA", "UK", "USD", "LLC", "ATM", "GPA",
        "TV", "FBI", "CIA", "UFC", "NBA", "NFL", "NHL", "FIFA", "YT", "IG"
    }

    tokens = text.split()
    formatted = []

    for i, token in enumerate(tokens):
        # Préserver les émojis intacts sans altération de casse
        if is_emoji(token):
            formatted.append(token)
            continue

        # Vérifier si c'est un montant ou un format chiffré spécial ($100M, 40K, 9-to-5, etc.)
        if re.search(r"(\$|\b\d+[mkb]?\b|\b\d+,\d+\b)", token, re.IGNORECASE):
            formatted.append(token.upper())
            continue

        pure_word = re.sub(r"[^\w]", "", token).upper()
        if pure_word in ACRONYMS:
            formatted.append(token.upper())
            continue

        token_lower = token.lower()
        clean_lower = re.sub(r"[^\w]", "", token_lower)

        if i == 0 or i == len(tokens) - 1:
            formatted.append(token.capitalize())
        elif clean_lower in LOWERCASE_WORDS:
            formatted.append(token.lower())
        else:
            if "-" in token:
                parts = token.split("-")
                formatted.append("-".join(p.capitalize() if p.lower() not in LOWERCASE_WORDS else p.lower() for p in parts))
            else:
                formatted.append(token.capitalize())

    return " ".join(formatted)


def create_title_overlay(
    title_text: str,
    output_png: Optional[str | Path] = None,
    canvas_w: int = CANVAS_WIDTH,
    canvas_h: int = CANVAS_HEIGHT,
    layout_mode: str = "tri-zone",
    guest_text: Optional[str] = None,
    with_box: Optional[bool] = None,
    keywords: Optional[List[str] | str] = None,
    keyword_color: Optional[Tuple[int, int, int, int]] = None,
    letter_spacing: int = 0,
    font_path: Optional[str | Path] = None,
    uppercase: Optional[bool] = None,
    top: Optional[float] = None,
) -> str:
    """
    Génère un calque transparent 1080x1920 avec le titre d'accroche et un badge d'invités optionnel.
    - Police : Inter-Bold officielle (format Instagram / TikTok)
    - Casse : Title Case éditorial moderne (ou majuscules)
    - Espacement : standard naturel (letter_spacing = 0)
    - Coloration spécifique des mots-clés / sujet principal (jaune éclatant par défaut)
    - Rendu multi-passes sans superposition destructrice de contours
    """
    if output_png is None:
        output_png = "temp/title_overlay.png"

    out_path = Path(output_png)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    img = Image.new("RGBA", (canvas_w, canvas_h), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    if uppercase:
        clean_text = title_text.strip().upper()
    else:
        clean_text = format_title_casing(title_text.strip())

    words = clean_text.split()
    if not words:
        words = [clean_text]

    # Marges horizontales : marge standard d'origine (60px) et marge réduite de repli (35px)
    margin_default = 60
    margin_reduced = 35
    max_w_default = canvas_w - (margin_default * 2)   # 960px pour 1080px (marge d'origine de chaque côté)
    max_w_reduced = canvas_w - (margin_reduced * 2)   # 1010px pour 1080px (marge légèrement réduite pour gagner de la place)

    # Mode spécifique : Header calé à gauche pour carte 1:1 arrondie (crop_card_title)
    if layout_mode.lower() in ["crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"]:
        # Pour crop_card_title, le style d'en-tête requiert la police sans-serif moderne SF Pro Display Bold ou Inter-Bold
        header_font_path = font_path
        if not header_font_path:
            sf_pro = Path("assets/fonts/SF-Pro-Display-Bold.otf")
            inter = Path("assets/fonts/Inter-Bold.ttf")
            if sf_pro.exists():
                header_font_path = sf_pro
            elif inter.exists():
                header_font_path = inter

        font_main = get_bold_font(52, font_path=header_font_path)

        accent_color = keyword_color or (0, 153, 138, 255) # Vert cyan #00998A
        white_col = (255, 255, 255, 255)

        # Casse de phrase naturelle : seule la première lettre de la phrase prend une majuscule
        # (sauf les noms propres reconnus ou acronymes), JAMAIS de Title Case où chaque mot a une majuscule.
        raw_headline = title_text.strip()
        if raw_headline:
            # Conserver la première lettre en majuscule, et les mots suivants en minuscules
            # tout en préservant les acronymes ($100M, AI, CEO, etc.)
            raw_tokens = raw_headline.split()
            sentence_tokens = []
            for t_idx, tok in enumerate(raw_tokens):
                clean_t = tok.strip(".,!?:;\"'—-")
                if clean_t.isupper() and len(clean_t) <= 4 and clean_t not in {"A", "AN", "THE", "WHY", "HOW", "WHAT"}:
                    sentence_tokens.append(tok)
                elif t_idx == 0:
                    sentence_tokens.append(tok[0].upper() + tok[1:].lower() if len(tok) > 1 else tok.upper())
                else:
                    sentence_tokens.append(tok.lower())
            headline = " ".join(sentence_tokens)
        else:
            headline = ""

        # Identification du mot-clé ou des mots-clés à colorer en #00998A (uniquement si spécifié)
        kw_tokens = set()
        if keywords:
            kw_src = keywords if isinstance(keywords, (list, tuple)) else [keywords]
            for item in kw_src:
                for piece in str(item).split():
                    cp = re.sub(r"[^\w]", "", piece).upper()
                    if cp:
                        kw_tokens.add(cp)

        # Mesure et retour à la ligne du headline (marge gauche 60px -> max_w 960px)
        max_headline_w = 960
        headline_words = headline.split()
        headline_lines = []
        cur_l = []
        for w in headline_words:
            test_l = " ".join(cur_l + [w])
            if draw.textlength(test_l, font=font_main) <= max_headline_w:
                cur_l.append(w)
            else:
                if cur_l:
                    headline_lines.append(" ".join(cur_l))
                cur_l = [w]
        if cur_l:
            headline_lines.append(" ".join(cur_l))

        # Positionnement vertical au-dessus du cadre 1:1 (cadre à y=520)
        line_h_main = 62
        total_h = len(headline_lines) * line_h_main

        # start_y ancré juste au-dessus du cadre (y=490 - total_h)
        start_y = max(240, 490 - total_h)
        cur_y = start_y
        left_x = 60

        space_w = draw.textlength(" ", font=font_main)
        for h_line in headline_lines:
            words_in_line = h_line.split()
            cur_wx = float(left_x)
            for w_idx, w in enumerate(words_in_line):
                if w_idx > 0:
                    cur_wx += space_w
                clean_w = re.sub(r"[^\w]", "", w).upper()
                w_col = accent_color if clean_w in kw_tokens else white_col
                draw.text((cur_wx, cur_y), w, font=font_main, fill=w_col)
                cur_wx += draw.textlength(w, font=font_main)
            cur_y += line_h_main

        img.save(str(out_path.resolve()), "PNG")
        return str(out_path.resolve())

    # Découpage intelligent en tokens (mots et émojis Apple)
    tokens = split_title_tokens(clean_text)
    if not tokens:
        tokens = [(clean_text, False)]

    # Hauteur maximale disponible pour le titre selon le layout
    if layout_mode.lower() in ["tri-zone", "smart", "card", "rounded", "rounded_corners"]:
        max_title_height = TOP_BAND_HEIGHT - 60  # ~360px dans le bandeau supérieur de 420px
    elif layout_mode.lower() in ["square", "1:1"]:
        max_title_height = 220
    else:
        # En mode plein écran (9:16), le titre ne doit pas empiéter sur le visage ni les sous-titres
        max_title_height = 260

    def calc_tokens_width(toks: List[Tuple[str, bool]], f: ImageFont.FreeTypeFont, em_size: int, sp_w: float) -> float:
        w = 0.0
        for idx, (t, is_em) in enumerate(toks):
            if idx > 0:
                w += sp_w
            w += measure_token_width(t, is_em, f, draw, em_size) if is_em else letters(t, f, f.size)[1]
        return w

    # Demandé par l'utilisateur : deux lignes au plus, à la taille et à la marge habituelles. On réduit la marge, puis la taille,
    # seulement si le titre ne tient pas.
    def ways():
        """Le titre sur une ligne, puis sur deux. Un émoji ne reste jamais seul."""
        yield [tokens]
        for cut in range(1, len(tokens)):
            if not any(all(emoji for _, emoji in part) for part in (tokens[:cut], tokens[cut:])):
                yield [tokens[:cut], tokens[cut:]]

    def fitted(size, widest):
        """La découpe la plus équilibrée qui tient dans cette largeur, une seule ligne de préférence."""
        font, best = get_bold_font(size, font_path=font_path), None
        for parts in ways():
            wide = [calc_tokens_width(part, font, int(size * 1.05), draw.textlength(" ", font=font)) for part in parts]
            uneven = max(wide) - min(wide) if len(wide) > 1 else -1
            if max(wide) <= widest and (best is None or uneven < best[0]):
                best = uneven, parts
        return (font, size, best[1]) if best else None

    chosen = next(filter(None, (fitted(size, widest) for size in TITLE_SIZES for widest in (max_w_default, max_w_reduced))), None)
    if chosen is None:  # Titre exceptionnellement long.
        middle = max(1, len(tokens) // 2)
        chosen = get_bold_font(TITLE_SIZES[-1], font_path=font_path), TITLE_SIZES[-1], [tokens[:middle], tokens[middle:]]
    chosen_font, chosen_size, chosen_lines = chosen
    chosen_line_spacing = max(12, int(chosen_size * 0.20))

    font = chosen_font
    font_size = chosen_size
    lines = chosen_lines
    line_spacing = chosen_line_spacing

    # Résolution des mots-clés à surligner (uniquement si explicitement fournis)
    kw_tokens = set()
    if keywords:
        if isinstance(keywords, str):
            kw_list = [keywords]
        else:
            kw_list = list(keywords)
        for item in kw_list:
            for piece in str(item).split():
                clean_p = re.sub(r"[^\w]", "", piece).upper()
                if clean_p:
                    kw_tokens.add(clean_p)

    # Couleurs officielles
    kw_col = keyword_color or (255, 255, 255, 255)
    white_col = TITLE_COLOR

    emoji_size = int(font_size * 1.05)
    space_w = draw.textlength(" ", font=font)
    bbox_sample = draw.textbbox((0, 0), "Ag", font=font, stroke_width=0)
    line_h = max(bbox_sample[3] - bbox_sample[1], emoji_size)
    # line_spacing déjà calculé selon chosen_line_spacing

    prepared_lines = []
    line_boxes = []
    total_text_h = 0

    for line_toks in lines:
        line_items = []
        cur_x = 0.0
        for t_idx, (t, is_em) in enumerate(line_toks):
            if t_idx > 0:
                cur_x += space_w
            if is_em:
                t_w = float(emoji_size)
                line_items.append((t, True, cur_x, None, t_w))
                cur_x += t_w
            else:
                clean_w = re.sub(r"[^\w]", "", t).upper()
                is_kw = clean_w in kw_tokens
                w_color = kw_col if is_kw else white_col
                t_w = letters(t, font, font_size)[1]
                line_items.append((t, False, cur_x, w_color, t_w))
                cur_x += t_w

        line_w = cur_x
        line_boxes.append((line_w, line_h))
        prepared_lines.append((line_items, line_w, line_h))
        total_text_h += line_h

    total_text_h += (len(lines) - 1) * line_spacing

    gw, gh = 0, 0
    guest_clean = ""
    g_font = None
    if guest_text and guest_text.strip():
        guest_clean = guest_text.strip().upper()
        g_font = get_bold_font(28, font_path=font_path)
        g_bbox = draw.textbbox((0, 0), guest_clean, font=g_font, stroke_width=0)
        gw = g_bbox[2] - g_bbox[0]
        gh = g_bbox[3] - g_bbox[1]
        total_text_h += 14 + gh

    # Positionnement Y :
    if layout_mode.lower() in ["tri-zone", "smart", "card", "rounded", "rounded_corners"]:
        start_y = max(40, (TOP_BAND_HEIGHT - total_text_h) // 2)
    elif layout_mode.lower() in ["square", "1:1", "square_blur", "square_black", "square_blackbars"]:
        # Zone supérieure réservée au titre (0 à 236px) : centrage vertical parfait
        start_y = max(30, (236 - total_text_h) // 2)
    else:
        # En mode plein écran, positionnement sous la zone de danger de l'UI TikTok/Reels (Y > 220)
        start_y = 240 if top is None else round(top * canvas_h)

    # Rectangle d'arrière-plan noir optionnel (désactivé par défaut)
    draw_box = bool(with_box) if with_box is not None else False
    if draw_box:
        pad_x = 40
        pad_y = 22
        max_content_w = max(max(lw for lw, _ in line_boxes), gw)
        box_w = min(canvas_w - 60, max_content_w + pad_x * 2)
        box_h = total_text_h + pad_y * 2
        box_x0 = (canvas_w - box_w) // 2
        box_y0 = start_y - pad_y
        box_x1 = box_x0 + box_w
        box_y1 = box_y0 + box_h
        draw.rounded_rectangle([box_x0, box_y0, box_x1, box_y1], radius=16, fill=(0, 0, 0, 235))

    placed, y = [], start_y
    for items, wide, high in prepared_lines:
        placed += [(word, (canvas_w - wide) // 2 + left, y + (high - (bbox_sample[3] - bbox_sample[1])) // 2, color)
                   for word, emoji, left, color, _ in items if not emoji]
        y += high + line_spacing
    _write(img, placed, font, font_size)

    current_y = start_y
    for line_items, line_w, lh in prepared_lines:
        line_start_x = (canvas_w - line_w) // 2

        # Rendu des mots et des émojis Apple (iOS)
        for t, is_em, rx, col, t_w in line_items:
            token_x = line_start_x + rx
            if is_em:
                em_img = get_apple_emoji_image(t, emoji_size)
                if em_img:
                    # Ombre douce pour l'émoji Apple
                    shadow = Image.new("RGBA", em_img.size, (0, 0, 0, 160))
                    emoji_y = current_y + (lh - emoji_size) // 2
                    img.paste(shadow, (int(token_x) + 2, int(emoji_y) + 3), em_img)
                    img.paste(em_img, (int(token_x), int(emoji_y)), em_img)
                else:
                    draw.text((token_x, current_y), t, font=font, fill=white_col)

        current_y += lh + line_spacing

    # Nom de l'invité / participant (ex: "GREG LAV", "JOHN CENA & JESSICA BIEL")
    if guest_text and guest_text.strip() and g_font:
        gx = (canvas_w - gw) // 2
        gy = current_y + 10

        # Texte épuré en jaune or sans contour noir
        draw.text(
            (gx, gy),
            guest_clean,
            font=g_font,
            fill=(255, 215, 0, 255),
            stroke_width=0
        )

    img.save(str(out_path.resolve()), "PNG")
    return str(out_path.resolve())
