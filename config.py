"""
Configuration centrale et constantes de Shorty AI.
Définit les dimensions, templates, styles et dictionnaires multilingues.
"""

from pathlib import Path
from typing import Dict, Any, Set, Tuple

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
BELGIANO_FONT = FONTS_DIR / "BelgianoSerif-Regular.ttf"
MELODRAME_FONT = FONTS_DIR / "RelationshipOfMelodrame.ttf"

# Modèles IA locaux & distants
DEFAULT_WHISPER_MODEL = "small"
DEFAULT_WHISPER_BEAM_SIZE = 5  # 5 = Beam search haute précision, 1 = Greedy search
DEFAULT_GEMINI_MODEL = "gemini-2.5-flash"
MODELS_DIR = Path(__file__).parent / "models"
DEFAULT_YUNET_MODEL = MODELS_DIR / "face_detection_yunet_2023mar.onnx"
if not DEFAULT_YUNET_MODEL.exists():
    DEFAULT_YUNET_MODEL = Path(__file__).parent / "src" / "models" / "face_detection_yunet_2023mar.onnx"

# Petits modèles IA locaux optionnels (100 % CPU, pensés pour PC portable sans GPU CUDA)
DEFAULT_SILERO_VAD_MODEL = MODELS_DIR / "silero_vad.onnx"
DEFAULT_SPEAKER_EMBEDDING_MODEL = MODELS_DIR / "speaker_embedding.onnx"
DEFAULT_SUBJECT_DETECTOR_MODEL = MODELS_DIR / "yolov8n.onnx"

# Durées recommandées par défaut en clipping viral (sauf contrainte contraire d'une campagne)
DEFAULT_CLIP_MIN_DURATION = 12.0
DEFAULT_CLIP_TARGET_MAX_DURATION = 25.0
DEFAULT_CLIP_MAX_DURATION = 30.0
DEFAULT_NARRATIVE_CLIP_MAX_DURATION = 60.0
NARRATIVE_CLIP_GENRES = ("entertainment", "tv_show", "talk_show")

# Encoders vidéo ordonnés par préférence de performance
SUPPORTED_ENCODERS = ["auto", "qsv", "nvenc", "videotoolbox", "cpu"]


# ==============================================================================
# CHARTE GRAPHIQUE & COULEURS OFFICIELLES SHORTY AI
# ==============================================================================
# Jaune signature officiel Shorty AI (#FFBC0D)
OFFICIAL_YELLOW_HEX = "#FFBC0D"
OFFICIAL_YELLOW_RGB = (255, 188, 13)
OFFICIAL_YELLOW_RGBA = (255, 188, 13, 255)
OFFICIAL_YELLOW_ASS = "&H000DBCFF&"        # &HAABBGGRR& (Alpha=00, Blue=0D, Green=BC, Red=FF)
OFFICIAL_YELLOW_ASS_NO_AMP = "&H000DBCFF"  # Format sans esperluette finale

# ==============================================================================
# BIBLIOTHÈQUE DE TEMPLATES DE SOUS-TITRES (ASS)
# ==============================================================================
SUBTITLE_TEMPLATES: Dict[str, Dict[str, Any]] = {
    "editorial": {
        "name": "Éditorial (Hook Émeraude + Corps SF Pro + Héros Rubis 1.6x + Melodrame)",
        "description": "Style officiel signature Shorty AI (styles/editorial.json) : Hook d'accroche Helvetica Bold émeraude #00998A, corps narratif mot-à-mot, Climax internes 1.6x en Rouge Rubis #D62828, et chute Relationship of Melodrame en DIFFÉRENCE.",
        "style_mode": "editorial_hybrid",
    },
    "editorial_cinema": {
        "name": "Éditorial (Alias editorial_cinema)",
        "description": "Alias vers le style editorial (styles/editorial.json).",
        "style_mode": "editorial_hybrid",
    },
    "editorial_hybrid": {
        "name": "Éditorial (Alias editorial_hybrid)",
        "description": "Alias vers le style editorial (styles/editorial.json).",
        "style_mode": "editorial_hybrid",
    },
    "kinetic": {
        "name": "Kinetic (Empilement Cumulatif SF Pro Bold + Yellowtail Script Sans Brillance)",
        "description": "Style avancé d'empilement cumulatif 2-4 lignes (styles/kinetic.json) : uniquement SF Pro Display Bold blanc + Yellowtail Script calligraphique en Rouge (#F20C1A) et Orange (#F57E12) nets sans brillance (zéro glow, zéro italique).",
        "style_mode": "kinetic_stack",
    },
    "kinetic_stack": {
        "name": "Kinetic (Alias kinetic_stack)",
        "description": "Alias direct vers kinetic (styles/kinetic.json).",
        "style_mode": "kinetic_stack",
    },
    "belmar_stack": {
        "name": "Kinetic (Alias belmar_stack)",
        "description": "Alias direct vers kinetic (styles/kinetic.json).",
        "style_mode": "kinetic_stack",
    },
    "motion": {
        "name": "Motion (Typography-in-Motion B-Roll & Lockups Hiérarchiques — Palette Éditoriale)",
        "description": "Style B-Roll Typography-in-Motion (styles/motion.json) : alterne lockups 2 niveaux, barres 4 segments (▪▪▪▪), ghost-fill et cartes B-Roll plein cadre à ombre de fenêtre projetée, ponctuation géante (!/?), inversions Rouge Rubis #D62828 / Crème #EAE6E8 et fenêtre vidéo centrale miniature.",
        "style_mode": "motion_broll",
    },
    "motion_broll": {
        "name": "Motion (Alias motion_broll)",
        "description": "Alias direct vers motion (styles/motion.json).",
        "style_mode": "motion_broll",
    },
    "broll": {
        "name": "Motion (Alias broll)",
        "description": "Alias direct vers motion (styles/motion.json).",
        "style_mode": "motion_broll",
    },
    "typo_broll": {
        "name": "Motion (Alias typo_broll)",
        "description": "Alias direct vers motion (styles/motion.json).",
        "style_mode": "motion_broll",
    },
    "karaoke": {
        "name": "Karaoké Jaune Vif (Hormozi / MrBeast)",
        "description": "Style #1 haute rétention : texte blanc épais avec surbrillance jaune vif mot-à-mot.",
        "style_mode": "karaoke",
        "font_name": "Arial Black",
        "font_size": 54,
        "margin_v": 295,
        "words_per_line": 3,
        "highlight_color": OFFICIAL_YELLOW_ASS,  # Jaune officiel #FFBC0D (&HAABBGGRR&)
        "primary_color": "&H00FFFFFF",     # Blanc pur
        "outline_color": "&H00000000",     # Noir pur
        "outline": 4,
        "shadow": 1,
        "uppercase": True,
        "adaptive_chunking": True,         # Découpage adaptatif selon le rythme et les pauses naturelles
        "pause_threshold": 0.18,           # Silence >= 180ms coupe le bloc pour effacer l'écran pendant les pauses
        "max_words": 3,                    # Maximum 3 mots par groupe
        "max_chunk_duration": 1.2,         # Durée maximale d'un chunk pour éviter l'effet tapis roulant
    },
    "inter_yellow": {
        "name": "Inter Bold Jaune (Sans bordure, aéré -1px, 50% centre)",
        "description": "Style épuré haute rétention : police Inter Bold jaune vif sans bordure avec espacement aéré et naturel (-1px), centré à 50% de hauteur, cadence adaptative 1 à 3 mots.",
        "style_mode": "clean_bold",
        "font_name": "Inter Bold",
        "font_size": 82,
        "spacing": -1,
        "words_per_line": 3,
        "primary_color": OFFICIAL_YELLOW_ASS,  # Jaune officiel #FFBC0D (&HAABBGGRR&)
        "outline_color": "&H00000000",   # Zéro bordure
        "outline": 0,
        "shadow": 0,
        "alignment": 5,                  # 5 = Middle-Center (50% vertical)
        "margin_v": 0,                   # Centré exactement à 50%
        "margin_v_full": 0,
        "margin_v_tri": 0,
        "fixed_margin_v": True,
        "adaptive_chunking": True,       # Découpage adaptatif selon le rythme et micro-pauses
        "max_words": 3,                  # Max 3 mots par groupe
        "pause_threshold": 0.18,         # Pause >= 0.18s isole un mot ou groupe
        "max_chunk_duration": 1.1,       # Durée max avant de renouveler l'affichage
        "uppercase": True,
        "strip_punctuation": False,
    },
    "montserrat_yellow": {
        "name": "Montserrat ExtraBold Jaune (Cadence Adaptative 1-3 Mots)",
        "description": "Style dynamique viral : police Montserrat ExtraBold jaune vif, centré à 50% de hauteur, découpage adaptatif 1 à 3 mots calé sur les pauses et le rythme.",
        "style_mode": "clean_bold",
        "font_name": "Montserrat ExtraBold",
        "font_size": 72,
        "words_per_line": 3,
        "primary_color": OFFICIAL_YELLOW_ASS,  # Jaune officiel #FFBC0D (&HAABBGGRR&)
        "outline_color": "&H00000000",   # Noir pur
        "outline": 4,
        "shadow": 1.5,
        "alignment": 5,                  # 5 = Middle-Center (50% horizontal & 50% vertical)
        "margin_v": 0,                   # Centré exactement à 50%
        "margin_v_full": 0,
        "margin_v_tri": 0,
        "fixed_margin_v": True,
        "adaptive_chunking": True,       # Découpage adaptatif selon le rythme et micro-pauses
        "max_words": 3,                  # Max 3 mots par groupe
        "pause_threshold": 0.18,         # Pause >= 0.18s isole un mot ou groupe
        "max_chunk_duration": 1.1,       # Durée max avant de renouveler l'affichage
        "uppercase": True,
        "strip_punctuation": False,
    },
    "literature": {
        "name": "Littérature Instagram Jaune (Éditorial Serif)",
        "description": "Style soigné Instagram : police Georgia Serif, minuscules naturelles, texte jaune vif.",
        "style_mode": "clean_bold",
        "font_name": "Georgia",
        "font_size": 52,
        "margin_v": 490,
        "words_per_line": 4,
        "primary_color": OFFICIAL_YELLOW_ASS_NO_AMP,  # Jaune officiel #FFBC0D (&HAABBGGRR)
        "outline_color": "&H00000000",
        "outline": 2,
        "shadow": 1,
        "uppercase": False,
    },
    "simple": {
        "name": "Simple Clean Bold (Rubik / Segoe UI)",
        "description": "Texte moderne et lisible, blanc pur avec contour noir.",
        "style_mode": "clean_bold",
        "font_name": "Rubik",
        "font_size": 54,
        "margin_v": 490,
        "words_per_line": 4,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "outline": 3,
        "shadow": 1,
        "uppercase": False,
    },
    "simple_classic": {
        "name": "Simple Classique (Arial Sobre)",
        "description": "Sous-titres discrets et standards en police Arial, minuscules naturelles.",
        "style_mode": "clean_bold",
        "font_name": "Arial",
        "font_size": 48,
        "margin_v": 280,
        "words_per_line": 4,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "outline": 3,
        "shadow": 1,
        "uppercase": False,
    },
    "difference": {
        "name": "Différence Invert (Inter Bold Word-by-Word)",
        "description": "Mode de fusion Différence RGB mot-par-mot en police Inter Bold avec espacement aéré (-2px).",
        "style_mode": "difference",
        "font_name": "Inter Bold",
        "font_size": 200,
        "spacing": -2,
        "margin_v": 670,
        "margin_v_full": 670,
        "margin_v_tri": 490,
        "margin_l": 40,
        "margin_r": 40,
        "wrap_style": 2,
        "fixed_margin_v": True,
        "words_per_line": 1,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color": "&H00000000",
        "outline": 0,
        "shadow": 0,
        "bold": 1,
        "uppercase": False,
        "lowercase": True,
        "strip_punctuation": True,
    },
    "difference_googlesans": {
        "name": "Différence Invert (Google Sans Bold Word-by-Word)",
        "description": "Mode de fusion Différence RGB mot-par-mot en police Google Sans Bold avec espacement aéré (-2px).",
        "style_mode": "difference",
        "font_name": "Google Sans Bold",
        "font_size": 200,
        "spacing": -2,
        "margin_v": 670,
        "margin_v_full": 670,
        "margin_v_tri": 490,
        "margin_l": 40,
        "margin_r": 40,
        "wrap_style": 2,
        "fixed_margin_v": True,
        "words_per_line": 1,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color": "&H00000000",
        "outline": 0,
        "shadow": 0,
        "bold": 1,
        "uppercase": False,
        "lowercase": True,
        "strip_punctuation": True,
    },
    "google_sans": {
        "name": "Google Sans Clean (Aesthetic Reels)",
        "description": "Style cinématique moderne et épuré Reels / Shorts : police Google Sans, minuscules, blanc pur avec ombre portée douce.",
        "style_mode": "clean_bold",
        "font_name": "Google Sans",
        "font_size": 60,
        "margin_v": 750,
        "margin_v_full": 750,
        "margin_v_tri": 490,
        "fixed_margin_v": True,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "outline": 3,
        "shadow": 2.5,
        "uppercase": False,
        "lowercase": True,
        "strip_punctuation": True,
    },
    "gadzhi_yellow": {
        "name": "Iman Gadzhi Jaune (Google Sans Bold 1-2 Mots)",
        "description": "Style podcast Iman Gadzhi : Google Sans Bold 92px jaune officiel #FFBC0D avec ombre portée douce, centré à 50%, cadence intelligente mots courts groupés et mots longs isolés.",
        "style_mode": "clean_bold",
        "font_name": "Google Sans Bold",
        "font_size": 92,
        "spacing": -3,
        "words_per_line": 2,
        "primary_color": OFFICIAL_YELLOW_ASS,  # Jaune officiel #FFBC0D (&HAABBGGRR&)
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "outline": 0,
        "shadow": 2.5,
        "alignment": 2,
        "margin_v": 750,
        "margin_v_full": 750,
        "margin_v_tri": 180,
        "fixed_margin_v": True,
        "wrap_style": 2,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 9,
        "max_chunk_chars": 16,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.1,
        "uppercase": False,
        "strip_punctuation": False,
    },
    "advercase_yellow": {
        "name": "Advercase Jaune (Advercase 92px Jaune Vif)",
        "description": "Style podcast Advercase Jaune : police Advercase 92px jaune officiel #FFBC0D avec ombre portée douce, centré à 50%, cadence intelligente mots courts groupés et mots longs isolés.",
        "style_mode": "clean_bold",
        "font_name": "Advercase Demo",
        "font_size": 92,
        "spacing": -2,
        "words_per_line": 2,
        "primary_color": OFFICIAL_YELLOW_ASS,  # Jaune officiel #FFBC0D (&HAABBGGRR&)
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "outline": 0,
        "shadow": 2.5,
        "alignment": 2,
        "margin_v": 750,
        "margin_v_full": 750,
        "margin_v_tri": 180,
        "fixed_margin_v": True,
        "wrap_style": 2,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 9,
        "max_chunk_chars": 16,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.1,
        "uppercase": False,
        "strip_punctuation": False,
    },
    "gadzhi_white": {
        "name": "Iman Gadzhi Blanc (Inter Bold 1-2 Mots)",
        "description": "Style podcast Iman Gadzhi épuré : Inter Bold 92px blanc pur avec ombre portée douce, centré à 50%, cadence intelligente mots courts groupés et mots longs isolés.",
        "style_mode": "clean_bold",
        "font_name": "Inter Bold",
        "font_size": 92,
        "spacing": -3,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF&",
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "outline": 0,
        "shadow": 2.5,
        "alignment": 2,
        "margin_v": 750,
        "margin_v_full": 750,
        "margin_v_tri": 180,
        "fixed_margin_v": True,
        "wrap_style": 2,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 9,
        "max_chunk_chars": 16,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.1,
        "uppercase": False,
        "strip_punctuation": False,
    },
    "gadzhi_times": {
        "name": "Iman Gadzhi Blanc + Times (Inter Bold & Mots Marquants Times Tombants)",
        "description": "Style podcast éditorial Iman Gadzhi : corps en Inter Bold blanc pur légèrement agrandi (102px), cadence 1-2 mots, avec mots marquants isolés en police Times New Roman grands (190px) avec descente fluide (320ms, 50px), et accroche 3 mots serrée en léger décalage (580px droite / 500px gauche).",
        "style_mode": "clean_bold",
        "font_name": "Inter Bold",
        "font_size": 102,
        "spacing": -3,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF&",
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "outline": 0,
        "shadow": 2.5,
        "alignment": 2,
        "margin_v": 750,
        "margin_v_full": 750,
        "margin_v_tri": 180,
        "fixed_margin_v": True,
        "wrap_style": 2,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 9,
        "max_chunk_chars": 16,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.1,
        "uppercase": False,
        "strip_punctuation": False,
        "accent_font_name": "Times New Roman",
        "accent_bold": False,
        "accent_size": 190,
        "accent_color": "&H00FFFFFF&",
        "accent_alone": True,
        "accent_falling_animation": True,
        "accent_animation_duration": 320,
        "accent_animation_distance": 50,
        "opening_hook_3words": True,
        "opening_hook_font_name": "Times New Roman",
        "opening_hook_font_size": 85,
        "opening_hook_accent_size": 145,
        "rare_accents": True,
        "min_accent_cooldown": 3.0,
        "max_accents_per_15s": 3,
    },
    "inter_white": {
        "name": "Inter Bold Blanc (Iman Gadzhi Style 1-2 Mots)",
        "description": "Style podcast épuré : Inter Bold 92px blanc pur avec ombre portée douce, centré à 50%, cadence intelligente mots courts groupés et mots longs isolés.",
        "style_mode": "clean_bold",
        "font_name": "Inter Bold",
        "font_size": 92,
        "spacing": -3,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF&",
        "outline_color": "&H00000000",
        "back_color": "&H80000000",
        "outline": 0,
        "shadow": 2.5,
        "alignment": 2,
        "margin_v": 750,
        "margin_v_full": 750,
        "margin_v_tri": 180,
        "fixed_margin_v": True,
        "wrap_style": 2,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 9,
        "max_chunk_chars": 16,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.1,
        "uppercase": False,
        "strip_punctuation": False,
    },
    "playfair_pop": {
        "name": "Google Sans Bold + Playfair Display (Mots Marquants Rares Jaune Vif)",
        "description": "Style hybride signature : Google Sans Bold blanc agrandi (160px), lettres élancées et espacement serré (-8px), avec mots marquants rares (~3 en 15s) en police Playfair Display jaune vif sans contour.",
        "style_mode": "clean_bold",
        "font_name": "Google Sans Bold",
        "font_size": 160,
        "spacing": -2,
        "scale_x": 92,
        "scale_y": 112,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF&",
        "outline_color": "&H00000000&",
        "back_color": "&H00000000&",
        "outline": 0,
        "shadow": 0,
        "alignment": 5,
        "alignment_tri": 2,
        "margin_v": 0,
        "margin_v_full": 0,
        "margin_v_tri": 490,
        "fixed_margin_v": True,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 8,
        "max_chunk_chars": 12,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.0,
        "uppercase": False,
        "strip_punctuation": False,
        "accent_font_name": "Playfair Display",
        "accent_bold": False,
        "accent_color": OFFICIAL_YELLOW_ASS,
        "rare_accents": True,
        "min_accent_cooldown": 3.2,
        "max_accents_per_15s": 3,
    },
    "almoneda_pop": {
        "name": "Google Sans Bold + Advercase (Mots Marquants Rares Jaune Vif)",
        "description": "Style hybride signature : Google Sans Bold blanc agrandi (160px), proportions normales (scale 100%), espacement serré (-6px), avec mots marquants rares (~3 en 15s) en police Advercase jaune vif sans contour.",
        "style_mode": "clean_bold",
        "font_name": "Google Sans Bold",
        "font_size": 160,
        "spacing": -2,
        "scale_x": 100,
        "scale_y": 100,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF&",
        "outline_color": "&H00000000&",
        "back_color": "&H00000000&",
        "outline": 0,
        "shadow": 0,
        "alignment": 5,
        "alignment_tri": 2,
        "margin_v": 0,
        "margin_v_full": 0,
        "margin_v_tri": 490,
        "fixed_margin_v": True,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 8,
        "max_chunk_chars": 12,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.0,
        "uppercase": False,
        "strip_punctuation": False,
        "accent_font_name": "Advercase Demo",
        "accent_bold": False,
        "accent_color": OFFICIAL_YELLOW_ASS,
        "rare_accents": True,
        "min_accent_cooldown": 3.2,
        "max_accents_per_15s": 3,
    },
    "almoneda_inter": {
        "name": "Inter Bold + Advercase (Mots Marquants Rares Jaune Vif)",
        "description": "Style hybride viral TikTok / Reels : corps en Inter Bold blanc agrandi (160px), proportions normales (scale 100%), espacement serré (-6px), avec mots marquants rares (~3 en 15s) en police Advercase jaune vif sans contour.",
        "style_mode": "clean_bold",
        "font_name": "Inter Bold",
        "font_size": 160,
        "spacing": -2,
        "scale_x": 100,
        "scale_y": 100,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF&",
        "outline_color": "&H00000000&",
        "back_color": "&H00000000&",
        "outline": 0,
        "shadow": 0,
        "alignment": 5,
        "alignment_tri": 2,
        "margin_v": 0,
        "margin_v_full": 0,
        "margin_v_tri": 490,
        "fixed_margin_v": True,
        "adaptive_chunking": True,
        "max_words": 2,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.0,
        "uppercase": False,
        "strip_punctuation": False,
        "accent_font_name": "Advercase Demo",
        "accent_bold": False,
        "accent_color": OFFICIAL_YELLOW_ASS,
        "rare_accents": True,
        "min_accent_cooldown": 3.2,
        "max_accents_per_15s": 3,
    },
    "advercase_pop": {
        "name": "Inter Bold + Advercase (Mots Marquants Rares Jaune Vif)",
        "description": "Style hybride viral TikTok / Reels : corps en Inter Bold blanc agrandi (160px), proportions normales (scale 100%), espacement serré (-6px), avec mots marquants rares (~3 en 15s) en police Advercase jaune vif sans contour.",
        "style_mode": "clean_bold",
        "font_name": "Inter Bold",
        "font_size": 160,
        "spacing": -2,
        "scale_x": 100,
        "scale_y": 100,
        "words_per_line": 2,
        "primary_color": "&H00FFFFFF&",
        "outline_color": "&H00000000&",
        "back_color": "&H00000000&",
        "outline": 0,
        "shadow": 0,
        "alignment": 5,
        "alignment_tri": 2,
        "margin_v": 0,
        "margin_v_full": 0,
        "margin_v_tri": 490,
        "fixed_margin_v": True,
        "adaptive_chunking": True,
        "max_words": 2,
        "max_word_chars_alone": 8,
        "max_chunk_chars": 12,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.0,
        "uppercase": False,
        "strip_punctuation": False,
        "accent_font_name": "Advercase Demo",
        "accent_bold": False,
        "accent_color": OFFICIAL_YELLOW_ASS,
        "rare_accents": True,
        "min_accent_cooldown": 3.2,
        "max_accents_per_15s": 3,
    },
    "belgiano": {
        "name": "Belgiano Serif Élégant (Éditorial & Esthétique)",
        "description": "Style éditorial haut de gamme : police Belgiano Serif, minuscules élégantes, centré à 50% de hauteur, blanc pur avec ombre douce.",
        "style_mode": "clean_bold",
        "font_name": "Belgiano Serif",
        "font_size": 76,
        "spacing": -2,
        "words_per_line": 3,
        "primary_color": "&H00FFFFFF",
        "outline_color": "&H00000000",
        "outline": 0,
        "shadow": 1,
        "alignment": 5,
        "margin_v": 0,
        "fixed_margin_v": True,
        "adaptive_chunking": True,
        "max_words": 3,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.2,
        "uppercase": False,
        "strip_punctuation": False,
    },
    "melodrame": {
        "name": "Melodrame Script Expressif (Calligraphie & Émotion)",
        "description": "Style calligraphique manuscrit : police Relationship of Melodrame, minuscules cursives naturelles, jaune vif officiel sans bordure.",
        "style_mode": "clean_bold",
        "font_name": "Relationship of Melodrame",
        "font_size": 92,
        "spacing": 0,
        "words_per_line": 2,
        "primary_color": OFFICIAL_YELLOW_ASS,
        "outline_color": "&H00000000",
        "outline": 0,
        "shadow": 1,
        "alignment": 5,
        "margin_v": 0,
        "fixed_margin_v": True,
        "adaptive_chunking": True,
        "max_words": 2,
        "pause_threshold": 0.18,
        "max_chunk_duration": 1.0,
        "uppercase": False,
        "strip_punctuation": False,
    },
    "none": {
        "name": "Aucun sous-titre (désactivé)",
        "description": "N'ajoute aucun sous-titre supplémentaire (idéal pour vidéos déjà sous-titrées ou clippers).",
        "style_mode": "none",
    },
}

# Déclaration déclarative des alias de templates (élimine ~500 lignes de duplication)
_SUBTITLE_TEMPLATE_ALIASES: Dict[str, Tuple[str, Dict[str, Any]]] = {
    "inter": ("inter_yellow", {}),
    "montserrat": ("montserrat_yellow", {}),
    "difference_inter": ("difference", {}),
    "advercase": ("advercase_yellow", {
        "alias_of": "advercase_yellow",
        "name": "Advercase Jaune (Alias officiel)",
        "description": "Alias direct vers advercase_yellow.",
    }),
    "inter_times": ("gadzhi_times", {}),
    "gadzhi_editorial": ("gadzhi_times", {}),
    "iman_times": ("gadzhi_times", {}),
    "google_sans_playfair": ("playfair_pop", {
        "description": "Style hybride signature : Google Sans Bold blanc agrandi (160px), lettres élancées et espacement aéré (-2px), avec mots marquants rares (~3 en 15s) en police Playfair Display jaune vif sans contour.",
    }),
    "google_sans_advercase": ("almoneda_pop", {}),
    "google_sans_almoneda": ("almoneda_pop", {}),
    "almoneda_mix": ("almoneda_pop", {}),
    "almonade_pop": ("almoneda_pop", {}),
    "almonade_googlesans": ("almoneda_pop", {}),
    "advercase_googlesans": ("almoneda_pop", {}),
    "inter_advercase": ("almoneda_inter", {}),
    "inter_pop": ("almoneda_inter", {}),
    "advercase_mix": ("advercase_pop", {}),
}
for _alias_name, (_base_name, _overrides) in _SUBTITLE_TEMPLATE_ALIASES.items():
    SUBTITLE_TEMPLATES[_alias_name] = {**SUBTITLE_TEMPLATES[_base_name], **_overrides}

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

