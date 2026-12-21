"""
Shorty AI - Moteur « Motion » (Typography-in-Motion B-Roll & Lockups Hiérarchiques).
Module dédié et indépendant des styles editorial et kinetic :
- Utilise strictement la palette de couleurs de styles/editorial.json :
  * Blanc pur (#FFFFFF - base_white)
  * Rouge Rubis (#D62828 - crimson_accent)
  * Émeraude (#00998A - hook_hero)
  * Jaune Tournesol (#FFC300 - handwritten_sunflower)
  * Fond Clair Crème (#EAE6E8 - light_canvas pour les inversions)
- Alternance dynamique haut de gamme :
  1. Scènes Vidéo Talking-Head :
     - Lockups asymétriques 2 niveaux (amorce en petit 52px + mot géant 140-160px)
       avec alignement précis (droite, centre, gauche) et espacement vertical resserré (16px)
     - Glissades cinétiques avec décélération ease-out douce :
       * Glissage de haut en bas (slide_down)
       * Glissage de bas en haut (slide_up / step_drop)
       * Glissage sur le côté (slide_side)
     - Animation clignotement / flicker sur mot d'impact + blanc visuel d'amorce (2 frames)
     - Barres de chargement rythmiques à 4 segments (▪▪▪▪) de 0.12s avant un mot choc
     - Pré-affichage Ghost-Fill (32% d'opacité vers 100% au fil de la voix avec mot héros en jaune tournesol)
     - Étalonnage focus Noir & Blanc contrasté
  2. Cartes B-Roll Motion Graphic Plein Cadre (AUCUNE incrustation vidéo broll_inset) :
     - Fréquence très modérée : pour une vidéo de ~24s, 1 seule séquence B-Roll suffit (3s à 8s sur une phrase clé)
     - Carte B-Roll Rouge Rubis (#D62828) ou Émeraude (#00998A) avec ombre de croisée de fenêtre cinétique (window gobo)
     - Ponctuation architecturale géante (! sur le bord droit ou ? incliné à -28° sur le bord gauche)
     - Inversion instantanée en Carte Claire Crème (#EAE6E8) où texte et ponctuation basculent en Rouge Rubis (#D62828)
"""

import os
import json
import math
import threading
import subprocess
from pathlib import Path
from typing import List, Dict, Any, Optional, Tuple
from PIL import Image, ImageDraw, ImageFont, ImageFilter, ImageOps, ImageEnhance, ImageChops
from tools.ffmpeg import get_ffmpeg_exe

MOTION_STYLE_PATH = Path(__file__).resolve().parents[1] / "styles" / "motion.json"
_MOTION_STYLE_CACHE: Optional[Dict[str, Any]] = None
_MOTION_STYLE_MTIME: Optional[float] = None


def load_motion_style(force_reload: bool = False) -> Dict[str, Any]:
    """Charge et met en cache la charte styles/motion.json."""
    global _MOTION_STYLE_CACHE, _MOTION_STYLE_MTIME
    try:
        mtime = MOTION_STYLE_PATH.stat().st_mtime
    except OSError:
        mtime = None
    if force_reload or _MOTION_STYLE_CACHE is None or mtime != _MOTION_STYLE_MTIME:
        _MOTION_STYLE_CACHE = json.loads(MOTION_STYLE_PATH.read_text(encoding="utf-8"))
        _MOTION_STYLE_MTIME = mtime
    return _MOTION_STYLE_CACHE


# Polices officielles du style Motion
FONT_MOTION_SANS = "assets/fonts/SF-Pro-Display-Bold.otf"
FONT_MOTION_GROTESQUE = "assets/fonts/Helvetica-Bold.ttf"
FONT_MOTION_FALLBACK = "assets/fonts/Roboto-Bold.ttf"

# Palette officielle calquée STRICTEMENT sur styles/editorial.json
COLOR_WHITE = (255, 255, 255, 255)       # #FFFFFF (base_white)
COLOR_CRIMSON = (214, 40, 40, 255)       # #D62828 (crimson_accent)
COLOR_EMERALD = (0, 153, 138, 255)       # #00998A (hook_hero)
COLOR_SUNFLOWER = (255, 195, 0, 255)     # #FFC300 (handwritten_sunflower)
COLOR_LIGHT_BG = (234, 230, 232, 255)    # #EAE6E8 (inversion B-Roll claire)

VALID_SCENE_TYPES = {
    "head_lockup",
    "head_bar_punch",
    "head_flicker_punch",
    "head_ghost",
    "head_fade_sync",
    "head_bw_focus",
    "broll_crimson",
    "broll_light",
    "broll_emerald",
}

STOP_WORDS = {
    "the", "a", "an", "to", "of", "in", "on", "at", "for", "with", "and", "or", "but",
    "is", "are", "was", "were", "be", "been", "so", "if", "that", "this", "it", "as",
    "you", "your", "they", "we", "i", "he", "she", "my", "our", "their", "just", "can",
    "le", "la", "les", "un", "une", "des", "de", "du", "au", "aux", "et", "ou", "mais",
    "est", "sont", "c'est", "ce", "cet", "cette", "je", "tu", "il", "elle", "on", "nous", "vous", "ils"
}


def ease_out_cubic(t: float) -> float:
    """Courbe d'accélération initiale et décélération douce vers la fin (1 - (1 - t)^3)."""
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) ** 3


def ease_out_quad(t: float) -> float:
    """Courbe d'amorti quadratique."""
    t = max(0.0, min(1.0, float(t)))
    return 1.0 - (1.0 - t) ** 2


def validate_motion_plan(plan: Dict[str, Any]) -> Dict[str, Any]:
    """Valide la structure et la cohérence temporelle d'un plan Motion."""
    if not isinstance(plan, dict) or not isinstance(plan.get("scenes"), list) or not plan["scenes"]:
        raise ValueError("Motion plan must contain non-empty 'scenes'")

    previous_end = -1.0
    for idx, scene in enumerate(plan["scenes"]):
        label = f"Scene {idx + 1}"
        s_type = scene.get("type", "head_lockup")
        if s_type not in VALID_SCENE_TYPES:
            raise ValueError(f"{label}: unsupported scene type '{s_type}'")

        start = float(scene.get("start", -1.0))
        end = float(scene.get("end", -1.0))
        if not math.isfinite(start) or not math.isfinite(end) or start < 0 or end <= start:
            raise ValueError(f"{label}: invalid time interval [{start}, {end}]")
        if start < previous_end - 0.001:
            raise ValueError(f"{label}: overlapping scene ({start} < {previous_end})")
        previous_end = end

        words = scene.get("words", [])
        if not isinstance(words, list) or not words:
            raise ValueError(f"{label}: missing non-empty 'words'")

        for w in words:
            if not isinstance(w, dict) or not str(w.get("text", "")).strip():
                raise ValueError(f"{label}: empty word text")
            w_st = float(w.get("start", -1.0))
            w_en = float(w.get("end", -1.0))
            if not math.isfinite(w_st) or not math.isfinite(w_en) or not (start - 0.001 <= w_st < w_en <= end + 0.001):
                raise ValueError(
                    f"{label}: word '{w.get('text')}' [{w_st}, {w_en}] outside scene [{start}, {end}]"
                )

    return plan


class MotionPlanner:
    """
    Planificateur automatique pour le style « Motion » (Typography-in-Motion B-Roll).
    Alterne intelligemment entre scènes Talking-Head rythmées et cartes B-Roll Motion Graphic
    plein cadre très modérées (1 seule séquence de 3s à 8s pour ~24s).
    """

    def __init__(self, style: Optional[Dict[str, Any]] = None):
        self.style = style or load_motion_style()

    @staticmethod
    def _clean_display_text(raw: str, keep_punct: bool = True) -> str:
        t = str(raw or "").strip()
        if not t:
            return ""
        t = t.lstrip("> ").rstrip("< ")
        if not keep_punct:
            t = t.strip(".,!?;:\"'()[]{}")
        return t.lower()

    def _group_into_clauses(self, words: List[Dict[str, Any]]) -> List[List[Dict[str, Any]]]:
        """Découpe les mots en propositions naturelles (3 à 6 mots) selon la ponctuation et le rythme respiratoire."""
        raw_list = []
        for w in words:
            txt = str(w.get("word", w.get("text", ""))).strip()
            if not txt:
                continue
            st = float(w.get("start", 0.0))
            en = max(st + 0.05, float(w.get("end", st + 0.15)))
            raw_list.append({"text": txt, "start": st, "end": en})

        if not raw_list:
            return []

        raw_list.sort(key=lambda x: (x["start"], x["end"]))
        cleaned = []
        last_st = -0.05
        for w in raw_list:
            st = max(0.0, round(w["start"], 3))
            if st < last_st + 0.03:
                st = round(last_st + 0.03, 3)
            en = max(st + 0.05, round(w["end"], 3))
            if cleaned and st < cleaned[-1]["end"]:
                cleaned[-1]["end"] = max(cleaned[-1]["start"] + 0.04, round(st, 3))
            last_st = st
            cleaned.append({"text": w["text"], "start": st, "end": en})

        clauses: List[List[Dict[str, Any]]] = []
        current: List[Dict[str, Any]] = []

        for idx, w in enumerate(cleaned):
            current.append(w)
            txt = w["text"]
            has_strong_punct = txt.endswith((".", "!", "?", ";", ":"))
            has_comma = txt.endswith(",")
            next_gap = (cleaned[idx + 1]["start"] - w["end"]) if (idx + 1 < len(cleaned)) else 9.9
            next_has_strong_punct = (
                idx + 1 < len(cleaned)
                and cleaned[idx + 1]["text"].endswith((".", "!", "?", ";", ":"))
                and next_gap < 0.25
            )

            if (
                has_strong_punct
                or (has_comma and len(current) >= 3)
                or (next_gap >= 0.30 and len(current) >= 2)
                or (len(current) >= 5 and not next_has_strong_punct)
                or len(current) >= 6
            ):
                clauses.append(current)
                current = []

        if current:
            if clauses and len(current) == 1 and (current[0]["start"] - clauses[-1][-1]["end"]) < 0.25:
                clauses[-1].extend(current)
            else:
                clauses.append(current)

        for c_idx, clause in enumerate(clauses):
            for w_idx, w in enumerate(clause):
                if w_idx + 1 < len(clause):
                    if w["end"] > clause[w_idx + 1]["start"]:
                        w["end"] = round(max(w["start"] + 0.04, clause[w_idx + 1]["start"]), 3)
                elif c_idx + 1 < len(clauses):
                    next_start = clauses[c_idx + 1][0]["start"]
                    if w["end"] > next_start:
                        w["end"] = round(max(w["start"] + 0.04, next_start - 0.005), 3)

        return clauses

    @staticmethod
    def _is_pause_word(word: Dict[str, Any], next_word: Optional[Dict[str, Any]], scene_end: float) -> bool:
        """
        Détecte si un mot est suivi d'une pause respiratoire ou d'une ponctuation.
        Un clignotement n'est visible que si le mot bénéficie d'une pause après lui,
        sinon le mot suivant l'écrase immédiatement !
        """
        txt = str(word.get("text", word.get("word", ""))).strip()
        st = float(word.get("start", 0.0))
        en = float(word.get("end", st + 0.1))
        dur = en - st
        has_strong_punct = any(txt.endswith(p) for p in (".", "!", "?", ";", ":"))
        has_soft_punct = txt.endswith(",")
        next_st = float(next_word.get("start", scene_end)) if next_word else scene_end
        gap = next_st - en
        return has_strong_punct or (has_soft_punct and gap >= 0.08) or (gap >= 0.14) or (dur >= 0.35)

    def _detect_negative_spaces(
        self,
        video_path: Optional[str],
        clauses: List[List[Dict[str, Any]]],
    ) -> List[str]:
        """
        Détecte la position du visage du sujet pour chaque proposition (clause).
        Si le sujet est à droite (cx > 0.48), l'espace vide disponible est à GAUCHE -> 'left'.
        Si le sujet est à gauche (cx <= 0.48), l'espace vide disponible est à DROITE -> 'right'.
        Si pas de vidéo ou pas de visage, utilise l'information speaker ou le cadrage par défaut.
        """
        if not video_path or not os.path.exists(video_path):
            aligns = []
            for c in clauses:
                spk = c[0].get("speaker")
                if spk is not None:
                    aligns.append("left" if str(spk).endswith("1") else "right")
                else:
                    aligns.append("right")
            return aligns

        try:
            import cv2
            from config import DEFAULT_YUNET_MODEL
            from tools.reframer import _get_yunet_detector

            model_path = str(DEFAULT_YUNET_MODEL.resolve())
            if not os.path.exists(model_path):
                return ["right"] * len(clauses)

            cap = cv2.VideoCapture(str(video_path))
            if not cap.isOpened():
                return ["right"] * len(clauses)

            orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH)) or 1920
            orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT)) or 1080
            fps = cap.get(cv2.CAP_PROP_FPS) or 24.0

            det_w = 480
            det_h = max(240, int(480 * orig_h / orig_w))
            detector = _get_yunet_detector(model_path, det_w, det_h)

            aligns = []
            last_align = "right"

            for c in clauses:
                t_mid = (float(c[0]["start"]) + float(c[-1]["end"])) / 2.0
                frame_idx = max(0, int(t_mid * fps))
                cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
                ret, frame = cap.read()
                if not ret or frame is None:
                    aligns.append(last_align)
                    continue

                small = cv2.resize(frame, (det_w, det_h))
                detector.setInputSize((det_w, det_h))
                _, faces = detector.detect(small)

                if faces is not None and len(faces) > 0:
                    biggest = max(faces, key=lambda f: float(f[2] * f[3]))
                    fx, fy, fw, fh = biggest[:4]
                    cx_ratio = (float(fx) + float(fw) / 2.0) / float(det_w)
                    curr_align = "left" if cx_ratio > 0.48 else "right"
                    last_align = curr_align
                    aligns.append(curr_align)
                else:
                    aligns.append(last_align)

            cap.release()
            return aligns
        except Exception:
            return ["right"] * len(clauses)

    def plan_from_words(self, words: List[Dict[str, Any]], video_path: Optional[str] = None) -> Dict[str, Any]:
        """
        Génère un plan Motion alternant Talking-Head et B-Roll très modéré.
        Pour une vidéo de ~24s : exactement 1 séquence B-Roll de 3s à 8s sur une phrase clé.
        Le reste est en Talking-Head avec animations et phases fidèles à la vidéo de référence,
        calées strictement dans l'espace vide opposé au sujet filmé.
        """
        clauses = self._group_into_clauses(words)
        if not clauses:
            return {"style": "motion", "scenes": []}

        clip_start = clauses[0][0]["start"]
        clip_end = clauses[-1][-1]["end"]
        clip_duration = clip_end - clip_start
        n = len(clauses)

        # Détection automatique de l'espace vide pour chaque proposition
        detected_aligns = self._detect_negative_spaces(video_path, clauses)

        # Règle stricte de fréquence B-Roll :
        # < 6.0s ou moins de 3 clauses -> 0 B-Roll
        # 6.0s .. 35.0s (ex: 24s) -> EXACTEMENT 1 séquence B-Roll (durée 3.0s à 8.0s)
        # > 35.0s -> max 2 séquences B-Roll
        if clip_duration < 6.0 or n < 3:
            target_brolls = 0
        elif clip_duration <= 35.0:
            target_brolls = 1
        else:
            target_brolls = 2

        # Sélection stratégique de la/les séquences B-Roll :
        # La B-Roll ne doit JAMAIS empiéter sur le hook (laisser au moins 2.8s au début pour le visage).
        # Elle doit durer au moins 3.0s et au plus 8.0s, sur une proposition complète et percutante.
        broll_clause_indices: set = set()
        broll_pairs: List[Tuple[int, int]] = []  # pairs for 2-phase crimson -> light inversion
        broll_singles: List[int] = []

        if target_brolls >= 1 and n >= 3:
            candidates = []
            for i in range(1, n):
                st = clauses[i][0]["start"]
                en = clauses[i][-1]["end"]
                dur = en - st
                if st - clip_start < 2.8:
                    continue
                if en > clip_end - 1.0:
                    continue

                c1_txt = " ".join(w["text"] for w in clauses[i]).strip()

                # Option 1 : Clause unique prenant entre 3.0s et 8.0s
                if 3.0 <= dur <= 8.0:
                    score = 15.0 - abs(dur - 4.5) * 1.5
                    txt_low = c1_txt.lower()
                    for kw in ("peace", "adventure", "single", "life", "future", "money", "free", "details", "picture", "power", "truth", "wake", "stop", "dream"):
                        if kw in txt_low:
                            score += 3.5
                    if c1_txt.endswith(("?", "!")):
                        score += 3.0
                    candidates.append(("single", i, dur, score))

                # Option 2 : Paire de clauses de la même phrase (pas de >>) prenant entre 3.0s et 8.0s
                if i + 1 < n:
                    c2_txt = " ".join(w["text"] for w in clauses[i + 1]).strip()
                    if not c2_txt.startswith(">>") and not c2_txt.startswith("Well,"):
                        gap = clauses[i + 1][0]["start"] - clauses[i][-1]["end"]
                        dur_pair = clauses[i + 1][-1]["end"] - st
                        if gap <= 0.50 and 3.0 <= dur_pair <= 8.0:
                            score = 13.0 - abs(dur_pair - 4.5) * 1.5
                            comb_txt = (c1_txt + " " + c2_txt).lower()
                            for kw in ("peace", "adventure", "single", "life", "future", "money", "free", "details", "picture", "power", "truth", "wake", "stop", "dream"):
                                if kw in comb_txt:
                                    score += 3.5
                            if c2_txt.endswith(("?", "!")):
                                score += 3.0
                            candidates.append(("pair", i, dur_pair, score))

            if candidates:
                candidates.sort(key=lambda c: c[3], reverse=True)
                best_choice = (candidates[0][0], candidates[0][1])
            else:
                fallback_idx = min(n - 1, max(1, n // 2))
                for fi in range(1, n):
                    if clauses[fi][0]["start"] - clip_start >= 2.8:
                        fallback_idx = fi
                        break
                best_choice = ("single", fallback_idx)

            if best_choice:
                if best_choice[0] == "pair":
                    p_idx = best_choice[1]
                    broll_clause_indices.add(p_idx)
                    broll_clause_indices.add(p_idx + 1)
                    broll_pairs.append((p_idx, p_idx + 1))
                else:
                    s_idx = best_choice[1]
                    broll_clause_indices.add(s_idx)
                    broll_singles.append(s_idx)

        scenes: List[Dict[str, Any]] = []
        idx = 0
        head_phase_counter = 0

        while idx < n:
            clause = clauses[idx]
            align = detected_aligns[idx] if idx < len(detected_aligns) else "right"

            # 1. Traitement B-Roll (100% typography-in-motion plein écran, zéro inset)
            if idx in broll_clause_indices:
                punct_char = "?" if any(w["text"].endswith("?") or w["text"].lower() in ("what", "why", "how", "who") for w in clause) else "!"
                punct_side = "left_tilted" if punct_char == "?" else "right_vertical"

                if any(p[0] == idx for p in broll_pairs):
                    # Séquence B-Roll 2 temps unifiée : Crimson -> Inversion Claire
                    scenes.append(
                        self._build_broll_card_scene(
                            clause,
                            scene_type="broll_crimson",
                            giant_punct=punct_char,
                            punct_style=punct_side,
                            use_loader_bar=(len(clause) >= 3),
                        )
                    )
                    idx += 1
                    light_clause = clauses[idx]
                    scenes.append(
                        self._build_broll_card_scene(
                            light_clause,
                            scene_type="broll_light",
                            giant_punct=punct_char,
                            punct_style="left_tilted" if punct_char == "?" else "right_vertical",
                            use_loader_bar=False,
                        )
                    )
                    idx += 1
                    continue
                else:
                    # Séquence B-Roll simple unifiée (Crimson ou Émeraude selon le lexique)
                    bg_type = "broll_emerald" if any("money" in w["text"].lower() or "free" in w["text"].lower() for w in clause) else "broll_crimson"
                    scenes.append(
                        self._build_broll_card_scene(
                            clause,
                            scene_type=bg_type,
                            giant_punct=punct_char,
                            punct_style=punct_side,
                            use_loader_bar=(len(clause) >= 3),
                        )
                    )
                    idx += 1
                    continue

            # 2. Scènes Talking-Head sur vidéo :
            # Calées strictement dans l'espace vide opposé au sujet filmé
            c_len = len(clause)
            has_term_punct = any(w["text"].endswith(("?", "!")) for w in clause)
            clean_first = clause[0]["text"].strip(".,!?:;\"'").lower()

            if n == 1:
                # Clip unitaire court : scène d'impact flicker punch si pause/ponctuation présente
                scenes.append(self._build_head_flicker_punch_scene(clause, align=align))
            elif idx == 0:
                # Phase 0 : Hook d'ouverture asymétrique calé dans l'espace vide
                scenes.append(self._build_head_lockup_scene(clause, align=align, variant="top_small_bottom_giant", punch_anim="slide_up"))
            elif has_term_punct and c_len >= 3:
                # Phase Clignotement / Flicker Punch sur question/exclamation
                scenes.append(self._build_head_flicker_punch_scene(clause, align=align))
            elif c_len <= 2 and clean_first in ("yep", "yes", "no", "exactly", "sure", "start", "stop", "right"):
                # Mot choc / acquiescement court : Phase Noir & Blanc focus
                scenes.append(self._build_head_bw_focus_scene(clause, align=align))
            else:
                phase_mode = head_phase_counter % 5
                head_phase_counter += 1

                if phase_mode == 0:
                    # Phase A : Lockup Asymétrique (amorce slide_side + montée slide_up)
                    scenes.append(self._build_head_lockup_scene(clause, align=align, variant="top_small_bottom_giant", punch_anim="slide_up"))
                elif phase_mode == 1 and c_len >= 3:
                    # Phase B : Barre rythmique 4 blocs (▪▪▪▪) + chute de haut en bas (slide_down)
                    scenes.append(self._build_head_bar_punch_scene(clause, align=align))
                elif phase_mode == 2:
                    # Phase C : Mot d'impact avec clignotement / flicker
                    scenes.append(self._build_head_flicker_punch_scene(clause, align=align))
                elif phase_mode == 3 and c_len >= 3:
                    # Phase D : Phase cinétique audio-synchronisée transparent-vers-opaque (head_ghost / head_fade_sync)
                    scenes.append(self._build_head_ghost_scene(clause, align=align))
                else:
                    # Phase E : Lockup avec impact descendant de haut en bas (slide_down)
                    scenes.append(self._build_head_lockup_scene(clause, align=align, variant="top_small_bottom_giant", punch_anim="slide_down"))

            # Mode fusion différence inspiré du style éditorial : sélectif et mesuré (1 ou 2 fois dans la vidéo)
            if idx in (3, 9) and not scenes[-1]["type"].startswith("broll_"):
                scenes[-1]["blend_mode"] = "difference"

            idx += 1

        # Sécurisation finale stricte des bornes de scènes (aucune collision temporelle)
        last_scene_end = 0.0
        for s_idx, sc in enumerate(scenes):
            raw_st = float(sc["words"][0]["start"])
            if raw_st < last_scene_end:
                shift = last_scene_end - raw_st + 0.005
                for w in sc["words"]:
                    w["start"] = round(float(w["start"]) + shift, 3)
                    w["end"] = round(float(w["end"]) + shift, 3)

            sc["start"] = round(float(sc["words"][0]["start"]), 3)
            sc["end"] = round(max(sc["start"] + 0.12, float(sc["words"][-1]["end"])), 3)

            if s_idx + 1 < len(scenes):
                nxt_st = float(scenes[s_idx + 1]["words"][0]["start"])
                if sc["end"] > nxt_st:
                    sc["end"] = round(max(sc["start"] + 0.06, nxt_st - 0.005), 3)
                    if float(sc["words"][-1]["end"]) > sc["end"]:
                        sc["words"][-1]["end"] = sc["end"]

            last_scene_end = sc["end"]

        plan = {"style": "motion", "scenes": scenes}
        return validate_motion_plan(plan)

    def _build_head_lockup_scene(
        self,
        clause: List[Dict[str, Any]],
        align: str = "left",
        variant: str = "top_small_bottom_giant",
        punch_anim: str = "slide_up",
    ) -> Dict[str, Any]:
        """
        Construit un lockup asymétrique 2 niveaux :
        - Amorce en petit (52px) avec glissade latérale ralentie (slide_side).
        - Mot(s) géant(s) (140-160px) avec montée (slide_up), descente (slide_down) ou clignotement (flicker) sur pause.
        - Alignement strict dans l'espace vide (right ou left) et espacement vertical resserré (14px).
        """
        n = len(clause)
        words_out = []
        if n == 1:
            w = clause[0]
            is_pause = self._is_pause_word(w, None, clause[-1]["end"])
            words_out.append({
                "text": self._clean_display_text(w["text"]),
                "start": w["start"],
                "end": w["end"],
                "tier": "giant",
                "color": "white",
                "anim": "flicker" if (punch_anim == "flicker" and is_pause) else punch_anim,
            })
        elif n == 2:
            w0, w1 = clause[0], clause[1]
            is_p1 = self._is_pause_word(w1, None, clause[-1]["end"])
            words_out.append({
                "text": self._clean_display_text(w0["text"], keep_punct=False),
                "start": w0["start"],
                "end": w0["end"],
                "tier": "small",
                "color": "white",
                "anim": "slide_side",
            })
            words_out.append({
                "text": self._clean_display_text(w1["text"]),
                "start": w1["start"],
                "end": w1["end"],
                "tier": "giant",
                "color": "white",
                "anim": "flicker" if (punch_anim == "flicker" and is_p1) else punch_anim,
            })
        else:
            giant_count = 2 if (n >= 4 and len(clause[-2]["text"]) + len(clause[-1]["text"]) <= 11) else 1
            split_idx = n - giant_count
            for i, w in enumerate(clause):
                is_giant = i >= split_idx
                is_last_giant = i == n - 1
                next_w = clause[i + 1] if i + 1 < n else None
                is_pause = self._is_pause_word(w, next_w, clause[-1]["end"])
                if is_giant:
                    anim = "flicker" if (punch_anim == "flicker" and is_pause) else punch_anim
                else:
                    anim = "slide_side"
                words_out.append({
                    "text": self._clean_display_text(w["text"], keep_punct=is_last_giant),
                    "start": w["start"],
                    "end": w["end"],
                    "tier": "giant" if is_giant else "small",
                    "color": "white",
                    "anim": anim,
                })

        return {
            "type": "head_lockup",
            "align": align,
            "variant": variant,
            "start": clause[0]["start"],
            "end": clause[-1]["end"],
            "words": words_out,
        }

    def _build_head_bar_punch_scene(self, clause: List[Dict[str, Any]], align: str = "left") -> Dict[str, Any]:
        """
        Amorce en petit (slide_side) -> barre 4 blocs ▪▪▪▪ (0.12s)
        -> mot choc descendant de haut en bas (slide_down) avec décélération ease-out.
        """
        n = len(clause)
        giant_count = 2 if (n >= 4 and len(clause[-2]["text"]) + len(clause[-1]["text"]) <= 10) else 1
        split_idx = max(1, n - giant_count)
        words_out = []
        for i, w in enumerate(clause):
            is_punch = i >= split_idx
            is_last = (i == n - 1)
            words_out.append({
                "text": self._clean_display_text(w["text"], keep_punct=is_last),
                "start": w["start"],
                "end": w["end"],
                "tier": "giant" if is_punch else "small",
                "role": "punch" if is_punch else "setup",
                "color": "white",
                "anim": "slide_down" if is_punch else "slide_side",
            })
        return {
            "type": "head_bar_punch",
            "align": align,
            "start": clause[0]["start"],
            "end": clause[-1]["end"],
            "loader_bar": True,
            "words": words_out,
        }

    def _build_head_flicker_punch_scene(self, clause: List[Dict[str, Any]], align: str = "left") -> Dict[str, Any]:
        """
        Amorce en petit -> silence visuel 2 frames -> clignotement / flicker du mot choc
        montant de bas en haut (slide_up), uniquement si suivi d'une pause.
        """
        n = len(clause)
        split_idx = max(1, n - 1)
        words_out = []
        for i, w in enumerate(clause):
            is_punch = i >= split_idx
            is_last = (i == n - 1)
            next_w = clause[i + 1] if i + 1 < n else None
            is_pause = self._is_pause_word(w, next_w, clause[-1]["end"])
            anim = "flicker" if (is_punch and is_pause) else ("slide_up" if is_punch else "slide_side")
            words_out.append({
                "text": self._clean_display_text(w["text"], keep_punct=is_last),
                "start": w["start"],
                "end": w["end"],
                "tier": "giant" if is_punch else "small",
                "role": "punch" if is_punch else "setup",
                "color": "white",
                "anim": anim,
                "flicker_lead": is_punch,
            })
        return {
            "type": "head_flicker_punch",
            "align": align,
            "start": clause[0]["start"],
            "end": clause[-1]["end"],
            "words": words_out,
        }

    def _build_head_ghost_scene(self, clause: List[Dict[str, Any]], align: str = "left") -> Dict[str, Any]:
        """Phase cinétique audio-synchronisée transparent-vers-opaque (alpha ~32% pré-affiché -> 100% au fil de la voix)."""
        words_out = []
        for i, w in enumerate(clause):
            words_out.append({
                "text": self._clean_display_text(w["text"], keep_punct=(i == len(clause) - 1)),
                "start": w["start"],
                "end": w["end"],
                "tier": "medium",
                "color": "white",
                "anim": "opacity_reveal",
            })
        return {
            "type": "head_ghost",
            "align": align,
            "start": clause[0]["start"],
            "end": clause[-1]["end"],
            "words": words_out,
        }

    def _build_head_fade_sync_scene(self, clause: List[Dict[str, Any]], align: str = "left") -> Dict[str, Any]:
        """Alias de _build_head_ghost_scene pour la phase audio-synchronisée transparent-vers-opaque."""
        sc = self._build_head_ghost_scene(clause, align=align)
        sc["type"] = "head_fade_sync"
        return sc

    def _build_head_bw_focus_scene(self, clause: List[Dict[str, Any]], align: str = "left") -> Dict[str, Any]:
        """Scène vidéo Noir & Blanc contrasté avec mot choc ou crochets [mot]."""
        words_out = []
        if len(clause) == 1:
            raw = self._clean_display_text(clause[0]["text"], keep_punct=False)
            punct = "," if clause[0]["text"].endswith(",") else ("." if clause[0]["text"].endswith(".") else "")
            words_out.append({
                "text": f"[{raw}]{punct}",
                "start": clause[0]["start"],
                "end": clause[0]["end"],
                "tier": "medium",
                "color": "white",
                "anim": "slide_up",
            })
        else:
            for i, w in enumerate(clause):
                is_last = i == len(clause) - 1
                words_out.append({
                    "text": self._clean_display_text(w["text"], keep_punct=is_last),
                    "start": w["start"],
                    "end": w["end"],
                    "tier": "giant" if is_last else "small",
                    "color": "white",
                    "anim": "slide_up" if is_last else "slide_side",
                })
        return {
            "type": "head_bw_focus",
            "align": align,
            "start": clause[0]["start"],
            "end": clause[-1]["end"],
            "bw_grade": True,
            "words": words_out,
        }

    def _build_broll_card_scene(
        self,
        clause: List[Dict[str, Any]],
        scene_type: str = "broll_crimson",
        giant_punct: str = "!",
        punct_style: str = "right_vertical",
        use_loader_bar: bool = True,
    ) -> Dict[str, Any]:
        """Construit une carte B-Roll plein cadre (Crimson, Light Inversion ou Emerald)."""
        n = len(clause)
        text_color = "crimson" if scene_type == "broll_light" else "white"
        accent_color = "crimson" if scene_type == "broll_light" else "white"

        words_out = []
        if n <= 2:
            for i, w in enumerate(clause):
                is_last = (i == n - 1)
                is_pause = self._is_pause_word(w, None if is_last else clause[i + 1], clause[-1]["end"])
                words_out.append({
                    "text": self._clean_display_text(w["text"], keep_punct=is_last),
                    "start": w["start"],
                    "end": w["end"],
                    "tier": "giant",
                    "role": "punch",
                    "color": accent_color if is_last else text_color,
                    "anim": "flicker" if (is_last and is_pause) else ("slide_up" if i > 0 else "slide_side"),
                })
        else:
            punch_count = min(3, max(1, n // 2))
            split_idx = n - punch_count
            for i, w in enumerate(clause):
                is_punch = i >= split_idx
                is_last = (i == n - 1)
                next_w = clause[i + 1] if i + 1 < n else None
                is_pause = self._is_pause_word(w, next_w, clause[-1]["end"])
                anim = "flicker" if (is_punch and is_pause) else ("slide_up" if is_punch else "slide_side")
                words_out.append({
                    "text": self._clean_display_text(w["text"], keep_punct=is_last),
                    "start": w["start"],
                    "end": w["end"],
                    "tier": "giant" if is_punch else "small",
                    "role": "punch" if is_punch else "setup",
                    "color": accent_color if is_punch else text_color,
                    "anim": anim,
                })

        return {
            "type": scene_type,
            "start": clause[0]["start"],
            "end": clause[-1]["end"],
            "giant_punct": giant_punct,
            "punct_style": punct_style,
            "loader_bar": use_loader_bar and n >= 3,
            "words": words_out,
        }


class MotionSubtitleRenderer:
    """
    Moteur de rendu vectoriel FreeType + Motion Design B-Roll pour le style « Motion ».
    - Supporte toutes les scènes Talking-Head (lockup 2 niveaux, bar_punch, flicker_punch, ghost, N&B focus)
    - Supporte les glissades avec décélération ease-out douce (haut en bas, bas en haut, latérale, clignotement)
    - Supporte les cartes B-Roll plein cadre (Crimson #D62828, Light Inversion #EAE6E8, Emerald #00998A)
    - Respecte strictement le masque arrondi 1000x1000 en mode crop_card_1to1 (bandes noires vierges)
    """

    def __init__(
        self,
        width: int = 1080,
        height: int = 1920,
        fps: float = 30.0,
        layout_mode: str = "full",
    ):
        self.width = int(width)
        self.height = int(height)
        self.fps = float(fps or 30.0)
        self.layout_mode = str(layout_mode or "full").lower()
        self.is_card = self.layout_mode in (
            "card", "crop_card_1to1", "card_1to1", "rounded", "rounded_corners", "rounded_card_1to1"
        )
        self.style = load_motion_style()

        if self.is_card:
            self.region_x = 40
            self.region_y = 460
            self.region_w = 1000
            self.region_h = 1000
            self.corner_radius = 56
            self.safe_w = 880
            self.head_center_y = self.region_y + int(self.region_h * 0.18)  # ~640 px (strictement dans le 1/3 supérieur de la carte: 460..793)
            self.broll_center_y = self.region_y + int(self.region_h * 0.50)  # 960 px (centré)
        else:
            self.region_x = 0
            self.region_y = 0
            self.region_w = self.width
            self.region_h = self.height
            self.corner_radius = 0
            if self.width >= self.height:
                self.safe_w = min(1400, int(self.width * 0.85))
                self.head_center_y = int(self.height * 0.43)  # ~464 px en 1080p paysage (rehaussé légèrement, zone médiane 38%-50%, bas <= 66.6%)
            else:
                self.safe_w = min(920, int(self.width * 0.86))
                self.head_center_y = int(self.height * 0.20)  # ~384 px en 9:16 portrait (strictement dans le 1/3 supérieur, bas <= 480px < 640px)
            self.broll_center_y = int(self.height * 0.50)

        self._font_cache: Dict[Tuple[str, int], ImageFont.FreeTypeFont] = {}
        self._gobo_tile: Optional[Image.Image] = None
        self._card_mask: Optional[Image.Image] = None
        self._punct_cache: Dict[Tuple[str, str, Tuple[int, int, int, int]], Image.Image] = {}

    def _get_font(self, size: int, grotesque: bool = False) -> ImageFont.FreeTypeFont:
        size = max(14, int(round(size)))
        path = FONT_MOTION_GROTESQUE if grotesque else FONT_MOTION_SANS
        key = (path, size)
        if key not in self._font_cache:
            root_dir = Path(__file__).resolve().parents[1]
            candidates = [
                path,
                str(root_dir / path),
                FONT_MOTION_SANS,
                str(root_dir / FONT_MOTION_SANS),
                FONT_MOTION_GROTESQUE,
                str(root_dir / FONT_MOTION_GROTESQUE),
                FONT_MOTION_FALLBACK,
                str(root_dir / FONT_MOTION_FALLBACK),
                str(root_dir / "assets" / "fonts" / "Inter-Bold.ttf"),
                str(root_dir / "assets" / "fonts" / "GoogleSans-Bold.ttf"),
                str(root_dir / "assets" / "fonts" / "Montserrat-ExtraBold.ttf"),
            ]
            for candidate in candidates:
                if os.path.exists(candidate):
                    try:
                        self._font_cache[key] = ImageFont.truetype(candidate, size)
                        break
                    except OSError:
                        continue
            else:
                self._font_cache[key] = ImageFont.load_default()
        return self._font_cache[key]

    def _resolve_color(self, name: str) -> Tuple[int, int, int, int]:
        n = str(name or "white").lower()
        if n in ("crimson", "red", "#d62828"):
            return COLOR_CRIMSON
        if n in ("emerald", "teal", "#00998a"):
            return COLOR_EMERALD
        if n in ("sunflower", "yellow", "#ffc300"):
            return COLOR_WHITE
        if n in ("light", "cream", "#eae6e8"):
            return COLOR_LIGHT_BG
        return COLOR_WHITE

    def _tier_size(self, tier: str, is_broll: bool = False) -> int:
        sizes = self.style.get("typography", {}).get("sizes", {})
        mode_key = "card_1to1" if self.is_card else "full"
        if self.is_card:
            scale = 1.0
        elif self.width >= self.height:
            scale = max(0.45, min(1.35, self.height / 1080.0))
        else:
            scale = max(0.75, min(1.35, self.width / 1080.0))

        if tier == "giant":
            base = sizes.get("broll_giant" if is_broll else "giant_tier", {}).get(mode_key, 152 if not self.is_card else 126)
        elif tier == "medium":
            base = sizes.get("medium_tier", {}).get(mode_key, 72 if not self.is_card else 60)
        else:
            base = sizes.get("small_tier", {}).get(mode_key, 54 if not self.is_card else 46)
        return max(18, int(round(base * scale)))

    def _measure_tracked(self, text: str, font: ImageFont.FreeTypeFont, tracking_em: float = -0.045) -> Tuple[int, int]:
        if not text:
            return 0, 0
        fsize = getattr(font, "size", 48)
        track_px = fsize * tracking_em
        total_w = 0.0
        max_h = int(fsize * 1.15)
        for idx, ch in enumerate(text):
            bbox = font.getbbox(ch)
            cw = bbox[2] - bbox[0]
            ch_h = bbox[3] - bbox[1]
            if ch_h > max_h:
                max_h = ch_h
            adv = font.getlength(ch) if hasattr(font, "getlength") else float(cw)
            total_w += adv
            if idx + 1 < len(text):
                total_w += track_px
        return max(1, int(math.ceil(total_w))), max_h

    def _draw_tracked_text(
        self,
        draw: ImageDraw.ImageDraw,
        x: float,
        y: float,
        text: str,
        font: ImageFont.FreeTypeFont,
        fill: Tuple[int, int, int, int],
        tracking_em: float = -0.045,
        shadow: bool = False,
    ) -> float:
        """Dessine une chaîne avec tracking négatif serré et ombre portée douce."""
        if not text:
            return 0.0
        fsize = getattr(font, "size", 48)
        track_px = fsize * tracking_em
        cur_x = float(x)
        if shadow and fill[3] > 40:
            sh_alpha = int(fill[3] * 0.50)
            sh_fill = (0, 0, 0, sh_alpha)
            sx = cur_x + 2.0
            sy = float(y) + 3.0
            for idx, ch in enumerate(text):
                draw.text((sx, sy), ch, font=font, fill=sh_fill)
                adv = font.getlength(ch) if hasattr(font, "getlength") else float(font.getbbox(ch)[2])
                sx += adv + (track_px if idx + 1 < len(text) else 0.0)

        for idx, ch in enumerate(text):
            draw.text((cur_x, float(y)), ch, font=font, fill=fill)
            adv = font.getlength(ch) if hasattr(font, "getlength") else float(font.getbbox(ch)[2])
            cur_x += adv + (track_px if idx + 1 < len(text) else 0.0)
        return cur_x - float(x)

    def _get_card_mask(self) -> Image.Image:
        if self._card_mask is None:
            mask = Image.new("L", (self.region_w, self.region_h), 0)
            d = ImageDraw.Draw(mask)
            if self.corner_radius > 0:
                d.rounded_rectangle(
                    [0, 0, self.region_w - 1, self.region_h - 1],
                    radius=self.corner_radius,
                    fill=255,
                )
            else:
                d.rectangle([0, 0, self.region_w - 1, self.region_h - 1], fill=255)
            self._card_mask = mask
        return self._card_mask

    def _get_window_gobo_tile(self) -> Image.Image:
        """Génère la texture d'ombre de croisée de fenêtre inclinée à -32°."""
        if self._gobo_tile is None:
            tw = self.region_w + 520
            th = self.region_h + 520
            tile = Image.new("L", (tw, th), 128)
            d = ImageDraw.Draw(tile)
            pane_w, pane_h = 260, 340
            bar_thick = 52
            start_x = int(tw * 0.18)
            start_y = -120
            for row in range(6):
                for col in range(4):
                    px = start_x + col * (pane_w + bar_thick)
                    py = start_y + row * (pane_h + bar_thick)
                    d.rectangle([px, py, px + pane_w, py + pane_h], fill=205)
                    d.rectangle([px - bar_thick, py, px, py + pane_h + bar_thick], fill=68)
                    d.rectangle([px, py - bar_thick, px + pane_w + bar_thick, py], fill=68)
            rotated = tile.rotate(-32, resample=Image.Resampling.BILINEAR, expand=False)
            blurred = rotated.filter(ImageFilter.GaussianBlur(radius=22))
            self._gobo_tile = blurred
        return self._gobo_tile

    def _render_broll_background(self, base_rgb: Tuple[int, int, int], t_rel: float, is_light: bool = False) -> Image.Image:
        """Construit le fond de carte B-Roll avec son ombre de fenêtre cinétique."""
        gobo = self._get_window_gobo_tile()
        shift_x = int((t_rel * 22.0) % 240)
        shift_y = int((t_rel * 11.0) % 240)
        crop_gobo = gobo.crop((shift_x, shift_y, shift_x + self.region_w, shift_y + self.region_h))

        if is_light:
            shadow_color = Image.new("RGBA", (self.region_w, self.region_h), (188, 178, 184, 255))
            light_color = Image.new("RGBA", (self.region_w, self.region_h), (248, 245, 247, 255))
        else:
            r, g, b = base_rgb
            dark_rgb = (max(0, int(r * 0.72)), max(0, int(g * 0.72)), max(0, int(b * 0.72)), 255)
            bright_rgb = (min(255, int(r * 1.15 + 18)), min(255, int(g * 1.15 + 18)), min(255, int(b * 1.15 + 18)), 255)
            shadow_color = Image.new("RGBA", (self.region_w, self.region_h), dark_rgb)
            light_color = Image.new("RGBA", (self.region_w, self.region_h), bright_rgb)

        return Image.composite(light_color, shadow_color, crop_gobo)

    def _get_giant_punctuation_layer(
        self,
        punct_char: str,
        punct_style: str,
        color: Tuple[int, int, int, int],
    ) -> Image.Image:
        """Génère et met en cache le calque de ponctuation architecturale géante (! ou ?)."""
        key = (punct_char, punct_style, color)
        if key not in self._punct_cache:
            layer = Image.new("RGBA", (self.region_w, self.region_h), (0, 0, 0, 0))
            p_size = int(self.region_h * (0.76 if not self.is_card else 0.74))
            font = self._get_font(p_size, grotesque=True)

            if punct_style == "left_tilted":
                pad = int(p_size * 1.4)
                tmp = Image.new("RGBA", (pad, pad), (0, 0, 0, 0))
                td = ImageDraw.Draw(tmp)
                bbox = font.getbbox(punct_char)
                gw, gh = bbox[2] - bbox[0], bbox[3] - bbox[1]
                td.text(((pad - gw) // 2 - bbox[0], (pad - gh) // 2 - bbox[1]), punct_char, font=font, fill=color)
                rot = tmp.rotate(28, resample=Image.Resampling.BICUBIC, expand=True)
                px = -int(rot.width * 0.42)
                py = int(self.region_h * 0.54 - rot.height * 0.44)
                layer.alpha_composite(rot, (px, py))
            else:
                d = ImageDraw.Draw(layer)
                bbox = font.getbbox(punct_char)
                gw, gh = bbox[2] - bbox[0], bbox[3] - bbox[1]
                px = self.region_w - int(gw * 0.82) - bbox[0]
                py = -int(gh * 0.05) - bbox[1]
                d.text((px, py), punct_char, font=font, fill=color)

            self._punct_cache[key] = layer
        return self._punct_cache[key]

    def _draw_loader_bar(
        self,
        overlay: Image.Image,
        cx: int,
        cy: int,
        color: Tuple[int, int, int, int],
        progress: float = 1.0,
    ) -> None:
        """Dessine la barre de chargement rythmique à 4 segments rectangulaires (▪▪▪▪)."""
        draw = ImageDraw.Draw(overlay)
        seg_count = 4
        seg_w = int(54 * (0.85 if self.is_card else 1.0))
        seg_h = int(20 * (0.85 if self.is_card else 1.0))
        gap = int(10 * (0.85 if self.is_card else 1.0))
        total_w = seg_count * seg_w + (seg_count - 1) * gap
        start_x = int(cx - total_w / 2)
        start_y = int(cy - seg_h / 2)

        active_segs = max(1, min(seg_count, int(math.ceil(progress * seg_count))))
        for i in range(seg_count):
            sx = start_x + i * (seg_w + gap)
            alpha = color[3] if i < active_segs else int(color[3] * 0.35)
            seg_col = (color[0], color[1], color[2], alpha)
            draw.rectangle([sx, start_y, sx + seg_w, start_y + seg_h], fill=seg_col)

    def _fit_line_font(
        self,
        text: str,
        target_size: int,
        max_w: int,
        grotesque: bool = False,
        tracking_em: float = -0.045,
    ) -> Tuple[ImageFont.FreeTypeFont, int, int]:
        size = target_size
        while size > 20:
            font = self._get_font(size, grotesque=grotesque)
            w, h = self._measure_tracked(text, font, tracking_em=tracking_em)
            if w <= max_w:
                return font, w, h
            size = int(size * 0.90)
        font = self._get_font(20, grotesque=grotesque)
        w, h = self._measure_tracked(text, font, tracking_em=tracking_em)
        return font, w, h

    def _calculate_animation_offset_and_alpha(
        self,
        anim: str,
        age: float,
        base_color: Tuple[int, int, int, int],
        is_spoken: bool,
        ghost_mode: bool = False,
        direction_x: float = 1.0,
    ) -> Tuple[float, float, Tuple[int, int, int, int]]:
        """
        Calcule les décalages (dx, dy) et la couleur avec alpha selon l'animation :
        - slide_up (bas en haut avec décélération ease-out)
        - slide_down (haut en bas avec décélération ease-out)
        - slide_side (glissade latérale avec décélération ease-out)
        - flicker (clignotement ultra-rapide on/off/on sur mot d'impact sur pause)
        """
        if anim in ("opacity_reveal", "head_fade_sync", "ghost_reveal") or ghost_mode:
            base_alpha = int(round(base_color[3] * 0.32))  # ~82 / 255 (32% opacité, range 25%-40%)
            if not is_spoken:
                return 0.0, 0.0, (base_color[0], base_color[1], base_color[2], base_alpha)
            dur_fade = 0.11
            prog = ease_out_cubic(min(1.0, age / dur_fade))
            alpha = int(round(base_alpha + (base_color[3] - base_alpha) * prog))
            return 0.0, 0.0, (base_color[0], base_color[1], base_color[2], max(0, min(255, alpha)))

        if not is_spoken:
            return 0.0, 0.0, (0, 0, 0, 0)

        # Durée standard de l'amorti ease-out : 0.14s (glissage rapide qui ralentit en douceur)
        dur = 0.14
        dx = 0.0
        dy = 0.0
        alpha = base_color[3]

        if anim in ("slide_up", "step_drop"):
            prog = ease_out_cubic(min(1.0, age / dur))
            dy = (1.0 - prog) * 55.0  # part de +55px et remonte vers 0
            alpha = int(base_color[3] * min(1.0, 0.35 + 0.65 * (age / 0.07)))
        elif anim == "slide_down":
            prog = ease_out_cubic(min(1.0, age / dur))
            dy = -(1.0 - prog) * 50.0  # part de -50px et descend vers 0
            alpha = int(base_color[3] * min(1.0, 0.35 + 0.65 * (age / 0.07)))
        elif anim == "slide_side":
            dur_side = 0.16
            prog = ease_out_cubic(min(1.0, age / dur_side))
            dx = (1.0 - prog) * (60.0 * direction_x)
            alpha = int(base_color[3] * min(1.0, 0.40 + 0.60 * (age / 0.08)))
        elif anim == "flicker":
            # Clignotement / flash stroboscopique net sur mot d'impact :
            # 0.000s .. 0.035s : Flash éclat initial (100% alpha)
            # 0.035s .. 0.075s : Coupure / silence stroboscopique (alpha 0)
            # 0.075s ..        : Rallumage franc à 100% sur toute la pause
            dur_flicker = 0.16
            prog = ease_out_cubic(min(1.0, age / dur_flicker))
            dy = (1.0 - prog) * 45.0
            if age < 0.035:
                alpha = base_color[3]
            elif 0.035 <= age < 0.075:
                alpha = 0
            else:
                alpha = base_color[3]

        col = (base_color[0], base_color[1], base_color[2], max(0, min(255, alpha)))
        return dx, dy, col

    def _get_scene_anchor_cx(self, scene: Dict[str, Any]) -> int:
        """
        Calcule le centre horizontal précis de l'espace vide selon l'alignement de la scène.
        L'espace vide est toujours situé du côté OPPOSÉ à la position de l'orateur.
        """
        align_mode = scene.get("align", "right")
        if self.is_card:
            if align_mode == "left":
                return self.region_x + int(self.region_w * 0.28)
            elif align_mode == "right":
                return self.region_x + int(self.region_w * 0.72)
            else:
                return self.region_x + int(self.region_w * 0.50)
        else:
            is_landscape = self.width >= self.height
            if align_mode == "left":
                return int(self.width * (0.26 if is_landscape else 0.30))
            elif align_mode == "right":
                return int(self.width * (0.74 if is_landscape else 0.70))
            else:
                return int(self.width * 0.50)

    def _get_safe_text_width(self, scene: Dict[str, Any]) -> int:
        """
        Largeur maximale sécurisée du texte pour ne JAMAIS empiéter sur le sujet filmé.
        """
        align_mode = scene.get("align", "right")
        if align_mode in ("left", "right"):
            if self.is_card:
                return int(self.region_w * 0.44)
            else:
                is_landscape = self.width >= self.height
                return int(self.width * (0.42 if is_landscape else 0.46))
        return self.safe_w

    def _clamp_head_y(self, target_cy: int, total_h: int, max_dy: float = 0.0) -> Tuple[int, int]:
        """
        Enforce strict vertical bounds for 16:9 horizontal layout:
        - Nominal center between 40% and 55% of height.
        - Bottom-most pixel (top_y + total_h + max_dy) strictly <= 66.6% height (never in lower third).
        - For 9:16 vertical and Card 1:1, leaves target_cy untouched.
        Returns (clamped_top_y, clamped_cy).
        """
        if self.width >= self.height and not self.is_card:
            min_cy = int(self.height * 0.36)
            max_cy = int(self.height * 0.52)
            cy = max(min_cy, min(max_cy, target_cy))
            top_y = cy - total_h // 2
            eff_max_dy = max_dy * (self.height / 1080.0)
            max_lower_third_y = int(self.height * (2.0 / 3.0))
            if top_y + total_h + eff_max_dy > max_lower_third_y:
                top_y = int(max_lower_third_y - total_h - eff_max_dy)
                cy = top_y + total_h // 2
                cy = max(min_cy, min(max_cy, cy))
                top_y = cy - total_h // 2
            return top_y, cy
        else:
            top_y = target_cy - total_h // 2
            return top_y, target_cy

    def _composite_head_lockup(self, frame_rgba: Image.Image, scene: Dict[str, Any], t: float) -> Image.Image:
        """
        Composite un lockup asymétrique 2 niveaux sur la vidéo :
        - Amorce en petit au-dessus (slide_side ralenti)
        - Mot géant en dessous (slide_up ralenti ou flicker)
        - Alignement strict dans l'espace vide (right ou left) et espacement vertical resserré (14px).
        """
        overlay = Image.new("RGBA", frame_rgba.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        words = scene.get("words", [])
        small_words = [w for w in words if w.get("tier") != "giant"]
        giant_words = [w for w in words if w.get("tier") == "giant"]
        align_mode = scene.get("align", "right")

        target_cx = self._get_scene_anchor_cx(scene)
        target_cy = self.head_center_y
        safe_w = self._get_safe_text_width(scene)

        s_size = self._tier_size("small", is_broll=False)
        g_size = self._tier_size("giant", is_broll=False)
        vertical_gap = 6  # Espacement vertical resserré sans collision (6px au lieu de 14px)
        is_diff = bool(scene.get("blend_mode") == "difference" or any(w.get("blend_mode") == "difference" for w in words))

        # 1. Mesure et dimensionnement des polices
        s_text = " ".join(w["text"] for w in small_words) if small_words else ""
        g_text = " ".join(w["text"] for w in giant_words) if giant_words else ""

        s_font, s_w, s_h = self._fit_line_font(s_text, s_size, safe_w) if s_text else (None, 0, 0)
        g_font, g_w, g_h = self._fit_line_font(g_text, g_size, safe_w, grotesque=True) if g_text else (None, 0, 0)

        total_h = (s_h + vertical_gap + g_h) if (s_text and g_text) else (g_h or s_h)
        top_y, target_cy = self._clamp_head_y(self.head_center_y, total_h, max_dy=55.0)

        # 2. Positionnement horizontal : texte toujours aligné à GAUCHE dans son bloc
        block_w = max(s_w, g_w)
        if s_text and g_text:
            if align_mode == "right":
                right_edge = min(self.region_x + self.region_w - 70, target_cx + block_w // 2)
                block_left_x = float(right_edge - block_w)
            elif align_mode == "left":
                block_left_x = float(max(self.region_x + 70, target_cx - block_w // 2))
            else:
                block_left_x = float(target_cx - block_w / 2.0)
            s_x = block_left_x
            g_x = block_left_x
            s_y = top_y
            g_y = top_y + s_h + vertical_gap
        elif g_text:
            if align_mode == "right":
                right_edge = min(self.region_x + self.region_w - 70, target_cx + g_w // 2)
                block_left_x = float(right_edge - g_w)
            elif align_mode == "left":
                block_left_x = float(max(self.region_x + 70, target_cx - g_w // 2))
            else:
                block_left_x = float(target_cx - g_w / 2.0)
            g_x = block_left_x
            g_y = top_y
            s_x, s_y = 0, 0
        else:
            if align_mode == "right":
                right_edge = min(self.region_x + self.region_w - 70, target_cx + s_w // 2)
                block_left_x = float(right_edge - s_w)
            elif align_mode == "left":
                block_left_x = float(max(self.region_x + 70, target_cx - s_w // 2))
            else:
                block_left_x = float(target_cx - s_w / 2.0)
            s_x = block_left_x
            s_y = top_y
            g_x, g_y = 0, 0

        # 3. Dessin des mots d'amorce (setup)
        if small_words and s_font:
            cur_x = float(s_x)
            space_w = getattr(s_font, "size", s_size) * 0.25
            for w in small_words:
                w_st = float(w["start"])
                is_spk = t >= w_st - 0.005
                ww, _ = self._measure_tracked(w["text"], s_font)
                if is_spk:
                    age = max(0.0, t - w_st)
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "slide_side"),
                        age,
                        self._resolve_color(w.get("color", "white")),
                        is_spoken=True,
                        direction_x=1.0 if align_mode != "left" else -1.0,
                    )
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, s_y + dy, w["text"], s_font, col, shadow=not is_diff)
                cur_x += ww + space_w

        # 4. Dessin du/des mot(s) géant(s)
        if giant_words and g_font:
            cur_x = float(g_x)
            space_w = getattr(g_font, "size", g_size) * 0.25
            for w in giant_words:
                w_st = float(w["start"])
                is_spk = t >= w_st - 0.005
                ww, _ = self._measure_tracked(w["text"], g_font)
                if is_spk:
                    age = max(0.0, t - w_st)
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "slide_up"),
                        age,
                        self._resolve_color(w.get("color", "white")),
                        is_spoken=True,
                    )
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, g_y + dy, w["text"], g_font, col, shadow=not is_diff)
                cur_x += ww + space_w

        if is_diff:
            diff_rgb = ImageChops.difference(frame_rgba.convert("RGB"), overlay.convert("RGB"))
            alpha_mask = overlay.split()[3]
            return Image.composite(diff_rgb.convert("RGBA"), frame_rgba, alpha_mask)

        return Image.alpha_composite(frame_rgba, overlay)

    def _composite_head_bar_punch(self, frame_rgba: Image.Image, scene: Dict[str, Any], t: float) -> Image.Image:
        """
        Amorce rapide -> barre de chargement 4 blocs ▪▪▪▪ (0.12s)
        -> mot choc descendant de haut en bas (slide_down) avec décélération ease-out.
        """
        overlay = Image.new("RGBA", frame_rgba.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        words = scene.get("words", [])
        setup_words = [w for w in words if w.get("role") != "punch"]
        punch_words = [w for w in words if w.get("role") == "punch"]
        if not punch_words and words:
            punch_words = [words[-1]]
            setup_words = words[:-1]

        punch_start = float(punch_words[0]["start"])
        last_setup_end = float(setup_words[-1]["end"]) if setup_words else punch_start
        use_bar = bool(scene.get("loader_bar", True))
        gap = punch_start - last_setup_end

        if use_bar and gap >= 0.10:
            bar_dur = min(0.15, gap)
            bar_start = max(last_setup_end, punch_start - bar_dur)
        else:
            use_bar = False
            bar_start = punch_start

        cx = self._get_scene_anchor_cx(scene)
        cy = self.head_center_y
        safe_w = self._get_safe_text_width(scene)

        s_size = self._tier_size("small", is_broll=False)
        g_size = self._tier_size("giant", is_broll=False)
        is_diff = bool(scene.get("blend_mode") == "difference" or any(w.get("blend_mode") == "difference" for w in words))

        align_mode = scene.get("align", "right")
        s_text = " ".join(w["text"] for w in setup_words) if setup_words else ""
        s_font, sw, sh = self._fit_line_font(s_text, s_size, safe_w) if s_text else (None, 0, 0)

        p_text = " ".join(w["text"] for w in punch_words) if punch_words else ""
        p_font, gw, gh = self._fit_line_font(p_text, g_size, safe_w, grotesque=True) if p_text else (None, 0, 0)

        block_w = max(sw, gw)
        if align_mode == "right":
            right_edge = min(self.region_x + self.region_w - 70, cx + block_w // 2)
            block_left_x = float(right_edge - block_w)
        elif align_mode == "left":
            block_left_x = float(max(self.region_x + 70, cx - block_w // 2))
        else:
            block_left_x = float(cx - block_w / 2.0)
        s_base_x = block_left_x
        p_base_x = block_left_x

        max_h = max(sh, gh, 20)
        _, cy = self._clamp_head_y(self.head_center_y, max_h, max_dy=0.0)

        if t < bar_start and setup_words and s_font:
            space_w = getattr(s_font, "size", s_size) * 0.25
            cur_x = s_base_x
            for w in setup_words:
                w_st = float(w["start"])
                ww, _ = self._measure_tracked(w["text"], s_font)
                if t >= w_st - 0.005:
                    age = max(0.0, t - w_st)
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "slide_side"), age, COLOR_WHITE, is_spoken=True,
                        direction_x=1.0 if align_mode != "left" else -1.0,
                    )
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, cy - sh // 2 + dy, w["text"], s_font, col, shadow=not is_diff)
                cur_x += ww + space_w
        elif t < punch_start - 0.05 and use_bar:
            # Affichage de la barre de chargement 4 blocs (alignée sur le texte)
            prog = (t - bar_start) / max(0.02, (punch_start - 0.05) - bar_start)
            bar_total_w = 4 * 52 + 3 * 10
            bar_cx = int(block_left_x + bar_total_w // 2)
            self._draw_loader_bar(overlay, bar_cx, cy, COLOR_WHITE, progress=prog)
        elif t < punch_start:
            # Silence visuel 2 frames (0.05s) avant impact
            pass
        elif punch_words and p_font:
            # Impact mot géant descendant de haut en bas (slide_down)
            space_w = getattr(p_font, "size", g_size) * 0.25
            cur_x = p_base_x
            for w in punch_words:
                w_st = float(w["start"])
                ww, _ = self._measure_tracked(w["text"], p_font)
                if t >= w_st - 0.005:
                    age = max(0.0, t - w_st)
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "slide_down"), age, COLOR_WHITE, is_spoken=True
                    )
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, cy - gh // 2 + dy, w["text"], p_font, col, shadow=not is_diff)
                cur_x += ww + space_w

        if is_diff:
            diff_rgb = ImageChops.difference(frame_rgba.convert("RGB"), overlay.convert("RGB"))
            alpha_mask = overlay.split()[3]
            return Image.composite(diff_rgb.convert("RGBA"), frame_rgba, alpha_mask)

        return Image.alpha_composite(frame_rgba, overlay)

    def _composite_head_flicker_punch(self, frame_rgba: Image.Image, scene: Dict[str, Any], t: float) -> Image.Image:
        """
        Amorce rapide -> court blanc (2 frames) -> clignotement / flicker du mot choc
        montant de bas en haut (slide_up).
        """
        overlay = Image.new("RGBA", frame_rgba.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)

        words = scene.get("words", [])
        setup_words = [w for w in words if w.get("role") != "punch"]
        punch_words = [w for w in words if w.get("role") == "punch"]
        if not punch_words and words:
            punch_words = [words[-1]]
            setup_words = words[:-1]

        punch_start = float(punch_words[0]["start"])
        blank_gap_start = max(float(scene["start"]), punch_start - 0.06)

        cx = self._get_scene_anchor_cx(scene)
        cy = self.head_center_y
        safe_w = self._get_safe_text_width(scene)

        s_size = self._tier_size("small", is_broll=False)
        g_size = self._tier_size("giant", is_broll=False)
        is_diff = bool(scene.get("blend_mode") == "difference" or any(w.get("blend_mode") == "difference" for w in words))

        align_mode = scene.get("align", "right")
        s_text = " ".join(w["text"] for w in setup_words) if setup_words else ""
        s_font, sw, sh = self._fit_line_font(s_text, s_size, safe_w) if s_text else (None, 0, 0)

        p_text = " ".join(w["text"] for w in punch_words) if punch_words else ""
        p_font, gw, gh = self._fit_line_font(p_text, g_size, safe_w, grotesque=True) if p_text else (None, 0, 0)

        block_w = max(sw, gw)
        if align_mode == "right":
            right_edge = min(self.region_x + self.region_w - 70, cx + block_w // 2)
            block_left_x = float(right_edge - block_w)
        elif align_mode == "left":
            block_left_x = float(max(self.region_x + 70, cx - block_w // 2))
        else:
            block_left_x = float(cx - block_w / 2.0)
        s_base_x = block_left_x
        p_base_x = block_left_x

        max_h = max(sh, gh)
        _, cy = self._clamp_head_y(self.head_center_y, max_h, max_dy=45.0)

        if t < blank_gap_start and setup_words and s_font:
            space_w = getattr(s_font, "size", s_size) * 0.25
            cur_x = s_base_x
            for w in setup_words:
                w_st = float(w["start"])
                ww, _ = self._measure_tracked(w["text"], s_font)
                if t >= w_st - 0.005:
                    age = max(0.0, t - w_st)
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "slide_side"), age, COLOR_WHITE, is_spoken=True,
                        direction_x=1.0 if align_mode != "left" else -1.0,
                    )
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, cy - sh // 2 + dy, w["text"], s_font, col, shadow=not is_diff)
                cur_x += ww + space_w
        elif t < punch_start:
            # 2 frames de blanc / silence visuel
            pass
        elif punch_words and p_font:
            # Arrivée du mot choc avec flicker (clignotement) et montée ralentie (slide_up)
            space_w = getattr(p_font, "size", g_size) * 0.25
            cur_x = p_base_x
            for w in punch_words:
                w_st = float(w["start"])
                ww, _ = self._measure_tracked(w["text"], p_font)
                if t >= w_st - 0.005:
                    age = max(0.0, t - w_st)
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "flicker"), age, COLOR_WHITE, is_spoken=True
                    )
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, cy - gh // 2 + dy, w["text"], p_font, col, shadow=not is_diff)
                cur_x += ww + space_w

        if is_diff:
            diff_rgb = ImageChops.difference(frame_rgba.convert("RGB"), overlay.convert("RGB"))
            alpha_mask = overlay.split()[3]
            return Image.composite(diff_rgb.convert("RGBA"), frame_rgba, alpha_mask)

        return Image.alpha_composite(frame_rgba, overlay)

    def _composite_head_ghost(self, frame_rgba: Image.Image, scene: Dict[str, Any], t: float) -> Image.Image:
        """
        Phase cinétique audio-synchronisée transparent-vers-opaque (head_ghost / head_fade_sync) :
        - Pré-affichage tamisé / semi-transparent (alpha ~32%, 82/255) de tous les mots non encore prononcés.
        - Dès que le mot est atteint (t >= w_start), son opacité monte en rampe douce ease-out (~0.11s)
          jusqu'à 100% (alpha 255).
        - Reste à 100% opaque en blanc pur (#FFFFFF) jusqu'à la fin de la clause.
        - Positionné dans la zone médiane verticale (40%-55%), hors du tiers inférieur.
        """
        overlay = Image.new("RGBA", frame_rgba.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        words = scene.get("words", [])
        if not words:
            return frame_rgba

        cx = self._get_scene_anchor_cx(scene)
        safe_w = self._get_safe_text_width(scene)
        align_mode = scene.get("align", "right")
        m_size = self._tier_size("medium", is_broll=False)
        is_diff = bool(scene.get("blend_mode") == "difference" or any(w.get("blend_mode") == "difference" for w in words))

        line_text = " ".join(w["text"] for w in words)
        font, tw, th = self._fit_line_font(line_text, m_size, safe_w)
        space_w = getattr(font, "size", m_size) * 0.25

        top_y, cy = self._clamp_head_y(self.head_center_y, th, max_dy=0.0)

        # Ancrage horizontal stable calé sur l'espace vide
        if align_mode == "left":
            left_edge = max(self.region_x + 70, cx - tw // 2)
            cur_x = float(left_edge)
        elif align_mode == "right":
            right_edge = min(self.region_x + self.region_w - 70, cx + tw // 2)
            cur_x = float(right_edge - tw)
        else:
            cur_x = float(cx - tw / 2.0)

        for w in words:
            w_st = float(w["start"])
            ww, _ = self._measure_tracked(w["text"], font)
            is_spoken = (t >= w_st - 0.005)
            age = max(0.0, t - w_st) if is_spoken else 0.0
            dx, dy, col = self._calculate_animation_offset_and_alpha(
                "opacity_reveal",
                age,
                COLOR_WHITE,
                is_spoken=is_spoken,
            )
            if col[3] > 0:
                self._draw_tracked_text(draw, cur_x + dx, cy - th // 2 + dy, w["text"], font, col, shadow=not is_diff)
            cur_x += ww + space_w

        if is_diff:
            diff_rgb = ImageChops.difference(frame_rgba.convert("RGB"), overlay.convert("RGB"))
            alpha_mask = overlay.split()[3]
            return Image.composite(diff_rgb.convert("RGBA"), frame_rgba, alpha_mask)

        return Image.alpha_composite(frame_rgba, overlay)

    def _composite_head_fade_sync(self, frame_rgba: Image.Image, scene: Dict[str, Any], t: float) -> Image.Image:
        """Alias pour la phase cinétique audio-synchronisée transparent-vers-opaque."""
        return self._composite_head_ghost(frame_rgba, scene, t)

    def _composite_head_bw_focus(self, frame_rgba: Image.Image, scene: Dict[str, Any], t: float) -> Image.Image:
        """Passage dramatique de la vidéo en Noir & Blanc contrasté avec mot entre crochets ou centré."""
        region_crop = frame_rgba.crop((self.region_x, self.region_y, self.region_x + self.region_w, self.region_y + self.region_h))
        gray = ImageOps.grayscale(region_crop.convert("RGB"))
        gray = ImageEnhance.Contrast(gray).enhance(1.28)
        bw_rgba = gray.convert("RGBA")

        out = frame_rgba.copy()
        if self.is_card:
            mask = self._get_card_mask()
            out.paste(bw_rgba, (self.region_x, self.region_y), mask)
        else:
            out.paste(bw_rgba, (0, 0))

        overlay = Image.new("RGBA", out.size, (0, 0, 0, 0))
        draw = ImageDraw.Draw(overlay)
        words = scene.get("words", [])
        cx = self._get_scene_anchor_cx(scene)
        cy = self.head_center_y
        safe_w = self._get_safe_text_width(scene)

        m_size = self._tier_size("medium", is_broll=False)
        line_text = " ".join(w["text"] for w in words)
        font, tw, th = self._fit_line_font(line_text, m_size, safe_w)
        space_w = getattr(font, "size", m_size) * 0.25
        top_y, cy = self._clamp_head_y(self.head_center_y, th, max_dy=55.0)
        cur_x = cx - tw / 2.0

        for w in words:
            w_st = float(w["start"])
            ww, _ = self._measure_tracked(w["text"], font)
            if t >= w_st - 0.005:
                age = max(0.0, t - w_st)
                dx, dy, col = self._calculate_animation_offset_and_alpha(
                    w.get("anim", "slide_up"), age, COLOR_WHITE, is_spoken=True
                )
                if col[3] > 0:
                    self._draw_tracked_text(draw, cur_x + dx, cy - th // 2 + dy, w["text"], font, col, shadow=True)
            cur_x += ww + space_w

        return Image.alpha_composite(out, overlay)

    def _composite_broll_card(self, frame_rgba: Image.Image, scene: Dict[str, Any], t: float) -> Image.Image:
        """
        Composite une carte B-Roll Motion Graphic plein cadre :
        - Rouge Rubis (#D62828), Émeraude (#00998A) ou Inversion Crème (#EAE6E8)
        - Ombre gobo cinétique et ponctuation architecturale géante (! ou ?)
        - Animation cinétique complète : amorce mot à mot avec slide_side amorti,
          transition fluide via barre rythmique 4 blocs ▪▪▪▪ avec fondu,
          et impact explosif du mot géant (slide_up + flicker sur pause).
        - AUCUNE incrustation vidéo miniature (100% motion graphic typographique).
        """
        s_type = scene.get("type", "broll_crimson")
        is_light = s_type == "broll_light"
        if is_light:
            base_rgb = COLOR_LIGHT_BG[:3]
            punct_col = COLOR_CRIMSON
            bar_col = COLOR_CRIMSON
        elif s_type == "broll_emerald":
            base_rgb = COLOR_EMERALD[:3]
            punct_col = COLOR_WHITE
            bar_col = COLOR_WHITE
        else:
            base_rgb = COLOR_CRIMSON[:3]
            punct_col = COLOR_WHITE
            bar_col = COLOR_WHITE

        card_img = self._render_broll_background(base_rgb, t_rel=t, is_light=is_light)

        punct_char = scene.get("giant_punct", "!")
        punct_style = scene.get("punct_style", "right_vertical")
        if punct_char:
            punct_layer = self._get_giant_punctuation_layer(punct_char, punct_style, punct_col)
            card_img = Image.alpha_composite(card_img, punct_layer)

        draw = ImageDraw.Draw(card_img)
        words = scene.get("words", [])
        setup_words = [w for w in words if w.get("role") != "punch"]
        punch_words = [w for w in words if w.get("role") == "punch"]
        if not punch_words and words:
            punch_words = words
            setup_words = []

        # Zone de sécurité stricte opposée à la ponctuation
        if punct_char and punct_style == "right_vertical":
            left_bound = int(self.region_w * 0.06)
            right_bound = int(self.region_w * 0.72)
            text_cx = (left_bound + right_bound) // 2
            max_text_w = right_bound - left_bound
        elif punct_char and punct_style == "left_tilted":
            left_bound = int(self.region_w * 0.30)
            right_bound = int(self.region_w * 0.94)
            text_cx = (left_bound + right_bound) // 2
            max_text_w = right_bound - left_bound
        else:
            text_cx = self.region_w // 2
            max_text_w = int(self.region_w * 0.82)

        text_cy = int(self.region_h * 0.38)
        s_size = self._tier_size("small", is_broll=True)
        g_size = self._tier_size("giant", is_broll=True)

        if setup_words and punch_words:
            punch_start = float(punch_words[0]["start"])
            last_setup_end = float(setup_words[-1]["end"])
            use_bar = bool(scene.get("loader_bar", True))
            gap = punch_start - last_setup_end

            # La barre de transition n'intervient que s'il y a un réel silence respiratoire
            if use_bar and gap >= 0.10:
                bar_dur = min(0.20, gap)
                bar_start = max(last_setup_end, punch_start - bar_dur)
            else:
                use_bar = False
                bar_start = punch_start

            # Positionnement 2 niveaux : amorce en petit au-dessus (setup_y), punch géant en dessous (punch_y)
            # Alignement strict à gauche (fer à gauche) et espacement vertical resserré (8px)
            s_text = " ".join(w["text"] for w in setup_words)
            s_font, sw, sh = self._fit_line_font(s_text, s_size, max_text_w)
            s_space_w = getattr(s_font, "size", s_size) * 0.25

            p_text = " ".join(w["text"] for w in punch_words)
            p_font, gw, gh = self._fit_line_font(p_text, g_size, max_text_w, grotesque=True)
            p_space_w = getattr(p_font, "size", g_size) * 0.25

            broll_left_x = float(left_bound)
            s_base_x = broll_left_x
            p_base_x = broll_left_x

            broll_gap = 8
            total_broll_h = sh + broll_gap + gh
            top_y = text_cy - total_broll_h // 2
            setup_y = top_y + sh // 2
            punch_y = top_y + sh + broll_gap + gh // 2

            # 1. Dessin des mots d'amorce (setup_words) - Position spatiale 100% fixe (ZÉRO décalage horizontal)
            cur_x = s_base_x
            for w in setup_words:
                w_st = float(w["start"])
                ww, _ = self._measure_tracked(w["text"], s_font)
                if t >= w_st - 0.005:
                    age = max(0.0, t - w_st)
                    base_c = self._resolve_color(w.get("color", "white" if not is_light else "crimson"))
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "slide_side"), age, base_c, is_spoken=True
                    )
                    # L'amorce reste visible même après l'arrivée du mot géant pour un lockup 2 niveaux riche
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, setup_y - sh // 2 + dy, w["text"], s_font, col, shadow=False)
                cur_x += ww + s_space_w

            # 2. Barre de chargement 4 blocs ▪▪▪▪ pendant le silence (alignée à gauche)
            if use_bar and bar_start <= t < punch_start:
                t_trans = (t - bar_start) / max(0.02, punch_start - bar_start)
                bar_total_w = 4 * 52 + 3 * 10
                bar_cx = int(broll_left_x + bar_total_w // 2)
                self._draw_loader_bar(card_img, bar_cx, text_cy - 12, bar_col, progress=t_trans)

            # 3. Arrivée explosive du mot géant (punch_words) au-dessous de l'amorce
            if t >= punch_start:
                cur_x = p_base_x
                for w in punch_words:
                    w_st = float(w["start"])
                    ww, _ = self._measure_tracked(w["text"], p_font)
                    if t >= w_st - 0.005:
                        age = max(0.0, t - w_st)
                        base_c = self._resolve_color(w.get("color", "white" if not is_light else "crimson"))
                        dx, dy, col = self._calculate_animation_offset_and_alpha(
                            w.get("anim", "slide_up"), age, base_c, is_spoken=True
                        )
                        if col[3] > 0:
                            self._draw_tracked_text(draw, cur_x + dx, punch_y - gh // 2 + dy, w["text"], p_font, col, shadow=False)
                    cur_x += ww + p_space_w
        else:
            p_text = " ".join(w["text"] for w in words)
            p_font, gw, gh = self._fit_line_font(p_text, g_size, max_text_w, grotesque=True)
            cur_x = float(left_bound)
            space_w = getattr(p_font, "size", g_size) * 0.25
            for w in words:
                w_st = float(w["start"])
                ww, _ = self._measure_tracked(w["text"], p_font)
                if t >= w_st - 0.005:
                    age = max(0.0, t - w_st)
                    base_c = self._resolve_color(w.get("color", "white" if not is_light else "crimson"))
                    dx, dy, col = self._calculate_animation_offset_and_alpha(
                        w.get("anim", "slide_up"), age, base_c, is_spoken=True
                    )
                    if col[3] > 0:
                        self._draw_tracked_text(draw, cur_x + dx, text_cy - gh // 2 + dy, w["text"], p_font, col, shadow=False)
                cur_x += ww + space_w

        out = frame_rgba.copy()
        if self.is_card:
            mask = self._get_card_mask()
            out.paste(card_img, (self.region_x, self.region_y), mask)
        else:
            out.paste(card_img, (0, 0))
        return out

    def render_frame_at_time(
        self,
        base_frame: Image.Image,
        plan: Dict[str, Any],
        t: float,
    ) -> Image.Image:
        """Composite la scène active à l'instant t sur la frame vidéo."""
        frame_rgba = base_frame.convert("RGBA")
        scenes = plan.get("scenes", [])
        active_scene = None
        for sc in scenes:
            if float(sc["start"]) - 0.005 <= t <= float(sc["end"]) + 0.015:
                active_scene = sc
                break

        if active_scene is None:
            return frame_rgba.convert("RGB")

        s_type = active_scene.get("type", "head_lockup")
        if s_type == "head_lockup":
            res = self._composite_head_lockup(frame_rgba, active_scene, t)
        elif s_type == "head_bar_punch":
            res = self._composite_head_bar_punch(frame_rgba, active_scene, t)
        elif s_type == "head_flicker_punch":
            res = self._composite_head_flicker_punch(frame_rgba, active_scene, t)
        elif s_type in ("head_ghost", "head_fade_sync"):
            res = self._composite_head_ghost(frame_rgba, active_scene, t)
        elif s_type == "head_bw_focus":
            res = self._composite_head_bw_focus(frame_rgba, active_scene, t)
        elif s_type in ("broll_crimson", "broll_light", "broll_emerald"):
            res = self._composite_broll_card(frame_rgba, active_scene, t)
        else:
            res = self._composite_head_lockup(frame_rgba, active_scene, t)

        return res.convert("RGB")

    def render_overlay(
        self,
        input_video: str,
        output_video: str,
        plan: Dict[str, Any],
        start: float = 0.0,
        duration: Optional[float] = None,
        excluded_intervals=(),
        preferred_encoder: str = "auto",
    ) -> bool:
        """
        Lit la vidéo source via PyAV, composite les scènes Motion (Talking-Head + B-Roll Motion Graphic)
        image par image en mémoire et encode directement vers FFmpeg avec l'audio synchronisé.
        """
        import av
        from tools.ffmpeg import get_optimal_encoder

        validate_motion_plan(plan)
        container = av.open(input_video)
        v_stream = container.streams.video[0]
        self.width = v_stream.width
        self.height = v_stream.height
        self.fps = float(v_stream.average_rate or 30.0)

        if not self.is_card:
            self.region_x = 0
            self.region_y = 0
            self.region_w = self.width
            self.region_h = self.height
            if self.width >= self.height:
                self.safe_w = min(1400, int(self.width * 0.85))
                self.head_center_y = int(self.height * 0.43)  # ~464 px en 1080p paysage (rehaussé légèrement, zone médiane 38%-50%, bas <= 66.6%)
            else:
                self.safe_w = min(920, int(self.width * 0.86))
                self.head_center_y = int(self.height * 0.20)  # ~384 px en 9:16 portrait (strictement dans le 1/3 supérieur, bas <= 480px < 640px)
            self.broll_center_y = int(self.height * 0.50)
            self._gobo_tile = None
            self._punct_cache.clear()

        ffmpeg_exe = get_ffmpeg_exe()
        enc_name, enc_flags = get_optimal_encoder(preferred_encoder)

        def _run_encode(encoder: str, flags: List[str]) -> Tuple[int, str]:
            cmd = [
                ffmpeg_exe,
                "-y",
                "-f", "rawvideo",
                "-vcodec", "rawvideo",
                "-pix_fmt", "rgb24",
                "-s", f"{self.width}x{self.height}",
                "-r", f"{self.fps:.4f}",
                "-i", "-",
                "-ss", str(start),
            ]
            if duration is not None:
                cmd.extend(["-t", str(duration)])
            cmd.extend([
                "-i", input_video,
                "-map", "0:v:0",
                "-map", "1:a:0?",
                "-c:v", encoder,
                *flags,
                "-pix_fmt", "yuv420p",
                "-c:a", "aac",
                "-b:a", "192k",
                "-movflags", "+faststart",
                "-shortest",
                str(output_video),
            ])

            proc = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
            )
            stderr_chunks: List[bytes] = []

            def _drain_stderr():
                try:
                    assert proc.stderr is not None
                    for chunk in iter(lambda: proc.stderr.read(4096), b""):
                        stderr_chunks.append(chunk)
                except Exception:
                    pass

            drain_thread = threading.Thread(target=_drain_stderr, daemon=True)
            drain_thread.start()

            local_container = av.open(input_video)
            local_v = local_container.streams.video[0]
            frame_idx = 0
            try:
                for frame in local_container.decode(local_v):
                    if frame.pts is not None and local_v.time_base is not None:
                        t_sec = float(frame.pts * local_v.time_base) - start
                    else:
                        t_sec = (frame_idx / self.fps) - start
                    if t_sec < -0.001:
                        frame_idx += 1
                        continue
                    if duration is not None and t_sec > duration + 0.05:
                        break

                    pil_img = frame.to_image()
                    out_img = (
                        pil_img.convert("RGB") if any(left <= t_sec < right for left, right in excluded_intervals)
                        else self.render_frame_at_time(pil_img, plan, max(0.0, t_sec))
                    )
                    assert proc.stdin is not None
                    proc.stdin.write(out_img.tobytes())
                    frame_idx += 1
            except BrokenPipeError:
                pass
            finally:
                local_container.close()
                if proc.stdin:
                    try:
                        proc.stdin.close()
                    except Exception:
                        pass

            proc.wait()
            drain_thread.join(timeout=2.0)
            err_text = b"".join(stderr_chunks).decode("utf-8", errors="replace")
            return proc.returncode, err_text

        container.close()
        print(f"[Motion Renderer] 🎬 Streaming mémoire direct (Typography-in-Motion B-Roll vers FFmpeg via {enc_name})...", flush=True)
        rc, err = _run_encode(enc_name, enc_flags)
        if rc != 0 and enc_name != "libx264":
            print(f"[Motion Renderer] ⚠️ Repli automatique de '{enc_name}' vers 'libx264'...", flush=True)
            rc, err = _run_encode("libx264", ["-preset", "veryfast", "-crf", "20"])

        if rc != 0 or not os.path.exists(output_video) or os.path.getsize(output_video) < 1024:
            raise RuntimeError(f"Échec de l'encodage Motion B-Roll (code={rc}): {err[-400:]}")

        print(f"[Motion Renderer] ✅ Export réussi : {output_video}", flush=True)
        return True
