"""
Module de détection automatique des sous-titres incrustés par vision par ordinateur (Shorty Vision).
Analyse les flux vidéo à la recherche de texte hardcodé (contour contrasté, alignement horizontal,
zone inférieure ou médiane) afin de désactiver automatiquement l'incrustation de sous-titres (--no-subs)
et éviter toute superposition disgracieuse sur les vidéos déjà éditées ou les clippers.
"""

import os
from pathlib import Path
from typing import Dict, Any, Union, Optional, Tuple
import cv2
import numpy as np

def count_subtitle_characters_in_frame(frame: np.ndarray, is_vertical: bool = False) -> int:
    """Nombre de caractères de sous-titres dans une image."""
    return len(characters(frame, is_vertical))


def characters(frame: np.ndarray, is_vertical: bool = False) -> list:
    """
    Analyse une seule image pour détecter des caractères de sous-titres typiques
    (texte clair blanc/jaune avec bordure sombre contrastée).
    Retourne les caractères alignés sur une ligne horizontale : (gauche, haut, largeur, hauteur) dans l'image.
    """
    if frame is None or frame.size == 0:
        return []

    h, w = frame.shape[:2]
    scale = h / 1080.0

    # Zone d'analyse (Region of Interest) selon le format :
    # - Format vertical (9:16) : sous-titres de clippers généralement entre 54% et 82%
    # - Format horizontal (16:9) : sous-titres classiques centrés en bas entre 74% et 92%
    if is_vertical or (h > w):
        y0, y1 = int(h * 0.54), int(h * 0.82)
        x0, x1 = int(w * 0.10), int(w * 0.90)
    else:
        y0, y1 = int(h * 0.74), int(h * 0.92)
        x0, x1 = int(w * 0.20), int(w * 0.80)

    roi = frame[y0:y1, x0:x1]
    if roi.size == 0:
        return []

    gray = cv2.cvtColor(roi, cv2.COLOR_BGR2GRAY)
    hsv = cv2.cvtColor(roi, cv2.COLOR_BGR2HSV)

    # 1. Masque des pixels très clairs (blanc éclatant ou jaune sous-titre saturé)
    white_mask = (gray >= 218).astype(np.uint8) * 255
    yellow_mask = cv2.inRange(hsv, np.array([18, 90, 180]), np.array([32, 255, 255]))
    bright_mask = cv2.bitwise_or(white_mask, yellow_mask)

    # 2. Extraction des composantes connexes
    num_labels, labels, stats, _ = cv2.connectedComponentsWithStats(bright_mask, connectivity=8)
    if num_labels <= 1:
        return []

    # Bornes géométriques d'un caractère de sous-titre adaptées à la résolution
    min_h = int(14 * scale)
    max_h = int(85 * scale)
    min_w = int(6 * scale)
    max_w = int(110 * scale)

    confirmed_chars = []
    roi_center_x = (x1 - x0) / 2.0

    for i in range(1, num_labels):
        x, y, bw, bh, area = stats[i]
        if not (min_h <= bh <= max_h and min_w <= bw <= max_w):
            continue

        fill = area / max(1, bw * bh)
        if not (0.22 <= fill <= 0.82):
            continue

        # Centrage horizontal individuel : les lettres de sous-titre sont dans les 75% centraux
        char_center = x + bw / 2.0
        if abs(char_center - roi_center_x) > (roi_center_x * 0.75):
            continue

        # 3. Vérification de la bordure sombre contrastée (drop-shadow / stroke noir)
        pad = max(2, int(3 * scale))
        bx0, by0 = max(0, x - pad), max(0, y - pad)
        bx1, by1 = min(roi.shape[1], x + bw + pad), min(roi.shape[0], y + bh + pad)

        comp_crop = (labels[by0:by1, bx0:bx1] == i).astype(np.uint8)
        gray_crop = gray[by0:by1, bx0:bx1]

        dilated = cv2.dilate(comp_crop, cv2.getStructuringElement(cv2.MORPH_RECT, (3, 3)))
        border = cv2.subtract(dilated, comp_crop)

        if np.count_nonzero(border) > 0:
            border_vals = gray_crop[border == 1]
            dark_ratio = np.mean(border_vals < 80)
            contrast = np.mean(gray_crop[comp_crop == 1]) - np.mean(border_vals)

            if dark_ratio >= 0.40 and contrast >= 80:
                confirmed_chars.append((x, y, bw, bh))

    if len(confirmed_chars) < 2:
        return []

    # 4. Vérifier l'alignement sur une même ligne horizontale
    lines_count = 0
    for i in range(len(confirmed_chars)):
        for j in range(i + 1, len(confirmed_chars)):
            c1, c2 = confirmed_chars[i], confirmed_chars[j]
            y_diff = abs(c1[1] - c2[1])
            x_dist = abs(c1[0] - c2[0])
            if y_diff <= (14 * scale) and x_dist <= (220 * scale):
                lines_count += 1

    return [(x0 + x, y0 + y, bw, bh) for x, y, bw, bh in confirmed_chars] if lines_count >= 1 else []

_VISION_SUBS_CACHE: Dict[Tuple[str, int, int, int, float], Dict[str, Any]] = {}


def detect_caption_intervals(video_path, start, end, step=0.2):
    """Return clip-relative intervals with persistent subtitle-like lines."""
    cap = cv2.VideoCapture(str(Path(video_path).resolve()))
    if not cap.isOpened():
        cap.release()
        raise ValueError(f"Lecture impossible pour la détection de sous-titres : {video_path}")
    duration = end - start
    intervals = []
    run_start = None
    count = 0
    # One jump to the start, then every picture in order: a jump per sample decodes the same pictures again and again.
    # The place of a picture comes from its own time, because a screen recording has no steady rate.
    fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
    cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
    ok, frame = cap.read()

    def place():
        return int(cap.get(cv2.CAP_PROP_POS_MSEC) / 1000 * fps + 0.5)

    try:
        for rel in np.arange(0, duration + step / 2, step):
            pos = min(float(rel), max(0, duration - 0.035))
            wanted = int((start + pos) * fps + 0.5)
            moved = False
            while ok and place() < wanted:
                ok = moved = cap.grab()
            if moved:
                ok, frame = cap.retrieve()
            if ok and count_subtitle_characters_in_frame(frame) >= 2:
                if run_start is None:
                    run_start = pos
                count += 1
            else:
                if count >= 2:
                    intervals.append((max(0, run_start - step / 2), pos))
                run_start, count = None, 0
        if count >= 2:
            intervals.append((max(0, run_start - step / 2), duration))
    finally:
        cap.release()
    return tuple((round(left, 3), round(right, 3)) for left, right in intervals if right > left)


def detect_burned_in_subtitles(
    video_path: Union[str, Path],
    num_samples: int = 12,
    threshold_ratio: float = 0.20
) -> Dict[str, Any]:
    """
    Analyse un échantillon d'images réparties dans la vidéo pour détecter
    automatiquement la présence de sous-titres incrustés (avec cache mémoire par fichier).

    Retourne un dictionnaire avec :
      - 'has_subtitles': True si la proportion de frames avec texte dépasse threshold_ratio
      - 'positive_ratio': Ratio des frames positives
      - 'positive_frames': Nombre de frames positives détectées
      - 'total_sampled': Nombre de frames analysées
      - 'is_vertical': True si vidéo 9:16
      - 'confidence': Indice de confiance normalisé [0.0 - 1.0]
    """
    v_path = Path(video_path)
    if not v_path.exists():
        return {
            "has_subtitles": False,
            "positive_ratio": 0.0,
            "positive_frames": 0,
            "total_sampled": 0,
            "is_vertical": False,
            "confidence": 0.0,
            "error": f"Fichier introuvable : {v_path}"
        }

    cache_key = None
    try:
        resolved = str(v_path.resolve())
        st = v_path.stat()
        cache_key = (resolved, st.st_size, st.st_mtime_ns, int(num_samples), float(threshold_ratio))
        if cache_key in _VISION_SUBS_CACHE:
            return dict(_VISION_SUBS_CACHE[cache_key])
    except OSError:
        pass

    cap = cv2.VideoCapture(str(v_path.resolve()))
    if not cap.isOpened():
        return {
            "has_subtitles": False,
            "positive_ratio": 0.0,
            "positive_frames": 0,
            "total_sampled": 0,
            "is_vertical": False,
            "confidence": 0.0,
            "error": "Impossible d'ouvrir le fichier vidéo avec OpenCV"
        }

    try:
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        is_vertical = h > w

        if total_frames <= 0:
            return {
                "has_subtitles": False,
                "positive_ratio": 0.0,
                "positive_frames": 0,
                "total_sampled": 0,
                "is_vertical": is_vertical,
                "confidence": 0.0
            }

        # Échantillonnage de 12% à 88% pour éviter les intros/outros noires
        sample_indices = [int(total_frames * p) for p in np.linspace(0.12, 0.88, num_samples)]
        positive_frames = 0
        total_chars_found = 0

        for idx in sample_indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, idx)
            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            chars = count_subtitle_characters_in_frame(frame, is_vertical=is_vertical)
            if chars >= 2:
                positive_frames += 1
                total_chars_found += chars

        actual_sampled = len(sample_indices)
        ratio = positive_frames / max(1, actual_sampled)
        has_subtitles = ratio >= threshold_ratio
        confidence = min(1.0, round(ratio / max(threshold_ratio, 0.01), 2)) if has_subtitles else 0.0

        res = {
            "has_subtitles": has_subtitles,
            "positive_ratio": round(ratio, 3),
            "positive_frames": positive_frames,
            "total_sampled": actual_sampled,
            "total_chars_found": total_chars_found,
            "is_vertical": is_vertical,
            "confidence": confidence
        }
        if cache_key is not None:
            _VISION_SUBS_CACHE[cache_key] = dict(res)
        return res
    finally:
        cap.release()
