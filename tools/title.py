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
from PIL import Image, ImageDraw, ImageFont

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

def get_bold_font(size: int = 44, font_path: Optional[str | Path] = None) -> ImageFont.FreeTypeFont:
    """Charge en priorité Advercase-Bold (ou Inter-Bold / polices système en fallback)."""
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

    # 1. Priorité absolue : Advercase-Bold officiel dans assets/fonts/
    repo_advercase = DEFAULT_TITLE_FONT if DEFAULT_TITLE_FONT.exists() else (Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Advercase-Bold.otf")
    if repo_advercase.exists():
        try:
            return ImageFont.truetype(str(repo_advercase), size)
        except Exception:
            pass

    # 1b. Advercase-Regular
    repo_advercase_reg = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Advercase-Regular.otf"
    if repo_advercase_reg.exists():
        try:
            return ImageFont.truetype(str(repo_advercase_reg), size)
        except Exception:
            pass

    # 1c. Inter-Bold
    repo_inter = Path(__file__).resolve().parent.parent / "assets" / "fonts" / "Inter-Bold.ttf"
    if repo_inter.exists():
        try:
            return ImageFont.truetype(str(repo_inter), size)
        except Exception:
            pass

    # 2. Répertoires standards de l'OS (polices grasses système)
    candidate_paths: List[str] = [
        # Inter installée dans le système
        "C:/Windows/Fonts/Inter-Bold.ttf",
        "/usr/share/fonts/truetype/inter/Inter-Bold.ttf",
        "/Library/Fonts/Inter-Bold.ttf",
        # Windows fallbacks
        "C:/Windows/Fonts/ariblk.ttf",    # Arial Black
        "C:/Windows/Fonts/arialbd.ttf",   # Arial Bold
        "C:/Windows/Fonts/segoeuib.ttf",  # Segoe UI Bold
        "C:/Windows/Fonts/impact.ttf",    # Impact
        # Linux fallbacks
        "/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf",
        "/usr/share/fonts/truetype/liberation/LiberationSans-Bold.ttf",
        "/usr/share/fonts/TTF/DejaVuSans-Bold.ttf",
        # macOS fallbacks
        "/System/Library/Fonts/Supplemental/Arial Black.ttf",
        "/System/Library/Fonts/Supplemental/Arial Bold.ttf",
        "/Library/Fonts/Arial Bold.ttf"
    ]

    for fp in candidate_paths:
        if os.path.exists(fp):
            try:
                return ImageFont.truetype(fp, size)
            except Exception:
                pass

    try:
        return ImageFont.truetype("Arial", size)
    except Exception:
        pass

    return ImageFont.load_default()


def extract_title_keywords(title: str, guest_text: Optional[str] = None) -> List[str]:
    """
    Extrait intelligemment le ou les mots-clés principaux d'un titre de vidéo hook :
    - Un chiffre / nombre / pourcentage / montant (ex: 10, 5, 1000$)
    - Un mot ou groupe de mots avec point d'exclamation (ex: FREEDOM!, CHOC!)
    - Le sujet principal / prédicat terminal (ex: SALTY LIQUORICE, THEME SONG, STRATEGY, CHAMPION)
    """
    if not title:
        return []

    words = title.strip().split()
    if not words:
        return []

    clean_words = [re.sub(r"[^\w]", "", w).upper() for w in words]

    # 1. Détection prioritaire : Présence d'un chiffre
    digit_words = [words[i] for i, cw in enumerate(clean_words) if any(c.isdigit() for c in cw)]
    if digit_words:
        return digit_words

    # 2. Détection d'exclamation
    excl_words = [w for w in words if "!" in w]
    if excl_words:
        return excl_words

    # 3. Mots du nom de l'invité à exclure pour éviter la redondance avec le badge
    guest_words = set()
    if guest_text:
        guest_words = {re.sub(r"[^\w]", "", gw).upper() for gw in guest_text.split() if len(gw) > 2}

    # 4. Identification des mots porteurs de contenu sémantique
    content_indices = [
        i for i, cw in enumerate(clean_words)
        if cw and cw not in STOP_WORDS and cw not in guest_words
    ]
    if not content_indices:
        content_indices = [i for i, cw in enumerate(clean_words) if cw and cw not in STOP_WORDS]
    if not content_indices:
        return [words[-1]]

    # 5. Regroupement en grappes contiguës (syntagmes nominaux / sujets composés)
    clusters = []
    curr = [content_indices[0]]
    for idx in content_indices[1:]:
        if idx == curr[-1] + 1:
            curr.append(idx)
        else:
            clusters.append(curr)
            curr = [idx]
    clusters.append(curr)

    # Dans les titres viraux YouTube/TikTok, le sujet fort ou le punchline se trouve
    # en position finale (dernier cluster). Si un cluster composé existe, on le priorise.
    best_cluster = clusters[-1]
    for cl in reversed(clusters):
        if len(cl) >= 2:
            best_cluster = cl
            break

    # Plafonnement à 3 mots maximum pour un impact visuel percutant
    if len(best_cluster) > 3:
        best_cluster = best_cluster[-3:]

    return [words[i] for i in best_cluster]


def format_title_casing(text: str) -> str:
    """
    Formate un titre en casse éditoriale moderne (Title Case soigné)
    au lieu de forcer du 100% TOUT-MAJUSCULE.
    Préserve les acronymes, montants et chiffres ($4.5M, $100M, 9-to-5, CEO, WWE, GPA, etc.).
    """
    if not text:
        return ""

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


def wrap_text_by_pixels(
    words: List[str],
    font: ImageFont.FreeTypeFont,
    draw: ImageDraw.ImageDraw,
    max_pixel_width: float
) -> List[str]:
    """Découpe une liste de mots en lignes de sorte qu'aucune ligne ne dépasse max_pixel_width."""
    if not words:
        return []
    space_w = draw.textlength(" ", font=font)
    lines = []
    cur_line = []
    cur_w = 0.0
    for w in words:
        w_w = draw.textlength(w, font=font)
        needed = w_w if not cur_line else cur_w + space_w + w_w
        if needed <= max_pixel_width:
            cur_line.append(w)
            cur_w = needed
        else:
            if cur_line:
                lines.append(" ".join(cur_line))
            cur_line = [w]
            cur_w = w_w
    if cur_line:
        lines.append(" ".join(cur_line))
    return lines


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
    uppercase: Optional[bool] = None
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
            w += measure_token_width(t, is_em, f, draw, em_size)
        return w

    # ==============================================================================
    # RÈGLE D'OR UTILISATEUR :
    # 1. Même taille (52px), même espacement et même marge d'origine (60px) si le titre
    #    peut tenir sur 2 lignes (ou 1 ligne si court).
    # 2. C'est uniquement si ça ne peut PAS tenir sur 2 lignes qu'on réduit légèrement
    #    la marge (35px), puis la taille de police (48, 44, 40, 36) et l'espacement.
    # ==============================================================================
    chosen_font = None
    chosen_lines = None
    chosen_size = 52
    chosen_line_spacing = max(12, int(52 * 0.20))

    # --- ÉTAPE 1 : Test avec la taille standard (52px) et la marge d'origine (960px) ---
    f_orig = get_bold_font(52, font_path=font_path)
    em_sz_orig = int(52 * 1.05)
    sp_w_orig = draw.textlength(" ", font=f_orig)

    # 1a. Si le titre tient sur 1 ligne avec la marge d'origine (960px) ou réduite (1010px), le faire (zéro forçage inutile sur 2 lignes)
    w_all_orig = calc_tokens_width(tokens, f_orig, em_sz_orig, sp_w_orig)
    if w_all_orig <= max_w_default:
        chosen_font = f_orig
        chosen_lines = [tokens]
        chosen_size = 52
    elif w_all_orig <= max_w_reduced:
        chosen_font = f_orig
        chosen_lines = [tokens]
        chosen_size = 52

    # 1b. Vérifier si le titre tient sur 2 lignes équilibrées à 52px avec la marge d'origine (960px)
    if chosen_lines is None:
        valid_splits_orig = []
        for split_idx in range(1, len(tokens)):
            l1 = tokens[:split_idx]
            l2 = tokens[split_idx:]
            if all(is_em for _, is_em in l2) or all(is_em for _, is_em in l1):
                continue
            w1 = calc_tokens_width(l1, f_orig, em_sz_orig, sp_w_orig)
            w2 = calc_tokens_width(l2, f_orig, em_sz_orig, sp_w_orig)
            if w1 <= max_w_default and w2 <= max_w_default:
                valid_splits_orig.append((abs(w1 - w2), [l1, l2]))

        if valid_splits_orig:
            valid_splits_orig.sort(key=lambda x: x[0])
            chosen_font = f_orig
            chosen_lines = valid_splits_orig[0][1]
            chosen_size = 52

    # --- ÉTAPE 2 : Si impossible à 52px / marge d'origine, adapter pour gagner de la place ---
    if chosen_lines is None:
        # 2a. Peut-il tenir à 52px en réduisant légèrement la marge (1010px au lieu de 960px) ?
        valid_splits_m35 = []
        for split_idx in range(1, len(tokens)):
            l1 = tokens[:split_idx]
            l2 = tokens[split_idx:]
            if all(is_em for _, is_em in l2) or all(is_em for _, is_em in l1):
                continue
            w1 = calc_tokens_width(l1, f_orig, em_sz_orig, sp_w_orig)
            w2 = calc_tokens_width(l2, f_orig, em_sz_orig, sp_w_orig)
            if w1 <= max_w_reduced and w2 <= max_w_reduced:
                valid_splits_m35.append((abs(w1 - w2), [l1, l2]))

        if valid_splits_m35:
            valid_splits_m35.sort(key=lambda x: x[0])
            chosen_font = f_orig
            chosen_lines = valid_splits_m35[0][1]
            chosen_size = 52
        else:
            # 2b. Réduction progressive de la taille de police et de l'espacement
            candidate_sizes = [48, 44, 40, 36]
            for fs in candidate_sizes:
                f_cand = get_bold_font(fs, font_path=font_path)
                em_sz_cand = int(fs * 1.05)
                sp_w_cand = draw.textlength(" ", font=f_cand)

                # Tester d'abord avec la marge normale (960px), puis avec la marge réduite (1010px)
                for max_w in [max_w_default, max_w_reduced]:
                    valid_splits = []
                    for split_idx in range(1, len(tokens)):
                        l1 = tokens[:split_idx]
                        l2 = tokens[split_idx:]
                        if all(is_em for _, is_em in l2) or all(is_em for _, is_em in l1):
                            continue
                        w1 = calc_tokens_width(l1, f_cand, em_sz_cand, sp_w_cand)
                        w2 = calc_tokens_width(l2, f_cand, em_sz_cand, sp_w_cand)
                        if w1 <= max_w and w2 <= max_w:
                            valid_splits.append((abs(w1 - w2), [l1, l2]))

                    if valid_splits:
                        valid_splits.sort(key=lambda x: x[0])
                        chosen_font = f_cand
                        chosen_lines = valid_splits[0][1]
                        chosen_size = fs
                        chosen_line_spacing = max(10, int(fs * 0.18))
                        break

                if chosen_lines is not None:
                    break

    # --- ÉTAPE 3 : Fallback de sécurité ultime (titre exceptionnellement long) ---
    if chosen_lines is None:
        chosen_size = 36
        chosen_font = get_bold_font(chosen_size, font_path=font_path)
        em_sz = int(chosen_size * 1.05)
        sp_w = draw.textlength(" ", font=chosen_font)
        chosen_line_spacing = max(10, int(36 * 0.18))
        valid_splits = []
        for split_idx in range(1, len(tokens)):
            l1 = tokens[:split_idx]
            l2 = tokens[split_idx:]
            if all(is_em for _, is_em in l2) or all(is_em for _, is_em in l1):
                continue
            w1 = calc_tokens_width(l1, chosen_font, em_sz, sp_w)
            w2 = calc_tokens_width(l2, chosen_font, em_sz, sp_w)
            valid_splits.append((max(w1, w2), abs(w1 - w2), [l1, l2]))
        if valid_splits:
            valid_splits.sort(key=lambda x: (x[0], x[1]))
            chosen_lines = valid_splits[0][2]
        else:
            mid = max(1, len(tokens) // 2)
            chosen_lines = [tokens[:mid], tokens[mid:]]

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
    kw_col = keyword_color or OFFICIAL_YELLOW_RGBA  # Jaune officiel #FFBC0D (255, 188, 13, 255) / Keyword
    white_col = (255, 255, 255, 255)              # Blanc pur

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
                t_w = draw.textlength(t, font=font)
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
        start_y = 240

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
            else:
                text_y = current_y + (lh - (bbox_sample[3] - bbox_sample[1])) // 2
                draw.text(
                    (token_x, text_y),
                    t,
                    font=font,
                    fill=col,
                    stroke_width=2,
                    stroke_fill=(0, 0, 0, 240)
                )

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
