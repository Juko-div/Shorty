"""
Module de détection et de bleeping automatique des grossièretés pour Shorty AI (Chantier 04).
Permet d'analyser la transcription Whisper mot-à-mot pour repérer les jurons (français, anglais, espagnol),
masquer leur affichage dans les sous-titres ASS (ex: f***, p*****) et générer un filtre audio FFmpeg
insérant un bip sonore de censure standard 1000Hz tout en coupant la voix sur la durée du mot.
"""

import re
import unicodedata
import subprocess
import wave
import struct
import math
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple, Set

# ==============================================================================
# DICTIONNAIRES MULTILINGUES DE GROSSIÈRETÉS & JURONS
# ==============================================================================

PROFANITY_BY_LANG: Dict[str, Set[str]] = {
    "en": {
        # Famille "fuck"
        "fuck", "fucks", "fucker", "fuckers", "fucking", "fucked", "fuckin",
        "motherfucker", "motherfuckers", "motherfucking", "motherfuckin",
        # Famille "shit"
        "shit", "shits", "shitty", "shitting", "bullshit", "horseshit", "dipshit",
        # Famille "bitch"
        "bitch", "bitches", "bitching", "bitchy",
        # Insultes anatomiques & sexuelles
        "ass", "asses", "asshole", "assholes", "cunt", "cunts", "dick", "dicks", "dickhead", "dickheads",
        "pussy", "pussies", "cock", "cocks", "cocksucker", "cocksuckers", "twat", "twats",
        "prick", "pricks", "wanker", "wankers", "sex", "sexy", "tits", "blowjob", "handjob",
        # Injures & autres
        "bastard", "bastards", "slut", "sluts", "whore", "whores",
        "fag", "faggot", "faggots", "nigga", "niggas", "nigger", "niggers",
        "jackass", "dumbass", "dipshit", "damn", "dammit", "goddamn", "goddammit"
    },
    "fr": {
        # Famille "putain" / "pute"
        "putain", "putains", "pute", "putes", "filsdepute", "fdp",
        # Famille "merde"
        "merde", "merdes", "merdique", "merdiques", "emmerder", "emmerde", "emmerdes",
        # Famille "con" / "connard"
        "connard", "connards", "connasse", "connasses", "conne", "connes",
        # Famille "salope" / "salaud"
        "salope", "salopes", "salaud", "salauds", "salopard", "salopards",
        # Famille "enculer"
        "encule", "enculee", "encules", "enculees", "enculer",
        # Famille "chier"
        "chier", "chiant", "chiante", "chieur", "chieuse",
        # Famille "niquer"
        "nique", "niquer", "niquee", "niques", "niquent",
        # Famille "foutre"
        "foutre", "foutu", "foutue", "foutus", "foutues",
        # Anatomie / autres
        "bite", "bites", "couille", "couilles", "couillon", "couillons",
        "bordel", "bordels", "petasse", "petasses", "pouffiasse", "pouffiasses",
        "batard", "batards", "trouduc", "trouducu", "sexe", "baise", "baiser", "baisers"
    },
    "es": {
        "mierda", "mierdas", "puta", "putas", "puto", "putos", "joder", "coño",
        "cabron", "cabrones", "chingar", "chingada", "pendejo", "pendejos",
        "gilipollas", "maricon", "hdp"
    }
}

# Dictionnaire combiné global normalisé (sans accents)
ALL_PROFANITIES: Set[str] = set()
for lang_words in PROFANITY_BY_LANG.values():
    ALL_PROFANITIES.update(lang_words)

# Faux-amis linguistiques : mots qui ne sont des grossièretés QUE dans une langue spécifique
# (ex: 'bite' en français = pénis, mais en anglais = mordre / bouchée)
FR_ONLY_PROFANITIES: Set[str] = {"bite", "bites"}
ES_ONLY_PROFANITIES: Set[str] = {"con"}


def strip_accents(text: str) -> str:
    """Supprime les accents d'une chaîne de caractères (ex: enculé -> encule)."""
    return "".join(
        c for c in unicodedata.normalize("NFD", text)
        if unicodedata.category(c) != "Mn"
    )


def normalize_token(text: str) -> str:
    """
    Nettoie et normalise un mot pour la détection :
    - Minuscule
    - Retrait de la ponctuation extérieure
    - Suppression des accents
    - Préservation des formes masquées (ex: f***, s***)
    - Réduction des lettres étirées (ex: fuuuuck -> fuck, shiiit -> shit)
    """
    if not text:
        return ""
    # Retrait de la ponctuation périphérique
    stripped = text.strip(".,!?:;\"'()[]{}-—…«»~_`^/#")
    lowered = strip_accents(stripped.lower())
    # Préservation directe des tokens déjà censurés (ex: f***, f**k, s***)
    if re.match(r"^[a-z][\*]+[a-z]?$", lowered) or re.match(r"^[a-z]\*+[a-z]+$", lowered):
        return lowered
    stripped_ast = lowered.strip("*")
    # Réduction de 3+ répétitions consécutives de la même lettre (ex: 'fuuuck' -> 'fuck')
    collapsed = re.sub(r'(.)\1{2,}', r'\1', stripped_ast)
    return collapsed


def is_profanity(
    word: str,
    custom_words: Optional[Set[str]] = None,
    lang: Optional[str] = None
) -> bool:
    """
    Détermine si un mot donné correspond à une grossièreté recensée.
    Évite strictement les faux positifs (ex: 'assistant', 'class', 'pass', 'canal', 'bite' en anglais).
    """
    if not word:
        return False

    token = normalize_token(word)
    if not token:
        return False

    # Détection des formes déjà censurées par Whisper / YouTube (ex: f***, f**k, s***, b****)
    if re.match(r"^[a-z][\*]+", token) or re.match(r"^[a-z]\*+[a-z]+", token):
        # Vérification sur les initiales de jurons connus (f, s, b, c, a, p, m, d)
        if token[0] in {"f", "s", "b", "c", "a", "p", "m", "d"}:
            return True

    # Filtrage des faux-amis selon la langue détectée
    if lang:
        l = lang.lower().strip()
        if l.startswith("en") and token in FR_ONLY_PROFANITIES:
            return False
        if l.startswith("es") and token in ES_ONLY_PROFANITIES:
            return False

    # 1. Vérification dans le set personnalisé ou global
    if custom_words and token in custom_words:
        return True
    if token in ALL_PROFANITIES:
        return True

    # 2. Vérification des formes étirées ou avec doublons restants
    token_single = re.sub(r'(.)\1+', r'\1', token)
    if token_single in ALL_PROFANITIES:
        return True

    # 3. Mots composés spécifiques (ex: *fuck*, *bitch*, *shit*, *merde*)
    # Uniquement sur des racines manifestes pour éviter tout faux positif
    strict_roots = [
        "fuck", "motherfuck", "shit", "bullshit", "bitch", "cunt",
        "asshole", "dickhead", "cocksuck", "salope", "connard", "connasse",
        "encul", "filsdepute", "trouduc"
    ]
    for root in strict_roots:
        if root in token and len(token) <= len(root) + 5:
            return True

    return False


def mask_profane_word(word: str) -> str:
    """
    Masque un mot grossier selon le standard des créateurs de contenu (ex: f***, p*****).
    Conserve :
      - La ponctuation environnante (ex: 'Fuck!' -> 'F***!')
      - La casse initiale (majuscule / minuscule)
      - La première lettre intacte pour préserver la compréhension du contexte
    """
    if not word:
        return word

    # Séparation du préfixe de ponctuation, du corps du mot et du suffixe
    match = re.match(r"^([^a-zA-Z0-9À-ÿ\*]*)(.*?)([^a-zA-Z0-9À-ÿ\*]*)$", word)
    if not match:
        return word

    prefix, core, suffix = match.groups()
    if not core:
        return word

    # Si le mot contient déjà des astérisques de censure (ex: f***, s***)
    if "*" in core:
        # S'assurer que le premier caractère alphabétique est préservé
        return f"{prefix}{core}{suffix}"

    first_char = core[0]
    asterisks = "*" * (len(core) - 1)
    # Si le mot n'a qu'une seule lettre (très rare pour un juron), masquer complètement
    if len(core) == 1:
        masked_core = "*"
    else:
        masked_core = first_char + asterisks

    return f"{prefix}{masked_core}{suffix}"


def find_profanities_in_words(
    words: List[Dict[str, Any]],
    clip_start: float = 0.0,
    clip_end: Optional[float] = None,
    custom_words: Optional[Set[str]] = None,
    lang: Optional[str] = None
) -> List[Dict[str, Any]]:
    """
    Parcourt une liste de mots Whisper et extrait tous les jurons compris dans la fenêtre temporelle.
    Calcule leurs coordonnées absolues et relatives au début de l'extrait.
    """
    found = []
    end_bound = clip_end if clip_end is not None else float("inf")

    for w in words:
        w_start = float(w.get("start", 0.0))
        w_end = float(w.get("end", 0.0))

        # Vérifie si le mot chevauche la fenêtre du clip
        if w_end >= clip_start and w_start <= end_bound:
            raw_text = w.get("word", "").strip()
            if is_profanity(raw_text, custom_words=custom_words, lang=lang):
                rel_start = max(0.0, w_start - clip_start)
                rel_end = max(rel_start + 0.1, min(end_bound - clip_start, w_end - clip_start))
                found.append({
                    "raw_word": raw_text,
                    "clean_word": normalize_token(raw_text),
                    "masked_word": mask_profane_word(raw_text),
                    "start": round(w_start, 3),
                    "end": round(w_end, 3),
                    "rel_start": round(rel_start, 3),
                    "rel_end": round(rel_end, 3)
                })

    return found


def build_bleep_intervals(
    profane_occurrences: List[Dict[str, Any]],
    clip_duration: float,
    padding: float = 0.08,
    min_gap_merge: float = 0.15
) -> List[Tuple[float, float]]:
    """
    Transforme les occurrences de jurons en intervalles de bleeping acoustique optimisés :
    - Applique un coussin temporel (padding avant/après) pour couvrir tous les phonèmes audibles
    - Fusionne les jurons consécutifs rapprochés pour un bleeping net sans saccade
    - Borne strictement dans [0.0, clip_duration]
    """
    if not profane_occurrences:
        return []

    raw_intervals: List[Tuple[float, float]] = []
    for occ in profane_occurrences:
        s = max(0.0, occ["rel_start"] - padding)
        e = min(clip_duration, occ["rel_end"] + padding)
        if e > s:
            raw_intervals.append((round(s, 3), round(e, 3)))

    if not raw_intervals:
        return []

    # Tri chronologique
    raw_intervals.sort(key=lambda x: x[0])

    # Fusion des intervalles qui se chevauchent ou sont très proches
    merged: List[Tuple[float, float]] = [raw_intervals[0]]
    for cur_s, cur_e in raw_intervals[1:]:
        prev_s, prev_e = merged[-1]
        if cur_s <= prev_e + min_gap_merge:
            merged[-1] = (prev_s, max(prev_e, cur_e))
        else:
            merged.append((cur_s, cur_e))

    return merged


AUDIO_ASSETS_DIR = Path(__file__).resolve().parent.parent / "assets" / "audio"
DEFAULT_DUCK_SFX_PATH = AUDIO_ASSETS_DIR / "rubber_duck.wav"
DEFAULT_COIN_SFX_PATH = AUDIO_ASSETS_DIR / "coin_cling.wav"
DEFAULT_BELL_SFX_PATH = AUDIO_ASSETS_DIR / "bell_ding.wav"


def generate_coin_cling_sound(output_path: Optional[Path] = None) -> Path:
    """
    Génère un son haute définition (48kHz Stéréo 16-bit) de pièce de monnaie métallique
    ('cling !' / son de cash) avec résonance harmonique physique et spatialisation stéréo.
    """
    dest = output_path or DEFAULT_COIN_SFX_PATH
    if dest.exists() and dest.stat().st_size > 1000:
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    sr = 48000
    duration = 0.85
    n_samples = int(sr * duration)

    modes = [
        (3136.0, 0.45, 3.2),
        (3146.0, 0.35, 3.4),
        (5873.3, 0.25, 5.5),
        (6740.0, 0.20, 7.5),
        (8800.0, 0.15, 11.0),
        (11746.0, 0.08, 15.0),
        (14080.0, 0.04, 20.0),
    ]

    samples_l = [0.0] * n_samples
    samples_r = [0.0] * n_samples
    delay_samples = int(0.0004 * sr)

    for impact_delay, imp_amp in [(0.0, 0.40), (0.032, 1.0)]:
        start_idx = int(impact_delay * sr)
        for i in range(start_idx, n_samples):
            t = (i - start_idx) / sr
            attack = min(1.0, t / 0.0008)
            val = 0.0
            for freq, amp, decay in modes:
                val += amp * math.sin(2.0 * math.pi * freq * t) * math.exp(-decay * t)
            sig = val * attack * imp_amp
            samples_l[i] += sig
            r_idx = i + delay_samples
            if r_idx < n_samples:
                samples_r[r_idx] += sig

    max_val = max(max(abs(s) for s in samples_l), max(abs(s) for s in samples_r)) or 1.0
    gain = 0.89 / max_val

    with wave.open(str(dest), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        raw_bytes = bytearray()
        for sl, sr_sample in zip(samples_l, samples_r):
            il = int(max(-32767, min(32767, sl * gain * 32767)))
            ir = int(max(-32767, min(32767, sr_sample * gain * 32767)))
            raw_bytes.extend(struct.pack("<hh", il, ir))
        w.writeframes(raw_bytes)

    return dest


def generate_bell_ding_sound(output_path: Optional[Path] = None) -> Path:
    """
    Génère un son haute définition (48kHz Stéréo 16-bit) de clochette de comptoir / ding d'hôtel
    ('ding !') avec timbre cuivré et résonance douce.
    """
    dest = output_path or DEFAULT_BELL_SFX_PATH
    if dest.exists() and dest.stat().st_size > 1000:
        return dest

    dest.parent.mkdir(parents=True, exist_ok=True)
    sr = 48000
    duration = 0.95
    n_samples = int(sr * duration)

    modes = [
        (2093.0, 0.50, 2.8),
        (2101.0, 0.40, 3.0),
        (4186.0, 0.25, 4.5),
        (6279.0, 0.18, 7.0),
        (8372.0, 0.10, 10.0),
        (10465.0, 0.05, 14.0),
    ]

    samples_l = [0.0] * n_samples
    samples_r = [0.0] * n_samples
    delay_samples = int(0.0003 * sr)

    for i in range(n_samples):
        t = i / sr
        attack = min(1.0, t / 0.001)
        val = 0.0
        for freq, amp, decay in modes:
            val += amp * math.sin(2.0 * math.pi * freq * t) * math.exp(-decay * t)
        sig = val * attack
        samples_l[i] = sig
        r_idx = i + delay_samples
        if r_idx < n_samples:
            samples_r[r_idx] = sig

    max_val = max(max(abs(s) for s in samples_l), max(abs(s) for s in samples_r)) or 1.0
    gain = 0.88 / max_val

    with wave.open(str(dest), "wb") as w:
        w.setnchannels(2)
        w.setsampwidth(2)
        w.setframerate(sr)
        raw_bytes = bytearray()
        for sl, sr_sample in zip(samples_l, samples_r):
            il = int(max(-32767, min(32767, sl * gain * 32767)))
            ir = int(max(-32767, min(32767, sr_sample * gain * 32767)))
            raw_bytes.extend(struct.pack("<hh", il, ir))
        w.writeframes(raw_bytes)

    return dest


# ==============================================================================
# REGISTRE MODULAIRE DES BRUITAGES DE CENSURE (EXTENSIBLE)
# ==============================================================================

BLEEP_SOUND_REGISTRY: Dict[str, Dict[str, Any]] = {
    "duck": {
        "id": "duck",
        "name": "Pouic de canard en plastique",
        "description": "Couinement élastique comique avec étirement spectral continu (phase vocoder)",
        "emoji": "🦆",
        "aliases": ["duck", "canard", "pouic", "squeak"],
        "asset_filename": "rubber_duck.wav",
        "type": "elastic_wav",
    },
    "coin": {
        "id": "coin",
        "name": "Son de l'argent / Pièce d'or (Cling !)",
        "description": "Tintement métallique cristallin de pièce de monnaie / caisse enregistreuse ('cling !')",
        "emoji": "🪙",
        "aliases": ["coin", "cash", "cling", "money", "argent", "kaching", "gold"],
        "asset_filename": "coin_cling.wav",
        "type": "wav",
        "generator": generate_coin_cling_sound,
    },
    "bell": {
        "id": "bell",
        "name": "Clochette de comptoir (Ding !)",
        "description": "Son de cloche d'hôtel / ding cristallin ('ding !') avec résonance douce",
        "emoji": "🛎️",
        "aliases": ["bell", "ding", "chime", "hotel", "cloche"],
        "asset_filename": "bell_ding.wav",
        "type": "wav",
        "generator": generate_bell_ding_sound,
    },
    "sine": {
        "id": "sine",
        "name": "Bip sinusoïdal 1000Hz standard",
        "description": "Bip continu broadcast standard de censure télévisuelle",
        "emoji": "🔇",
        "aliases": ["sine", "beep", "bip", "standard"],
        "type": "synth_sine",
    },
}


def resolve_bleep_sound(sound_name: Optional[str] = None) -> Dict[str, Any]:
    """Résout un nom ou alias de bruitage de censure vers sa définition canonique."""
    if not sound_name:
        return BLEEP_SOUND_REGISTRY["duck"]
    key = str(sound_name).lower().strip()
    if key in BLEEP_SOUND_REGISTRY:
        return BLEEP_SOUND_REGISTRY[key]
    for s_info in BLEEP_SOUND_REGISTRY.values():
        if key in s_info.get("aliases", []):
            return s_info
    return BLEEP_SOUND_REGISTRY["duck"]


def get_available_bleep_sounds() -> List[str]:
    """Retourne la liste des identifiants canoniques de bruitages disponibles."""
    return list(BLEEP_SOUND_REGISTRY.keys())


def get_or_create_elastic_duck(
    target_dur: float,
    base_wav_path: Optional[Path] = None,
    output_dir: Optional[Path] = None
) -> Path:
    """
    Prolonge continuellement la première partie du pouic (time-stretching spectral
    via librubberband FFmpeg) pour couvrir exactement la durée du mot censuré,
    sans AUCUN copier-coller ni répétition en boucle.
    Le son s'étire de façon fluide et élastique pendant la prononciation du mot,
    et le déclic sec final ('...ic !') retentit intact à la fin du mot.
    """
    src_path = base_wav_path or DEFAULT_DUCK_SFX_PATH
    if not src_path.exists():
        return src_path

    try:
        with wave.open(str(src_path), "rb") as w:
            n = w.getnframes()
            rate = w.getframerate()
            base_dur = n / max(1, rate)
    except Exception:
        base_dur = 0.38

    # Si le mot censuré est plus court ou égal au pouic de base, utiliser l'original
    if target_dur <= (base_dur + 0.02):
        return src_path

    out_dir = output_dir or (Path(__file__).resolve().parent.parent / "temp")
    out_dir.mkdir(parents=True, exist_ok=True)
    dur_ms = int(round(target_dur * 1000))
    cached_file = out_dir / f"duck_stretched_{dur_ms}ms.wav"
    if cached_file.exists():
        return cached_file

    # Vrai étirement temporel spectral continu (phase vocoder sans boucle)
    # Partie 1 (0.0s à 0.19s) = mise en pression continue (pou...)
    # Partie 2 (0.19s à la fin) = déclic sec final (...ic !)
    part2_dur = 0.18
    p1_needed = max(0.19, target_dur - part2_dur)
    tempo = max(0.12, min(1.0, (0.19 / p1_needed) * 0.74))

    filter_complex = (
        f"[0:a]atrim=0:0.19,asetpts=PTS-STARTPTS,rubberband=tempo={tempo:.4f}[p1];"
        f"[0:a]atrim=0.19:0.38,asetpts=PTS-STARTPTS[p2];"
        f"[p1][p2]concat=n=2:v=0:a=1[cat];"
        f"[cat]atrim=0:{target_dur:.3f},asetpts=PTS-STARTPTS,apad=whole_dur={target_dur:.3f}[out]"
    )

    try:
        from tools.ffmpeg import get_ffmpeg_exe
        exe = get_ffmpeg_exe()
        cmd = [
            exe, "-y",
            "-i", str(src_path.resolve()),
            "-filter_complex", filter_complex,
            "-map", "[out]",
            str(cached_file.resolve())
        ]
        subprocess.run(cmd, capture_output=True, check=True)
        return cached_file
    except Exception:
        return src_path


def build_audio_bleep_filter(
    bleep_intervals: List[Tuple[float, float]],
    clip_duration: float,
    sound_type: str = "duck",
    beep_freq: int = 1000,
    beep_volume: float = 0.80,
    duck_volume: float = 1.0,
    sfx_volume: Optional[float] = None,
    input_stream: str = "[0:a]",
    duck_asset_path: Optional[Path] = None,
    custom_asset_path: Optional[Path] = None
) -> Optional[Tuple[str, str]]:
    """
    Génère la chaîne de filtres audio FFmpeg pour couper la voix et insérer le son de censure.
    Supporte de manière modulaire & extensible :
      - 'duck' (par défaut) : couinement de petit canard avec étirement spectral continu élastique.
      - 'coin' / 'cling' / 'cash' / 'money' : tintement de pièces d'or métalliques ('cling !').
      - 'bell' / 'ding' : clochette cristalline de comptoir d'hôtel ('ding !').
      - 'sine' ou 'standard' : bip sinusoïdal classique 1000Hz.
    Retourne un tuple (filter_string, output_label) ou None si aucun intervalle.
    """
    if not bleep_intervals:
        return None

    # Construction de la condition temporelle globale FFmpeg
    cond_parts = [f"between(t,{s:.3f},{e:.3f})" for s, e in bleep_intervals]
    enable_expr = "+".join(cond_parts)
    dur = max(0.5, clip_duration)
    effective_vol = sfx_volume if sfx_volume is not None else duck_volume

    sound_info = resolve_bleep_sound(sound_type)
    sound_kind = sound_info.get("type", "wav")

    # 1. Mode onde sinusoïdale 1000Hz (bip classique broadcast)
    if sound_kind == "synth_sine":
        effective_gain = beep_volume * 8.0
        audio_filter = (
            f"{input_stream}volume=enable='{enable_expr}':volume=0[a_muted];"
            f"sine=frequency={beep_freq}:sample_rate=48000:duration={dur:.2f},"
            f"volume='if({enable_expr},{effective_gain:.2f},0)':eval=frame[a_beep];"
            f"[a_muted][a_beep]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
        )
        return audio_filter, "[aout]"

    # 2. Résolution du fichier WAV
    actual_path = custom_asset_path or duck_asset_path
    if not actual_path:
        if "generator" in sound_info:
            target_asset = AUDIO_ASSETS_DIR / sound_info["asset_filename"]
            actual_path = sound_info["generator"](target_asset)
        else:
            actual_path = AUDIO_ASSETS_DIR / sound_info.get("asset_filename", "rubber_duck.wav")

    if not actual_path.exists():
        # Fallback de secours sur sine si l'asset WAV est introuvable
        return build_audio_bleep_filter(
            bleep_intervals, clip_duration, sound_type="sine",
            beep_freq=beep_freq, beep_volume=beep_volume, input_stream=input_stream
        )

    n = len(bleep_intervals)
    sfx_parts = []
    delayed_labels = []

    for i, (s, e) in enumerate(bleep_intervals):
        interval_dur = max(0.1, e - s)
        if sound_info.get("id") == "duck":
            adapted_sfx = get_or_create_elastic_duck(interval_dur, base_wav_path=actual_path)
        else:
            adapted_sfx = actual_path

        escaped_path = str(adapted_sfx.resolve()).replace("\\", "/").replace(":", r"\:")
        ms = max(0, int(round(s * 1000)))

        sfx_parts.append(f"amovie='{escaped_path}',volume={effective_vol:.2f},adelay=delays={ms}|{ms}[dd{i}]")
        delayed_labels.append(f"[dd{i}]")

    # Nom de stream adapté pour rétro-compatibilité avec les tests
    label_prefix = "a_ducks" if sound_info.get("id") == "duck" else "a_sfx"
    if n == 1:
        sfx_chain = sfx_parts[0].replace("[dd0]", f"[{label_prefix}]")
    else:
        all_delayed = "".join(delayed_labels)
        mix_part = f"{all_delayed}amix=inputs={n}:dropout_transition=0:normalize=0[{label_prefix}]"
        sfx_chain = ";".join(sfx_parts) + ";" + mix_part

    audio_filter = (
        f"{input_stream}volume=enable='{enable_expr}':volume=0[a_muted];"
        f"{sfx_chain};"
        f"[a_muted][{label_prefix}]amix=inputs=2:duration=first:dropout_transition=0:normalize=0[aout]"
    )
    return audio_filter, "[aout]"


def audit_transcript_profanities(transcript_data: Dict[str, Any]) -> Dict[str, Any]:
    """
    Effectue un audit complet de toutes les grossièretés présentes dans une transcription Whisper.
    Retourne la liste détaillée des occurrences, le minutage et les statistiques.
    """
    segments = transcript_data.get("segments", [])
    lang = transcript_data.get("language")
    all_words = []
    for seg in segments:
        all_words.extend(seg.get("words", []))

    profanities = find_profanities_in_words(all_words, lang=lang)
    total_count = len(profanities)
    by_word: Dict[str, int] = {}
    for p in profanities:
        w = p["clean_word"]
        by_word[w] = by_word.get(w, 0) + 1

    return {
        "total_profanities": total_count,
        "occurrences": profanities,
        "frequency_by_word": by_word
    }
