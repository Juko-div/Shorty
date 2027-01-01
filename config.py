"""
Configuration centrale et constantes de Shorty AI.
Définit les dimensions, templates, styles et dictionnaires multilingues.
"""

from pathlib import Path
from typing import Dict, Set

VERSION = "2.0.0"

# Dimensions vidéo cibles (Format vertical 9:16 standard TikTok / Shorts / Reels)
CANVAS_WIDTH = 1080
CANVAS_HEIGHT = 1920

# Tri-Zone standard (format signature Shorty)
TOP_BAND_HEIGHT = 420
CENTER_SQUARE_SIZE = 1080
BOTTOM_BAND_HEIGHT = 420

# Répertoires par défaut du projet
DEFAULT_INPUT_DIR = Path("input")
DEFAULT_OUTPUT_DIR = Path("output")
DEFAULT_TEMP_DIR = Path("temp")
DEFAULT_EXPERIMENTS_DIR = Path("experiments")
DEFAULT_EXPERIMENTS_INPUT_DIR = Path("experiments/inputs")
DEFAULT_PREVIEWS_DIR = Path("experiments/previews")

# Polices par défaut
FONTS_DIR = Path(__file__).parent / "assets" / "fonts"
DEFAULT_TITLE_FONT = FONTS_DIR / "Advercase-Bold.otf"
DEFAULT_CAPTIONS = "duo"  # Choisi par l'utilisateur le 31 décembre 2026 : deux mots à la fois, sur une grande ombre douce.
BELGIANO_FONT = FONTS_DIR / "BelgianoSerif-Regular.ttf"
MELODRAME_FONT = FONTS_DIR / "RelationshipOfMelodrame.ttf"

# Modèles IA locaux & distants
DEFAULT_WHISPER_MODEL = "small"
DEFAULT_WHISPER_BEAM_SIZE = 5  # 5 = Beam search haute précision, 1 = Greedy search
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
MODELS_DIR = Path(__file__).parent / "models"
DEFAULT_YUNET_MODEL = MODELS_DIR / "face_detection_yunet_2023mar.onnx"

# Encoders vidéo ordonnés par préférence de performance
SUPPORTED_ENCODERS = ["auto", "qsv", "nvenc", "videotoolbox", "cpu"]


# ==============================================================================
# CHARTE GRAPHIQUE & COULEURS OFFICIELLES SHORTY AI
# ==============================================================================
# Jaune signature officiel Shorty AI (#FFBC0D)
OFFICIAL_YELLOW_HEX = "#FFBC0D"
OFFICIAL_YELLOW_RGB = (255, 188, 13)
OFFICIAL_YELLOW_RGBA = (255, 188, 13, 255)

# ==============================================================================
# DICTIONNAIRES MULTILINGUES DE MOTS SUSPENDUS (BOUNDARY SNAPPER)
# ==============================================================================
# Mots de liaison ou d'hésitation qui ne doivent JAMAIS terminer un Short.
DANGLING_WORDS_BY_LANG: Dict[str, Set[str]] = {
    "en": {
        "and", "but", "or", "so", "because", "like", "with", "that", "which",
        "if", "when", "to", "at", "for", "in", "on", "the", "a", "an", "my",
        "your", "his", "her", "their", "our", "its", "it's", "i'm", "you're",
        "we're", "they're", "as", "than", "then", "just", "only", "about",
        "into", "through", "during", "before", "after", "above", "below",
        "from", "up", "down", "out", "off", "over", "under",
        "further", "once", "who", "whom", "whose", "why", "how", "what",
        "where", "well", "oh", "um", "uh", "yeah", "yes", "no", "is", "are",
        "was", "were", "be", "been", "being", "have", "has", "had", "do", "does", "did"
    },
    "fr": {
        "et", "mais", "ou", "donc", "or", "ni", "car", "parce", "que", "qui",
        "quoi", "dont", "où", "si", "quand", "lorsque", "puisque", "comme",
        "le", "la", "les", "un", "une", "des", "du", "de", "d'", "au", "aux",
        "mon", "ton", "son", "notre", "votre", "leur", "mes", "tes", "ses",
        "nos", "vos", "leurs", "ce", "cet", "cette", "ces", "c'", "j'", "t'",
        "s'", "m'", "n'", "l'", "qu'", "dans", "sur", "sous", "avec", "sans",
        "pour", "par", "en", "vers", "chez", "pendant", "avant", "après",
        "entre", "derrière", "devant", "est", "sont", "était", "étaient",
        "être", "avoir", "ai", "as", "a", "avons", "avez", "ont", "euh",
        "hum", "ouais", "bah", "bon", "alors", "genre", "voilà", "quoi"
    },
    "es": {
        "y", "e", "ni", "o", "u", "pero", "mas", "sino", "porque", "que",
        "cual", "quien", "cuyo", "donde", "cuando", "como", "si", "aunque",
        "el", "la", "los", "las", "un", "una", "unos", "unas", "de", "del",
        "a", "al", "en", "con", "sin", "por", "para", "mi", "tu", "su",
        "nuestro", "vuestro", "este", "esta", "estos", "estas", "es", "son",
        "era", "eran", "eh", "ah", "bueno", "pues", "o sea"
    },
    "de": {
        "und", "aber", "oder", "denn", "weil", "dass", "wenn", "als", "ob",
        "der", "die", "das", "ein", "eine", "einer", "eines", "einem", "einen",
        "in", "an", "auf", "für", "mit", "von", "zu", "aus", "bei", "nach",
        "über", "unter", "vor", "zwischen", "mein", "dein", "sein", "ihr",
        "unser", "euer", "ist", "sind", "war", "waren", "äh", "ähm", "ja", "nein"
    }
}

# Dictionnaire global combiné pour une détection infaillible quelle que soit la langue
ALL_DANGLING_WORDS: Set[str] = set()
for lang_words in DANGLING_WORDS_BY_LANG.values():
    ALL_DANGLING_WORDS.update(lang_words)

# ==============================================================================
# DICTIONNAIRES DE DÉMARRAGES PARASITES / HÉSITATIONS (THROAT-CLEARING)
# ==============================================================================
# Mots et tics de langage qui ne doivent JAMAIS constituer le premier mot d'un Short.
# Permet de démarrer le clip directement sur le mot d'attaque / keyword d'enjeu à 0.00s.
THROAT_CLEARING_WORDS_BY_LANG: Dict[str, Set[str]] = {
    "en": {
        "so", "yeah", "yes", "well", "like", "just", "that", "right", "um", "uh",
        "oh", "okay", "ok", "alright", "basically", "and", "or", "plus", "now",
        "see", "look", "listen", "anyway"
    },
    "fr": {
        "euh", "hum", "bah", "bon", "alors", "donc", "genre", "voilà", "ouais", "oui",
        "du", "coup", "en", "fait", "gros", "tu", "sais", "écoute", "regarde", "bref"
    },
    "es": {
        "eh", "ah", "bueno", "pues", "sea", "entonces", "como", "sabes", "mira", "oye"
    },
    "de": {
        "äh", "ähm", "ja", "also", "na", "weißt", "schau", "hör"
    }
}

ALL_THROAT_CLEARING_WORDS: Set[str] = set()
for lang_words in THROAT_CLEARING_WORDS_BY_LANG.values():
    ALL_THROAT_CLEARING_WORDS.update(lang_words)

