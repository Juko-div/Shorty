"""
Module de gestion et de rendu des Émojis Apple (iOS) pour Shorty AI.
Fournit le découpage unicode, la conversion en codes hexadécimaux,
le téléchargement/mise en cache locale des PNG Apple haute résolution (160x160),
et les primitives de mesure et de rendu pour Pillow.
"""

import os
import re
import urllib.request
from pathlib import Path
from typing import Optional, List, Tuple
from PIL import Image, ImageDraw, ImageFont

# Dossier local de stockage des émojis Apple
EMOJIS_DIR = Path(__file__).resolve().parent.parent / "assets" / "emojis" / "apple"

# Regex Unicode robuste couvrant tous les blocs d'émojis standard
# Y compris les émoticônes, pictogrammes, symboles, dingbats et séquences ZWJ
EMOJI_REGEX = re.compile(
    r"("
    r"[\U0001F600-\U0001F64F]"  # Emoticons
    r"|[\U0001F300-\U0001F5FF]"  # Misc Symbols and Pictographs
    r"|[\U0001F680-\U0001F6FF]"  # Transport and Map Symbols
    r"|[\U0001F1E0-\U0001F1FF]"  # Regional Indicator Symbols (Flags)
    r"|[\U0001F900-\U0001F9FF]"  # Supplemental Symbols and Pictographs
    r"|[\U0001FA70-\U0001FAFF]"  # Symbols and Pictographs Extended-A
    r"|[\U00002702-\U000027B0]"  # Dingbats
    r"|[\U000024C2-\U0001F251]"  # Enclosed Characters
    r"|[\U00002600-\U000026FF]"  # Miscellaneous Symbols (⚡, ⚠️, etc.)
    r"|[\U000020D0-\U000020FF]"  # Combining Diacritical Marks for Symbols
    r"|[\U00002B00-\U00002BFF]"  # Miscellaneous Symbols and Arrows
    r")"
)

def is_emoji(text: str) -> bool:
    """Retourne True si la chaîne contient uniquement un ou des émojis."""
    if not text:
        return False
    # Vérifie si le texte est entièrement composé de caractères emoji ou sélecteurs de variation
    cleaned = text.replace("\ufe0f", "").replace("\u200d", "").strip()
    if not cleaned:
        return False
    return bool(EMOJI_REGEX.fullmatch(cleaned)) or all(bool(EMOJI_REGEX.match(c)) for c in cleaned)

def char_to_hex(char_seq: str) -> str:
    """Convertit une séquence de caractères émojis en nom hexadécimal standard (ex: 🔥 -> 1f525)."""
    # Exclure le sélecteur de variation fe0f pour la recherche primaire
    codepoints = [f"{ord(c):x}" for c in char_seq if ord(c) != 0xfe0f]
    return "-".join(codepoints).lower()

def char_to_hex_full(char_seq: str) -> str:
    """Convertit avec les sélecteurs de variation (ex: 26a0-fe0f)."""
    codepoints = [f"{ord(c):x}" for c in char_seq]
    return "-".join(codepoints).lower()

def apple_emoji_paths(emoji_char: str) -> tuple[Path, Path]:
    return (
        EMOJIS_DIR / f"{char_to_hex(emoji_char)}.png",
        EMOJIS_DIR / f"{char_to_hex_full(emoji_char)}.png",
    )


def get_apple_emoji_image(
    emoji_char: str, target_size: int, *, allow_download: bool = True
) -> Optional[Image.Image]:
    """
    Récupère l'image PNG officielle Apple (iOS) pour un émoji donné,
    redimensionnée avec antialiasing Lanczos à la taille cible (target_size x target_size).
    Télécharge et met en cache localement le PNG 160x160 si nécessaire.
    """
    if not emoji_char:
        return None


    local_file, local_file_full = apple_emoji_paths(emoji_char)

    target_path = None
    if local_file.exists():
        target_path = local_file
    elif local_file_full.exists():
        target_path = local_file_full
    elif allow_download:
        EMOJIS_DIR.mkdir(parents=True, exist_ok=True)
        hex_code = local_file.stem
        hex_code_full = local_file_full.stem
        # Téléchargement à la demande depuis le dépôt de référence iamcal/emoji-data (Apple 160x160)
        urls = [
            f"https://raw.githubusercontent.com/iamcal/emoji-data/master/img-apple-160/{hex_code}.png",
            f"https://raw.githubusercontent.com/iamcal/emoji-data/master/img-apple-160/{hex_code_full}.png",
            f"https://cdn.jsdelivr.net/npm/emoji-datasource-apple@15.1.2/img/apple/64/{hex_code}.png",
            f"https://cdn.jsdelivr.net/npm/emoji-datasource-apple@15.1.2/img/apple/64/{hex_code_full}.png"
        ]

        for u in urls:
            try:
                req = urllib.request.Request(u, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
                with urllib.request.urlopen(req, timeout=4) as resp:
                    if resp.status == 200:
                        data = resp.read()
                        save_p = local_file if hex_code in u else local_file_full
                        save_p.write_bytes(data)
                        target_path = save_p
                        break
            except Exception:
                continue

    if target_path and target_path.exists():
        try:
            im = Image.open(target_path).convert("RGBA")
            if im.size != (target_size, target_size):
                im = im.resize((target_size, target_size), Image.Resampling.LANCZOS)
            return im
        except Exception:
            return None

    return None

def split_title_tokens(text: str) -> List[Tuple[str, bool]]:
    """
    Découpe une chaîne en jetons textuels et jetons émojis.
    Retourne une liste de tuples : [(token, is_emoji), ...]
    Garantit que les mots et les émojis adjacents sont proprement dissociés pour le rendu.
    """
    if not text:
        return []

    tokens: List[Tuple[str, bool]] = []
    # Découpage par espaces
    parts = text.strip().split()
    for p in parts:
        # Découpe les émojis éventuellement collés au mot (ex: "Failure🔥" -> "Failure", "🔥")
        sub_pieces = [sp for sp in EMOJI_REGEX.split(p) if sp]
        for sp in sub_pieces:
            if is_emoji(sp):
                tokens.append((sp, True))
            else:
                tokens.append((sp, False))

    return tokens

def measure_token_width(
    token: str,
    is_em: bool,
    font: ImageFont.FreeTypeFont,
    draw: ImageDraw.ImageDraw,
    emoji_size: int
) -> float:
    """Mesure la largeur précise en pixels d'un token (mot ou émoji Apple)."""
    if is_em:
        return float(emoji_size)
    return draw.textlength(token, font=font)
