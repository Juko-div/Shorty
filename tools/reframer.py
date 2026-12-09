"""
Module de recadrage intelligent et de suivi de visages pour Shorty AI.
Supporte tous les ratios sources (16:9, 9:16, 4:3, 21:9) et 4 modes de rendu :
1. tri-zone / smart : Signature Shorty (Bandeau Titre haut, Carré 1:1 dynamique, Bandeau Sous-titres bas).
2. full / fill       : Plein écran 9:16 vertical avec suivi IA du visage.
3. blur / fit       : Vidéo centrée dans son ratio d'origine sur fond flouté immersif.
4. split            : Split-screen vertical 2 personnes (podcast) avec ligne de démarcation.
"""

import os
import re
import math
import subprocess
import threading
from pathlib import Path
from typing import Tuple, Optional, List
import numpy as np

from config import DEFAULT_YUNET_MODEL, CANVAS_WIDTH, CANVAS_HEIGHT, DEFAULT_TEMP_DIR
from tools.ffmpeg import get_ffmpeg_exe
from tools.diarization import (
    SpeakerProfile,
    extract_spectral_features_at_time,
    calibrate_speaker_profiles,
    classify_active_speaker_multimodal,
    compute_lip_audio_synchrony,
    auto_calibrate_profiles_from_twoshot,
)
from tools.vision_models import (
    get_facemesh_lip_tracker,
    mar_to_lip_activity_score,
    get_voice_activity_detector,
    get_speaker_embedder,
    get_subject_detector,
)

_YUNET_TLS = threading.local()


def _get_yunet_detector(model_path: str, det_w: int, det_h: int):
    """Retourne une instance YuNet FaceDetectorYN mise en cache par thread."""
    import cv2
    cache = getattr(_YUNET_TLS, "detectors", None)
    if cache is None:
        cache = {}
        _YUNET_TLS.detectors = cache
    detector = cache.get(model_path)
    if detector is None:
        detector = cv2.FaceDetectorYN.create(model_path, "", (det_w, det_h), 0.6, 0.3)
        cache[model_path] = detector
    else:
        detector.setInputSize((det_w, det_h))
    return detector

def generate_rounded_corners_mask(
    width: int,
    height: int,
    radius: int = 50,
    output_png: Optional[str | Path] = None
) -> Path:
    """
    Génère un masque PNG en niveaux de gris (alpha mask) avec coins arrondis ultra-lisses (antialiasing 4x).
    Le masque est blanc (255) à l'intérieur avec coins arrondis, et transparent/noir (0) à l'extérieur.
    """
    from PIL import Image, ImageDraw

    if output_png is None:
        output_png = DEFAULT_TEMP_DIR / f"rounded_mask_{width}x{height}_r{radius}.png"
    out_path = Path(output_png)
    out_path.parent.mkdir(parents=True, exist_ok=True)

    if out_path.exists():
        return out_path

    # Super-échantillonnage 4x pour un antialiasing parfait des courbes
    scale = 4
    img_large = Image.new("L", (width * scale, height * scale), 0)
    draw = ImageDraw.Draw(img_large)
    draw.rounded_rectangle((0, 0, width * scale, height * scale), radius=radius * scale, fill=255)
    mask = img_large.resize((width, height), Image.Resampling.LANCZOS)
    from tempfile import NamedTemporaryFile

    with NamedTemporaryFile(dir=out_path.parent, suffix=".png", delete=False) as stream:
        staging = Path(stream.name)
        try:
            mask.save(stream, format="PNG")
            stream.close()
            staging.replace(out_path)
        finally:
            staging.unlink(missing_ok=True)
    return out_path

def get_rounded_card_filter(
    width: int = 1920,
    height: int = 1080,
    center_x: Optional[float] = None,
    crop_x_expr: Optional[str] = None,
    card_width: int = 1000,
    card_height: int = 1000,
    corner_radius: int = 56,
    card_y: Optional[int] = None
) -> str:
    """
    Format Podcast / Reel avec carte aux coins arrondis (Rounded Corners Card) :
    Recadre la vidéo en carré 1:1 centré sur le sujet (avec support multi-plans dynamique),
    redimensionne à (card_width, card_height), applique un masque adouci avec coins arrondis
    et positionne la carte au centre d'un canevas vertical 9:16 (1080x1920).
    Laisse un bandeau noir en haut pour le titre d'accroche et un bandeau en bas.
    """
    crop_size = min(width, height)

    if crop_x_expr:
        crop_arg = f"x='{crop_x_expr}':y=0"
    else:
        if center_x is None:
            center_x = width / 2.0
        x = int(center_x - crop_size / 2.0)
        x = max(0, min(width - crop_size, x))
        y = max(0, int((height - crop_size) / 2.0))
        crop_arg = f"{x}:{y}"

    mask_file = generate_rounded_corners_mask(card_width, card_height, radius=corner_radius)
    mask_escaped = str(mask_file.resolve()).replace("\\", "/").replace(":", "\\:")

    pad_x = (CANVAS_WIDTH - card_width) // 2
    pad_y = card_y if card_y is not None else ((CANVAS_HEIGHT - card_height) // 2)

    # FFmpeg filter:
    # 1. crop & scale le flux vidéo principal
    # 2. génère le masque via movie=...
    # 3. alphamerge
    # 4. overlay sur fond noir 1080x1920
    filter_graph = (
        f"[0:v]crop={crop_size}:{crop_size}:{crop_arg},"
        f"scale={card_width}:{card_height}:flags=bicubic[v_cropped];"
        f"movie='{mask_escaped}'[v_mask];"
        f"[v_cropped][v_mask]alphamerge[v_card];"
        f"color=c=black:s={CANVAS_WIDTH}x{CANVAS_HEIGHT}[bg];"
        f"[bg][v_card]overlay={pad_x}:{pad_y}[v]"
    )
    return filter_graph

def detect_speaker_positions(
    video_path: str | Path,
    start_time: float = 0.0,
    end_time: Optional[float] = None,
    sample_count: int = 8
) -> Tuple[Optional[float], Optional[float], Optional[float]]:
    """
    Analyse un échantillon d'images avec YuNet pour localiser la position X des visages.
    Retourne : (single_center_x, left_x, right_x)
    """
    model_path = str(DEFAULT_YUNET_MODEL.resolve())
    if not os.path.exists(model_path):
        return None, None, None

    try:
        import cv2
        import numpy as np

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return None, None, None

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        total_frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        orig_w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        orig_h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

        start_frame = int(start_time * fps)
        end_frame = int(end_time * fps) if end_time else total_frames
        end_frame = min(total_frames - 1, end_frame)

        if end_frame <= start_frame:
            frame_indices = [start_frame]
        else:
            step = max(1, (end_frame - start_frame) // sample_count)
            frame_indices = list(range(start_frame, end_frame, step))[:sample_count]

        det_w = 640
        det_h = max(320, int(640 * orig_h / orig_w))
        detector = _get_yunet_detector(model_path, det_w, det_h)

        detected_centers_x = []

        for f_idx in frame_indices:
            cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
            ret, frame = cap.read()
            if not ret or frame is None:
                continue

            small = cv2.resize(frame, (det_w, det_h))
            detector.setInputSize((det_w, det_h))
            _, faces = detector.detect(small)

            if faces is not None and len(faces) > 0:
                valid_faces = filter_valid_human_faces(faces, det_w, det_h, orig_w, orig_h)
                if not valid_faces:
                    valid_faces = filter_valid_human_faces(faces, det_w, det_h, orig_w, orig_h, min_conf=0.45)
                if valid_faces:
                    max_area = max(f["area"] for f in valid_faces)
                    for f in valid_faces:
                        if f["area"] >= max_area * 0.22:
                            detected_centers_x.append((f["cx"], f["area"]))

        cap.release()

        if not detected_centers_x:
            return None, None, None

        left_items = [(cx, area) for cx, area in detected_centers_x if cx < orig_w * 0.5]
        right_items = [(cx, area) for cx, area in detected_centers_x if cx >= orig_w * 0.5]

        left_center = float(np.median([cx for cx, _ in left_items])) if left_items else None
        right_center = float(np.median([cx for cx, _ in right_items])) if right_items else None

        # Anti-vide : si 2 sujets sont éloignés (table podcast), ne JAMAIS renvoyer la moyenne dans le vide au milieu !
        if left_center is not None and right_center is not None and (right_center - left_center) > orig_w * 0.35:
            left_weight = sum(a for _, a in left_items)
            right_weight = sum(a for _, a in right_items)
            single_center = left_center if left_weight >= right_weight else right_center
        else:
            total_w = sum(w for _, w in detected_centers_x)
            single_center = float(sum(cx * w for cx, w in detected_centers_x) / total_w)

        return single_center, left_center, right_center
    except Exception:
        return None, None, None

def get_pure_square_filter(width: int = 1920, height: int = 1080, center_x: Optional[float] = None) -> str:
    """
    Recadre la vidéo en carré 1:1 centré sur center_x (1080x1080) en crop plein.
    """
    crop_size = min(width, height)
    if center_x is None:
        center_x = width / 2.0

    x = int(center_x - crop_size / 2.0)
    x = max(0, min(width - crop_size, x))
    y = max(0, int((height - crop_size) / 2.0))

    return (
        f"[0:v]crop={crop_size}:{crop_size}:{x}:{y},"
        f"scale=1080:1080:flags=bicubic[v]"
    )

def get_square_letterbox_filter(width: int = 1920, height: int = 1080) -> str:
    """
    Vidéo 16:9 entière au centre (1080x608) avec bandes noires en haut et en bas (1080x1080).
    Format 1:1 idéal pour laisser la bande supérieure au titre et la bande inférieure aux sous-titres.
    """
    return (
        f"[0:v]scale=1080:-2:flags=bicubic,"
        f"pad=1080:1080:0:(1080-ih)/2:color=black[v]"
    )

def get_square_blurred_background_filter(width: int = 1920, height: int = 1080) -> str:
    """
    Vidéo 16:9 entière au centre (1080x608) sur fond vidéo flouté et assombri (1080x1080).
    Format 1:1 cinématique moderne immersif avec zéro rognage de la scène.
    """
    return (
        f"[0:v]split=2[in1][in2];"
        f"[in1]scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,"
        f"boxblur=35:5,eq=brightness=-0.35:contrast=0.85[bg];"
        f"[in2]scale=1080:-2:flags=bicubic[fg];"
        f"[bg][fg]overlay=0:(1080-h)/2[v]"
    )

def get_1to1_canvas_filter(width: int = 1920, height: int = 1080, center_x: Optional[float] = None) -> str:
    """
    Recadre la vidéo en carré 1:1 centré sur center_x,
    puis la positionne au centre d'un canevas vertical 9:16 (1080x1920) avec bandes noires de 420px.
    Fonctionne rigoureusement pour toutes les résolutions sources (720p, 1080p, 4K).
    """
    crop_size = min(width, height)
    if center_x is None:
        center_x = width / 2.0

    x = int(center_x - crop_size / 2.0)
    x = max(0, min(width - crop_size, x))
    y = max(0, int((height - crop_size) / 2.0))

    pad_y = (CANVAS_HEIGHT - 1080) // 2  # 420px sur canevas standard 1080x1920

    filter_graph = (
        f"[0:v]crop={crop_size}:{crop_size}:{x}:{y},"
        f"scale=1080:1080:flags=bicubic,"
        f"pad=1080:1920:0:{pad_y}:color=black[v]"
    )
    return filter_graph

def get_full_vertical_filter(width: int = 1920, height: int = 1080, center_x: Optional[float] = None) -> str:
    """
    Recadre la vidéo en plein écran vertical 9:16 (1080x1920) centré sur le sujet (sans bandes noires).
    """
    target_aspect = 9.0 / 16.0
    current_aspect = width / height if height > 0 else 1.778

    if abs(current_aspect - target_aspect) < 0.05:
        # Vidéo déjà en 9:16
        return "[0:v]scale=1080:1920:flags=bicubic[v]"

    # Vidéo horizontale ou carrée : découpage vertical
    crop_h = height
    crop_w = int(height * target_aspect)
    if crop_w % 2 != 0:
        crop_w -= 1

    if center_x is None:
        center_x = width / 2.0

    x = int(center_x - crop_w / 2.0)
    x = max(0, min(width - crop_w, x))

    return (
        f"[0:v]crop={crop_w}:{crop_h}:{x}:0,"
        f"scale=1080:1920:flags=bicubic[v]"
    )

def get_blurred_background_filter(width: int = 1920, height: int = 1080) -> str:
    """
    Vidéo d'origine centrée sur un arrière-plan flouté et assombri occupant l'écran 9:16.
    Idéal pour les paysages, démonstrations d'écran ou clips cinématiques.
    """
    return (
        f"[0:v]scale=1080:1920:force_original_aspect_ratio=increase,"
        f"crop=1080:1920,boxblur=25:5,colorchannelmixer=aa=0.7[bg];"
        f"[0:v]scale=1080:-2:flags=bicubic[fg];"
        f"[bg][fg]overlay=(W-w)/2:(H-h)/2[v]"
    )

def get_split_screen_filter(
    width: int = 1920,
    height: int = 1080,
    left_x: Optional[float] = None,
    right_x: Optional[float] = None,
    left_y: Optional[float] = None,
    right_y: Optional[float] = None,
) -> str:
    """
    Mode Podcast 2 personnes en Split-Screen vertical haut/bas.
    Haut (1080x960) : Interlocuteur 1 (cadré règle des tiers si left_y connu).
    Bas  (1080x960) : Interlocuteur 2 (cadré règle des tiers si right_y connu).
    """
    if left_x is None:
        left_x = width * 0.28
    if right_x is None:
        right_x = width * 0.72

    # Cadrage serré pro (medium close-up 1080x960 par personne sans débordement mutuel)
    crop_h = min(height, int(height * 0.70))
    crop_w = int(crop_h * (1080.0 / 960.0))
    if crop_w % 2 != 0:
        crop_w -= 1

    if crop_w > width:
        crop_w = width
        crop_h = int(crop_w * (960.0 / 1080.0))
        if crop_h % 2 != 0:
            crop_h -= 1

    default_y = int(max(0, min(height - crop_h, height * 0.10)))
    # Règle des tiers verticale : placer le centre du visage à ~36% du haut de la fenêtre
    y1 = int(max(0, min(height - crop_h, left_y - crop_h * 0.36))) if left_y is not None else default_y
    y2 = int(max(0, min(height - crop_h, right_y - crop_h * 0.36))) if right_y is not None else default_y
    x1 = int(max(0, min(width - crop_w, left_x - crop_w / 2.0)))
    x2 = int(max(0, min(width - crop_w, right_x - crop_w / 2.0)))

    filter_graph = (
        f"[0:v]crop={crop_w}:{crop_h}:{x1}:{y1},scale=1080:960:flags=bicubic[top];"
        f"[0:v]crop={crop_w}:{crop_h}:{x2}:{y2},scale=1080:960:flags=bicubic[bottom];"
        f"[top][bottom]vstack=inputs=2[v]"
    )
    return filter_graph

def detect_camera_cuts_ffmpeg(
    video_path: str | Path,
    start_time: float,
    end_time: float,
    threshold: float = 0.20,
    min_shot_duration: float = 0.4
) -> List[float]:
    """
    Détecte les coupures de plans caméra à la milliseconde près (frame-accurate)
    via le filtre natif C 'scene' de FFmpeg.
    """
    duration = max(0.5, end_time - start_time)
    cuts = [0.0]

    try:
        exe = get_ffmpeg_exe()
        cmd = [
            exe, "-hide_banner", "-nostats",
            "-ss", f"{start_time:.3f}",
            "-t", f"{duration:.3f}",
            "-i", str(video_path),
            "-filter_complex", f"select='gt(scene,{threshold})',metadata=print",
            "-f", "null", "-"
        ]
        res = subprocess.run(cmd, stderr=subprocess.PIPE, stdout=subprocess.PIPE, text=True)

        for line in res.stderr.splitlines():
            if "pts_time:" in line:
                m = re.search(r"pts_time:([0-9.]+)", line)
                if m:
                    t = float(m.group(1))
                    # Filtrer les coupures trop rapprochées (< min_shot_duration) ou trop proches de la fin (< 0.3s)
                    if (t - cuts[-1]) >= min_shot_duration and (duration - t) >= 0.3:
                        cuts.append(round(t, 3))
    except Exception:
        pass

    cuts.append(round(duration, 3))
    return cuts

def get_face_facing_direction(face, scale_x: float = 1.0) -> Optional[str]:
    """
    Détermine si un visage regarde vers la gauche ou vers la droite
    en analysant la géométrie relative du nez par rapport aux yeux (landmarks YuNet).
    Retourne 'faces_left' (gaze vers la gauche de l'image) ou 'faces_right' (gaze vers la droite).
    """
    if face is not None and len(face) >= 10:
        re_x = face[4] * scale_x
        le_x = face[6] * scale_x
        n_x = face[8] * scale_x
        if re_x == 0 and le_x == 0 and n_x == 0:
            return None
        d_r = n_x - re_x
        d_l = le_x - n_x
        return "faces_left" if d_r > d_l else "faces_right"
    return None

def extract_mouth_patch(frame, face, orig_w: int, orig_h: int, det_w: int, det_h: int):
    """
    Extrait un patch normalisé (32x20 en niveaux de gris) de la zone labiale
    à partir des coordonnées ou landmarks du visage détecté par YuNet.
    """
    import cv2
    scale_x = orig_w / float(det_w)
    scale_y = orig_h / float(det_h)

    # Si les repères faciaux de la bouche (YuNet 14+) sont disponibles, ancrer sur la bouche
    if len(face) >= 14:
        rcm_x, rcm_y = face[10] * scale_x, face[11] * scale_y
        lcm_x, lcm_y = face[12] * scale_x, face[13] * scale_y
        mcx = (rcm_x + lcm_x) / 2.0
        mcy = (rcm_y + lcm_y) / 2.0
        mw = max(10.0, float(np.hypot(rcm_x - lcm_x, rcm_y - lcm_y)))
        half_w = mw * 0.7
        half_h = mw * 0.45
        mx0 = int(max(0, mcx - half_w))
        mx1 = int(min(orig_w, mcx + half_w))
        my0 = int(max(0, mcy - half_h))
        my1 = int(min(orig_h, mcy + half_h))
    else:
        fx, fy, fw, fh = face[:4]
        fx, fy, fw, fh = fx * scale_x, fy * scale_y, fw * scale_x, fh * scale_y
        mx0 = int(max(0, fx + 0.20 * fw))
        mx1 = int(min(orig_w, fx + 0.80 * fw))
        my0 = int(max(0, fy + 0.62 * fh))
        my1 = int(min(orig_h, fy + 0.96 * fh))

    if mx1 <= mx0 or my1 <= my0:
        return None
    mouth = frame[my0:my1, mx0:mx1]
    if mouth.size == 0:
        return None
    gray = cv2.cvtColor(mouth, cv2.COLOR_BGR2GRAY)
    resized = cv2.resize(gray, (32, 20))
    # Normalisation photométrique locale (insensible aux variations de luminosité / clignotement studio)
    arr = resized.astype(np.float32)
    mean_v = float(np.mean(arr))
    std_v = float(np.std(arr))
    if std_v > 1.0:
        norm = np.clip((arr - mean_v) / std_v * 32.0 + 128.0, 0, 255).astype(np.uint8)
        return norm
    return resized

def extract_audio_waveform_segment(
    video_path: str | Path,
    start_time: float,
    duration: float,
    sr: int = 16000
) -> Optional[np.ndarray]:
    """
    Extrait ultra-rapidement un segment audio en mémoire vive sous forme de tableau NumPy float32.
    Temps d'exécution : ~0.05s via FFmpeg pipe (zéro écriture disque).
    """
    v_path = Path(video_path)
    if not v_path.exists():
        return None

    from tools.ffmpeg import SOURCE_AUDIO_FILTER

    ffmpeg_exe = get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-v", "error",
        "-ss", f"{max(0.0, start_time):.3f}",
        "-t", f"{max(0.1, duration):.3f}",
        "-i", str(v_path.resolve()),
        "-vn",
        "-af", SOURCE_AUDIO_FILTER,
        "-f", "s16le",
        "-ar", str(sr),
        "-ac", "1",
        "-"
    ]
    try:
        proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        raw_bytes, stderr = proc.communicate()
        if proc.returncode != 0 or len(raw_bytes) < 320:
            return None
        return np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    except Exception:
        return None

def extract_pitch_at_time(
    audio: np.ndarray,
    sr: int,
    t_sec: float,
    win_sec: float = 0.08
) -> Tuple[float, float]:
    """
    Calcule la fréquence fondamentale F0 (Hz) et la confiance d'autocorrélation
    à l'instant t_sec dans un signal audio 16kHz.
    Plage vocale humaine : 70 Hz à 350 Hz.
    Retourne (pitch_hz, confidence).
    """
    win_len = int(win_sec * sr)
    center_idx = int(t_sec * sr)
    st = max(0, center_idx - win_len // 2)
    et = st + win_len
    if et > len(audio):
        st = max(0, len(audio) - win_len)
        et = len(audio)
    w = audio[st:et]
    if len(w) < win_len // 2:
        return 0.0, 0.0

    energy = float(np.mean(w ** 2))
    if energy < 1e-4:
        return 0.0, 0.0

    w_centered = w - np.mean(w)
    corr = np.correlate(w_centered, w_centered, mode='full')[len(w_centered) - 1:]
    if corr[0] <= 1e-8:
        return 0.0, 0.0

    corr_norm = corr / corr[0]
    min_lag = max(1, int(sr / 350.0))  # ~45 samples
    max_lag = min(len(corr_norm) - 1, int(sr / 70.0))   # ~228 samples
    if min_lag >= max_lag:
        return 0.0, 0.0

    peak_offset = int(np.argmax(corr_norm[min_lag:max_lag]))
    peak_lag = min_lag + peak_offset
    peak_val = float(corr_norm[peak_lag])

    if peak_val >= 0.32:
        pitch = float(sr / peak_lag)
        return pitch, peak_val
    return 0.0, 0.0

def calibrate_speakers_audio(
    video_path: str | Path,
    start_time: float,
    duration: float,
    solo_shots: List[Tuple[float, float, str]],
    audio: Optional[np.ndarray] = None,
    sr: int = 16000
) -> Tuple[float, float]:
    """
    Calibre automatiquement la signature vocale (pitch F0) de chaque personne (Gauche / Droite)
    en s'ancrant sur les plans solo infaillibles détectés par YuNet.
    Retourne (median_left_pitch, median_right_pitch).
    """
    if audio is None:
        audio = extract_audio_waveform_segment(video_path, start_time, duration, sr=sr)
    if audio is None or len(audio) < sr * 0.5:
        return 0.0, 0.0

    left_pitches = []
    right_pitches = []

    for rel_st, rel_et, shot_type in solo_shots:
        shot_dur = rel_et - rel_st
        if shot_dur < 0.35:
            continue
        if shot_type not in ("solo_left", "solo_right"):
            continue

        sample_times = np.linspace(rel_st + 0.1, rel_et - 0.1, max(3, int(shot_dur / 0.15)))
        for t_s in sample_times:
            p, conf = extract_pitch_at_time(audio, sr, t_s)
            if p > 0 and conf >= 0.32:
                if shot_type == "solo_left":
                    left_pitches.append(p)
                else:
                    right_pitches.append(p)

    if left_pitches and right_pitches:
        return float(np.median(left_pitches)), float(np.median(right_pitches))
    elif left_pitches and not right_pitches:
        lp = float(np.median(left_pitches))
        return lp, 0.0
    elif right_pitches and not left_pitches:
        rp = float(np.median(right_pitches))
        return 0.0, rp
    else:
        return 0.0, 0.0


def classify_speaker_pitch(pitch, confidence, left_pitch, right_pitch):
    """Abstain when voices are uncalibrated, similar, or the sample is ambiguous."""
    if confidence < 0.32 or min(pitch, left_pitch, right_pitch) <= 0:
        return None
    if abs(left_pitch - right_pitch) / max(left_pitch, right_pitch) < 0.18:
        return None
    left_distance = abs(math.log(pitch / left_pitch))
    right_distance = abs(math.log(pitch / right_pitch))
    if min(left_distance, right_distance) > math.log(1.35):
        return None
    if abs(left_distance - right_distance) < math.log(1.10):
        return None
    return "left" if left_distance < right_distance else "right"

def estimate_visual_saliency_center_x(frame) -> float:
    """
    Estime le centre d'intérêt visuel horizontal (saliency) d'un plan B-roll / sans visage
    à partir de l'énergie des gradients locaux pondérée par un léger prior central.
    Évite de recopier un cadrage excentré issu d'un plan caméra précédent (anti-vide).
    """
    try:
        import cv2
        if frame is None or getattr(frame, "size", 0) == 0:
            return 960.0
        orig_h, orig_w = frame.shape[:2]
        small = cv2.resize(frame, (160, 90))
        gray = cv2.cvtColor(small, cv2.COLOR_BGR2GRAY).astype(np.float32)
        gx = np.abs(np.diff(gray, axis=1, prepend=gray[:, :1]))
        gy = np.abs(np.diff(gray, axis=0, prepend=gray[:1, :]))
        energy = gx + gy
        # Ignorer les 8% supérieurs/inférieurs (tickers, logos, sous-titres)
        y0, y1 = int(90 * 0.08), int(90 * 0.92)
        col_energy = np.mean(energy[y0:y1, :], axis=0)
        # Prior central gaussien léger pour ne pas être attiré par un logo dans un coin
        xs = np.linspace(-1.0, 1.0, 160, dtype=np.float32)
        prior = np.exp(-0.5 * (xs / 0.65) ** 2)
        weighted = col_energy * prior
        total = float(np.sum(weighted))
        if total <= 1e-5:
            return orig_w / 2.0
        idx_xs = np.arange(160, dtype=np.float32) + 0.5
        center_small = float(np.sum(idx_xs * weighted) / total)
        center_orig = center_small * (orig_w / 160.0)
        return float(max(orig_w * 0.18, min(orig_w * 0.82, center_orig)))
    except Exception:
        try:
            return float(frame.shape[1]) / 2.0
        except Exception:
            return 960.0


def smooth_face_trajectory(
    samples: List[Tuple[float, float]],
    crop_w: int,
    frame_w: int,
    deadband_ratio: float = 0.18,
    max_pan_speed_px_s: float = 260.0
) -> List[Tuple[float, float, int, int]]:
    """
    Caméraman virtuel (Virtual Cameraman) : transforme une série d'échantillons
    [(t, face_cx), ...] en segments de pan fluides [(t0, t1, x0, x1), ...].
    - Deadband (±18% de crop_w) : caméra parfaitement stable tant que le sujet bouge peu (zéro tremblement).
    - Vitesse de pan plafonnée (max_pan_speed_px_s) : suivi organique façon cadreur humain.
    - Clamping strict dans [0, frame_w - crop_w].
    """
    if not samples:
        return []

    max_crop_x = max(0, int(frame_w - crop_w))
    deadband_px = max(8.0, float(crop_w) * float(deadband_ratio))

    ordered = sorted(samples, key=lambda item: float(item[0]))
    t_init = float(ordered[0][0])
    cx_init = float(ordered[0][1])
    cam_x = max(0.0, min(float(max_crop_x), cx_init - crop_w / 2.0))

    if len(ordered) == 1:
        xi = int(round(cam_x))
        return [(t_init, t_init, xi, xi)]

    raw_segments: List[Tuple[float, float, int, int]] = []
    prev_t = t_init
    prev_x = cam_x

    for idx in range(1, len(ordered)):
        t_cur = float(ordered[idx][0])
        cx_cur = float(ordered[idx][1])
        dt = max(1e-3, t_cur - prev_t)
        target_x = max(0.0, min(float(max_crop_x), cx_cur - crop_w / 2.0))
        delta = target_x - prev_x

        if abs(delta) <= deadband_px:
            next_x = prev_x
        else:
            # Déplacer vers le bord utile sans sauter brutalement
            max_step = max_pan_speed_px_s * dt
            step = max(-max_step, min(max_step, delta))
            next_x = max(0.0, min(float(max_crop_x), prev_x + step))

        x0 = int(round(prev_x))
        x1 = int(round(next_x))
        if t_cur > prev_t:
            raw_segments.append((round(prev_t, 3), round(t_cur, 3), x0, x1))

        prev_t = t_cur
        prev_x = next_x

    if not raw_segments:
        xi = int(round(cam_x))
        return [(t_init, t_init, xi, xi)]

    # Fusionner les segments consécutifs immobiles de même position x
    merged: List[Tuple[float, float, int, int]] = [raw_segments[0]]
    for seg in raw_segments[1:]:
        p0, p1, px0, px1 = merged[-1]
        s0, s1, sx0, sx1 = seg
        if px0 == px1 and sx0 == sx1 and px1 == sx0:
            merged[-1] = (p0, s1, px0, sx1)
        else:
            merged.append(seg)

    return merged


def track_active_speaker_two_shot(
    cap,
    detector,
    shot_abs_start: float,
    shot_abs_end: float,
    orig_w: int,
    orig_h: int,
    det_w: int,
    det_h: int,
    fps: float,
    left_cx: float,
    right_cx: float,
    audio: Optional[np.ndarray] = None,
    audio_clip_start: float = 0.0,
    left_pitch: float = 0.0,
    right_pitch: float = 0.0,
    last_speaker: str = "left",
    sample_interval: float = 0.12,
    min_hold_duration: float = 1.2,
    profiles: Optional[Tuple[SpeakerProfile, SpeakerProfile]] = None
) -> Optional[List[Tuple[float, float, float]]]:
    """
    Analyse audio-visuelle conjointe multimodale de précision humaine sur plan large 2 personnes :
    1. Échantillonnage rapide (~8.3 Hz) + normalisation photométrique labiale.
    2. Auto-calibrage spectral directement pendant le plan large si aucun plan solo n'existe.
    3. Corrélation Synchronie Lèvres-Voix (Speech-Lip Synchrony) pour distinguer un vrai locuteur
       d'un auditeur qui hoche la tête, sourit ou mâche.
    4. Verrouillage net dès les 0.8 premières secondes + hystérésis anti-ping-pong sur les rires/acquiescements.
    Retourne : [(sub_start_rel, sub_end_rel, chosen_cx), ...]
    """
    import cv2
    import numpy as np

    if profiles is not None:
        prof_left, prof_right = profiles
    else:
        prof_left = SpeakerProfile("left", f0_median=left_pitch)
        prof_right = SpeakerProfile("right", f0_median=right_pitch)

    shot_duration = shot_abs_end - shot_abs_start
    if shot_duration < min_hold_duration:
        return None

    step_frames = max(1, int(round(sample_interval * fps)))
    start_frame = int(shot_abs_start * fps)
    end_frame = int(shot_abs_end * fps)

    cap.set(cv2.CAP_PROP_POS_FRAMES, start_frame)

    prev_mouths = {}
    prev_mars = {}
    facemesh = get_facemesh_lip_tracker()
    use_facemesh = facemesh.available
    vad_model = get_voice_activity_detector()
    emb_model = get_speaker_embedder()

    raw_visual = []  # (rel_t, abs_t, diff_l, diff_r)
    refined_left_xs = []
    refined_right_xs = []

    # Passe 1 : Extraction visuelle des mouvements labiaux (MediaPipe FaceMesh MAR si installé, sinon patch normalisé)
    curr_f = start_frame
    while curr_f < end_frame:
        ret, frame = cap.read()
        if not ret or frame is None:
            break

        rel_t = (curr_f - start_frame) / fps
        abs_t = shot_abs_start + rel_t
        small = cv2.resize(frame, (det_w, det_h))
        _, faces = detector.detect(small)

        left_face = None
        right_face = None
        if faces is not None and len(faces) > 0:
            max_area = max(float(f[2] * f[3]) for f in faces)
            for f in faces:
                conf = float(f[14]) if len(f) > 14 else 0.7
                if conf < 0.45:
                    continue
                area_det = float(f[2] * f[3])
                if area_det < max_area * 0.22:
                    continue
                cx = (f[0] + f[2] / 2.0) * (orig_w / float(det_w))
                if cx < orig_w * 0.5:
                    if left_face is None or area_det > float(left_face[2] * left_face[3]):
                        left_face = f
                else:
                    if right_face is None or area_det > float(right_face[2] * right_face[3]):
                        right_face = f

        diff_l, diff_r = 0.0, 0.0
        if left_face is not None:
            refined_left_xs.append((left_face[0] + left_face[2] / 2.0) * (orig_w / float(det_w)))
            mar_l = facemesh.measure_mar(frame, left_face, orig_w, orig_h, det_w, det_h) if use_facemesh else None
            if mar_l is not None:
                diff_l = mar_to_lip_activity_score(mar_l, prev_mars.get("left"))
                prev_mars["left"] = mar_l
            else:
                p_l = extract_mouth_patch(frame, left_face, orig_w, orig_h, det_w, det_h)
                if p_l is not None and "left" in prev_mouths:
                    diff_l = float(np.mean(cv2.absdiff(p_l, prev_mouths["left"])))
                if p_l is not None:
                    prev_mouths["left"] = p_l

        if right_face is not None:
            refined_right_xs.append((right_face[0] + right_face[2] / 2.0) * (orig_w / float(det_w)))
            mar_r = facemesh.measure_mar(frame, right_face, orig_w, orig_h, det_w, det_h) if use_facemesh else None
            if mar_r is not None:
                diff_r = mar_to_lip_activity_score(mar_r, prev_mars.get("right"))
                prev_mars["right"] = mar_r
            else:
                p_r = extract_mouth_patch(frame, right_face, orig_w, orig_h, det_w, det_h)
                if p_r is not None and "right" in prev_mouths:
                    diff_r = float(np.mean(cv2.absdiff(p_r, prev_mouths["right"])))
                if p_r is not None:
                    prev_mouths["right"] = p_r

        raw_visual.append((rel_t, abs_t, diff_l, diff_r))

        for _ in range(step_frames - 1):
            cap.grab()
            curr_f += 1
        curr_f += 1

    if len(raw_visual) < 2:
        return None

    # Affiner les centres gauche/droite avec les visages réellement observés dans le plan
    if refined_left_xs:
        left_cx = float(np.median(refined_left_xs))
    if refined_right_xs:
        right_cx = float(np.median(refined_right_xs))

    # Auto-calibrage spectral en plan large si un ou les deux profils vocaux ne sont pas encore calibrés
    if audio is not None and (not prof_left.is_calibrated() or not prof_right.is_calibrated()):
        prof_left, prof_right = auto_calibrate_profiles_from_twoshot(
            audio=audio,
            lip_records=[(abs_t, diff_l, diff_r) for (_, abs_t, diff_l, diff_r) in raw_visual],
            sr=16000,
            audio_clip_start=audio_clip_start,
            existing_left=prof_left,
            existing_right=prof_right,
        )
        if prof_left.f0_median > 0:
            left_pitch = prof_left.f0_median
        if prof_right.f0_median > 0:
            right_pitch = prof_right.f0_median

    # Passe 2 : Extraction acoustique (+ Silero VAD / Speaker Embedding ONNX si présents) + Synchronie Lèvres-Voix
    audio_feats_list = []
    pitch_list = []
    vad_probs = []
    rms_series = []
    lip_l_series = [r[2] for r in raw_visual]
    lip_r_series = [r[3] for r in raw_visual]

    for rel_t, abs_t, diff_l, diff_r in raw_visual:
        if audio is not None:
            t_audio = abs_t - audio_clip_start
            p_hz, conf = extract_pitch_at_time(audio, 16000, t_audio)
            feats = extract_spectral_features_at_time(audio, 16000, t_audio)
            if p_hz > 0:
                feats["f0"] = p_hz
                feats["confidence"] = max(feats.get("confidence", 0.0), conf)
            if emb_model.available:
                sample_emb = emb_model.extract_embedding(audio, 16000, t_audio)
                if sample_emb is not None:
                    feats["embedding"] = sample_emb
            s_prob = vad_model.speech_probability(audio, 16000, t_audio) if vad_model.available else None
            audio_feats_list.append(feats)
            pitch_list.append((p_hz, conf))
            vad_probs.append(s_prob)
            rms_series.append(float(feats.get("rms", 0.0)))
        else:
            audio_feats_list.append(None)
            pitch_list.append((0.0, 0.0))
            vad_probs.append(None)
            rms_series.append(0.0)

    # Si l'embedder vocal neuronal est disponible mais que les profils n'ont pas encore d'embedding,
    # auto-calibrer les embeddings gauche/droite sur les instants haute confiance du plan large.
    if emb_model.available and audio is not None:
        if prof_left.embedding is None:
            l_embs = [
                audio_feats_list[i]["embedding"]
                for i, (_, _, dl, dr) in enumerate(raw_visual)
                if audio_feats_list[i] and "embedding" in audio_feats_list[i] and dl >= 2.2 and dl >= (dr * 2.0 + 0.5)
            ]
            if len(l_embs) >= 2:
                prof_left.embedding = np.mean(l_embs, axis=0).tolist()
        if prof_right.embedding is None:
            r_embs = [
                audio_feats_list[i]["embedding"]
                for i, (_, _, dl, dr) in enumerate(raw_visual)
                if audio_feats_list[i] and "embedding" in audio_feats_list[i] and dr >= 2.2 and dr >= (dl * 2.0 + 0.5)
            ]
            if len(r_embs) >= 2:
                prof_right.embedding = np.mean(r_embs, axis=0).tolist()

    dt = raw_visual[1][0] - raw_visual[0][0] if len(raw_visual) > 1 else sample_interval
    sync_half_win = max(2, int(round(0.6 / max(0.04, dt))))

    records = []
    for idx, (rel_t, abs_t, diff_l, diff_r) in enumerate(raw_visual):
        spk = None
        if audio is not None:
            feats = audio_feats_list[idx]
            p_hz, conf = pitch_list[idx]
            s_prob = vad_probs[idx]
            s_lo = max(0, idx - sync_half_win)
            s_hi = min(len(raw_visual), idx + sync_half_win + 1)
            sync_l = compute_lip_audio_synchrony(lip_l_series[s_lo:s_hi], rms_series[s_lo:s_hi])
            sync_r = compute_lip_audio_synchrony(lip_r_series[s_lo:s_hi], rms_series[s_lo:s_hi])

            spk = classify_active_speaker_multimodal(
                audio_features=feats,
                diff_left_lip=diff_l,
                diff_right_lip=diff_r,
                profile_left=prof_left,
                profile_right=prof_right,
                sync_left=sync_l,
                sync_right=sync_r,
                speech_prob=s_prob,
            )
            if spk is None and (s_prob is None or s_prob >= 0.35):
                spk = classify_speaker_pitch(p_hz, conf, left_pitch, right_pitch)
        else:
            # Repli visuel pur si l'audio n'est pas fourni
            if max(diff_l, diff_r) >= 3.0:
                if diff_l > (diff_r + 1.2) * 1.65:
                    spk = "left"
                elif diff_r > (diff_l + 1.2) * 1.65:
                    spk = "right"

        records.append((rel_t, diff_l, diff_r, spk))

    window_samples = max(3, int(round(1.0 / max(0.04, dt))))

    current_speaker = last_speaker if last_speaker in ("left", "right") else "left"
    # Verrouillage rapide dès le début du plan (0..0.8s) pour ne jamais ouvrir sur la mauvaise personne
    initial_votes = [r[3] for r in records if r[0] <= 0.8 and r[3] is not None]
    if len(initial_votes) >= 2:
        left_votes, right_votes = initial_votes.count("left"), initial_votes.count("right")
        if max(left_votes, right_votes) / len(initial_votes) >= 0.60:
            current_speaker = "left" if left_votes > right_votes else "right"
    else:
        # Si les 0.8 premières secondes sont silencieuses, utiliser les premiers votes valides du plan
        early_votes = [r[3] for r in records[: max(4, window_samples)] if r[3] is not None]
        if len(early_votes) >= 2:
            lv, rv = early_votes.count("left"), early_votes.count("right")
            if max(lv, rv) / len(early_votes) >= 0.65:
                current_speaker = "left" if lv > rv else "right"

    sub_cuts = []
    last_switch_t = 0.0
    min_rival_votes = 3 if window_samples >= 5 else 2

    for i in range(len(records)):
        t = records[i][0]
        w_start = max(0, i - window_samples + 1)
        w_records = records[w_start : i + 1]

        left_votes = sum(1 for r in w_records if r[3] == "left")
        right_votes = sum(1 for r in w_records if r[3] == "right")

        time_since_switch = t - last_switch_t

        if time_since_switch >= min_hold_duration:
            if current_speaker == "left":
                if right_votes >= min_rival_votes and right_votes > left_votes * 1.4:
                    sub_cuts.append((last_switch_t, t, "left"))
                    current_speaker = "right"
                    last_switch_t = t
            else:
                if left_votes >= min_rival_votes and left_votes > right_votes * 1.4:
                    sub_cuts.append((last_switch_t, t, "right"))
                    current_speaker = "left"
                    last_switch_t = t

    sub_cuts.append((last_switch_t, shot_duration, current_speaker))

    results = []
    for st, et, spk in sub_cuts:
        if (et - st) > 0.05:
            cx = left_cx if spk == "left" else right_cx
            results.append((st, et, cx))

    return results if results else None

def detect_camera_cuts_and_crops(
    video_path: str | Path,
    start_time: float,
    end_time: float,
    width: int = 1920,
    height: int = 1080,
    mode: str = "smart"
) -> Optional[List[Tuple]]:
    """
    Détecte les coupures de plans caméra à la frame près avec FFmpeg,
    filtre les vrais visages humains (anti-texte/B-roll), applique un suivi fluide
    (Virtual Cameraman) sur les sujets en mouvement, une saliency anti-vide sur les B-rolls,
    et un suivi actif audio-visuel multimodal (Speech-Lip Synchrony + auto-calibrage spectral)
    sur les plans larges à deux intervenants.
    """
    model_path = str(DEFAULT_YUNET_MODEL.resolve())
    if not os.path.exists(model_path):
        return None

    cuts = detect_camera_cuts_ffmpeg(video_path, start_time, end_time)
    if len(cuts) < 2:
        return None

    try:
        import cv2
        import numpy as np

        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return None

        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        det_w = 640
        det_h = max(320, int(640 * height / width))
        detector = _get_yunet_detector(model_path, det_w, det_h)

        clip_dur = end_time - start_time
        audio = extract_audio_waveform_segment(video_path, start_time, clip_dur)

        is_full = (mode.lower() == "full")
        if is_full:
            target_aspect = 9.0 / 16.0
            crop_w = int(height * target_aspect)
            if crop_w % 2 != 0:
                crop_w -= 1
            crop_size = crop_w
            max_crop_x = width - crop_w
        else:
            crop_size = min(width, height)
            max_crop_x = width - crop_size

        # Pré-passe d'identification des plans solo (visages humains validés uniquement)
        solo_shots = []
        for i in range(len(cuts) - 1):
            rel_st = cuts[i]
            rel_et = cuts[i + 1]
            shot_dur = rel_et - rel_st
            mid_t = start_time + rel_st + shot_dur * 0.5
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(mid_t * fps))
            ret, frame = cap.read()
            if not ret or frame is None:
                continue
            small = cv2.resize(frame, (det_w, det_h))
            _, faces = detector.detect(small)
            v_faces = filter_valid_human_faces(faces, det_w, det_h, width, height, min_conf=0.65)
            if not v_faces:
                v_faces = filter_valid_human_faces(faces, det_w, det_h, width, height, min_conf=0.45)
            if len(v_faces) == 1:
                cx = v_faces[0]["cx"]
                if cx < width * 0.45:
                    solo_shots.append((rel_st, rel_et, "solo_left"))
                elif cx > width * 0.55:
                    solo_shots.append((rel_st, rel_et, "solo_right"))
                else:
                    facing = v_faces[0].get("facing")
                    if facing == "faces_right":
                        solo_shots.append((rel_st, rel_et, "solo_left"))
                    elif facing == "faces_left":
                        solo_shots.append((rel_st, rel_et, "solo_right"))

        prof_left, prof_right = calibrate_speaker_profiles(
            audio=audio,
            solo_shots=solo_shots,
            sr=16000
        )
        left_pitch = prof_left.f0_median if prof_left.f0_median > 0 else 0.0
        right_pitch = prof_right.f0_median if prof_right.f0_median > 0 else 0.0

        last_crop_x = int(max_crop_x / 2.0)
        last_center_x = width / 2.0
        last_speaker_side = "left"

        shot_crops = []

        for i in range(len(cuts) - 1):
            rel_st = cuts[i]
            rel_et = cuts[i + 1]
            shot_dur = rel_et - rel_st

            if shot_dur >= 3.0:
                sample_fractions = [0.15, 0.40, 0.65, 0.85]
            elif shot_dur >= 1.2:
                sample_fractions = [0.25, 0.50, 0.75]
            else:
                sample_fractions = [0.50]

            detected_faces = []  # (cx, area, facing, rel_offset)
            mid_frame_cached = None

            for idx_f, frac in enumerate(sample_fractions):
                sample_rel = shot_dur * frac
                sample_t = start_time + rel_st + sample_rel
                f_idx = int(sample_t * fps)
                cap.set(cv2.CAP_PROP_POS_FRAMES, f_idx)
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                if idx_f == len(sample_fractions) // 2:
                    mid_frame_cached = frame
                small = cv2.resize(frame, (det_w, det_h))
                _, faces = detector.detect(small)
                v_faces = filter_valid_human_faces(faces, det_w, det_h, width, height, min_conf=0.65)
                if not v_faces:
                    v_faces = filter_valid_human_faces(faces, det_w, det_h, width, height, min_conf=0.45)
                if v_faces:
                    max_area = max(vf["area"] for vf in v_faces)
                    for vf in v_faces:
                        # Éliminer la foule d'arrière-plan (visages trop petits comparés au premier plan)
                        if vf["area"] >= max_area * 0.22:
                            detected_faces.append((vf["cx"], vf["area"], vf.get("facing"), sample_rel))

            if not detected_faces:
                # Anti-vide : détecteur sujet/personne YOLOv8n ONNX (si présent) puis saliency visuelle (ou centre)
                subj_det = get_subject_detector()
                broll_cx = subj_det.detect_subject_center_x(mid_frame_cached) if (mid_frame_cached is not None and subj_det.available) else None
                if broll_cx is None:
                    broll_cx = estimate_visual_saliency_center_x(mid_frame_cached) if mid_frame_cached is not None else (width / 2.0)
                crop_x = int(max(0, min(max_crop_x, broll_cx - crop_size / 2.0)))
                last_center_x = broll_cx
            else:
                xs = [f[0] for f in detected_faces]
                min_x = min(xs)
                max_x = max(xs)

                # Vérifier s'il y a 2 personnes simultanées ou un seul sujet mobile
                left_faces = [f for f in detected_faces if f[0] < width * 0.5]
                right_faces = [f for f in detected_faces if f[0] >= width * 0.5]
                has_both_sides = bool(left_faces and right_faces)
                # Vérifier si des visages gauche et droite apparaissent au MÊME instant (vrai two-shot)
                times_left = {round(f[3], 2) for f in left_faces}
                times_right = {round(f[3], 2) for f in right_faces}
                simultaneous_two_shot = bool(times_left & times_right)

                if simultaneous_two_shot and (max_x - min_x) > (crop_size * 0.4):
                    # 1. Peuvent-elles tenir toutes les deux dans le cadre (uniquement en format carré/smart) ?
                    if (mode != "speaker_square") and not is_full and (max_x - min_x) <= (crop_size * 0.82):
                        chosen_cx = (np.median([f[0] for f in left_faces]) + np.median([f[0] for f in right_faces])) / 2.0
                    else:
                        # 2. Format 9:16 ou sujets trop éloignés : Suivi actif audio-visuel du locuteur
                        left_cx = float(np.median([f[0] for f in left_faces]))
                        right_cx = float(np.median([f[0] for f in right_faces]))

                        sub_segments = None
                        if shot_dur >= 1.2:
                            last_spk = last_speaker_side
                            sub_segments = track_active_speaker_two_shot(
                                cap=cap,
                                detector=detector,
                                shot_abs_start=start_time + rel_st,
                                shot_abs_end=start_time + rel_et,
                                orig_w=width,
                                orig_h=height,
                                det_w=det_w,
                                det_h=det_h,
                                fps=fps,
                                left_cx=left_cx,
                                right_cx=right_cx,
                                audio=audio,
                                audio_clip_start=start_time,
                                left_pitch=left_pitch,
                                right_pitch=right_pitch,
                                last_speaker=last_spk,
                                min_hold_duration=1.2,
                                profiles=(prof_left, prof_right)
                            )

                        if sub_segments:
                            for sub_st, sub_et, chosen_cx in sub_segments:
                                cx_val = int(max(0, min(max_crop_x, chosen_cx - crop_size / 2.0)))
                                shot_crops.append((rel_st + sub_st, rel_st + sub_et, cx_val))
                                last_crop_x = cx_val
                                last_center_x = chosen_cx
                                last_speaker_side = "left" if abs(chosen_cx - left_cx) <= abs(chosen_cx - right_cx) else "right"
                            continue
                        else:
                            feats = extract_spectral_features_at_time(audio, 16000, rel_st + shot_dur * 0.5) if audio is not None else {"f0": 0.0, "rms": 0.0}
                            acoustic_side = classify_active_speaker_multimodal(
                                audio_features=feats,
                                diff_left_lip=0.0,
                                diff_right_lip=0.0,
                                profile_left=prof_left,
                                profile_right=prof_right
                            ) or classify_speaker_pitch(feats.get("f0", 0.0), feats.get("confidence", 0.0), left_pitch, right_pitch)
                            if acoustic_side:
                                chosen_cx = left_cx if acoustic_side == "left" else right_cx
                            else:
                                chosen_cx = right_cx if last_speaker_side == "right" else left_cx
                else:
                    # Un seul sujet (fixe ou en mouvement / cinéma / stand-up / vlog)
                    if shot_dur >= 2.0 and (max_x - min_x) > (crop_size * 0.14):
                        # Caméraman virtuel : suivi fluide sur sujet mobile (deadband + vitesse de pan plafonnée)
                        traj_samples = []
                        n_steps = max(4, min(36, int(round(shot_dur / 0.35)) + 1))
                        for k in range(n_steps):
                            t_rel_k = (shot_dur * k) / float(n_steps - 1)
                            cap.set(cv2.CAP_PROP_POS_FRAMES, int((start_time + rel_st + t_rel_k) * fps))
                            ret_k, frame_k = cap.read()
                            if not ret_k or frame_k is None:
                                continue
                            small_k = cv2.resize(frame_k, (det_w, det_h))
                            _, faces_k = detector.detect(small_k)
                            vf_k = filter_valid_human_faces(faces_k, det_w, det_h, width, height, min_conf=0.45)
                            if vf_k:
                                best_k = max(vf_k, key=lambda item: item["area"])
                                traj_samples.append((t_rel_k, best_k["cx"]))
                        if len(traj_samples) >= 2:
                            smooth_segs = smooth_face_trajectory(traj_samples, crop_size, width)
                            if smooth_segs:
                                for s0, s1, x0, x1 in smooth_segs:
                                    shot_crops.append((round(rel_st + s0, 3), round(rel_st + s1, 3), x0, x1))
                                last_crop_x = smooth_segs[-1][3]
                                last_center_x = last_crop_x + crop_size / 2.0
                                last_speaker_side = "left" if last_center_x < width * 0.5 else "right"
                                continue

                    chosen_cx = float(np.median(xs))
                    facings = [f[2] for f in detected_faces if len(f) > 2 and f[2] is not None]
                    if facings:
                        faces_left = sum(1 for d in facings if d == "faces_left")
                        faces_right = sum(1 for d in facings if d == "faces_right")
                        last_speaker_side = "right" if faces_left >= faces_right else "left"
                    else:
                        last_speaker_side = "left" if chosen_cx < width * 0.5 else "right"

                crop_x = int(max(0, min(max_crop_x, chosen_cx - crop_size / 2.0)))
                last_center_x = chosen_cx

            last_crop_x = crop_x
            shot_crops.append((rel_st, rel_et, crop_x))

        cap.release()
        return shot_crops
    except Exception as exc:
        print(f"[Shorty Reframer] ⚠️ Échec du suivi multi-plans ({exc}) — repli sur détection statique.")
        return None


def _segment_crop_expr(seg: Tuple) -> str:
    """Construit l'expression FFmpeg d'un segment : valeur fixe (3-tuple) ou pan linéaire fluide (4-tuple)."""
    if len(seg) >= 4:
        t0, t1, x0, x1 = float(seg[0]), float(seg[1]), int(seg[2]), int(seg[3])
        dur = t1 - t0
        if x0 == x1 or dur <= 1e-3:
            return str(x0)
        dx = x1 - x0
        return f"({x0}+({dx})*(t-{t0:.3f})/{dur:.3f})"
    return str(int(seg[2]))


def build_dynamic_crop_expression(shot_crops: List[Tuple]) -> str:
    """
    Construit l'expression FFmpeg if(lt(t, T), X1, if(...)) supportant à la fois :
    - les coupes franches entre plans caméra : (t0, t1, x)
    - les pans fluides du caméraman virtuel : (t0, t1, x0, x1)
    """
    if not shot_crops:
        return "0"
    if len(shot_crops) == 1:
        return _segment_crop_expr(shot_crops[0])

    expr = _segment_crop_expr(shot_crops[-1])
    for i in range(len(shot_crops) - 2, -1, -1):
        rel_end = shot_crops[i][1]
        val = _segment_crop_expr(shot_crops[i])
        expr = f"if(lt(t,{rel_end}),{val},{expr})"

    return expr


def build_smooth_crop_expression(shot_crops: List[Tuple]) -> str:
    """Alias explicite de build_dynamic_crop_expression pour les trajectoires fluides (4-tuples)."""
    return build_dynamic_crop_expression(shot_crops)


def filter_valid_human_faces(
    raw_faces,
    det_w: int,
    det_h: int,
    orig_w: int,
    orig_h: int,
    min_conf: float = 0.65,
) -> List[dict]:
    """
    Filtre rigoureusement les détections YuNet pour ne retenir que les véritables visages humains d'intervenants en plateau.
    Élimine systématiquement :
    - Les faux positifs sur du texte explicatif, bullet points, sous-titres, graphiques
    - Les vignettes B-roll ou photos incrustées dans un coin
    - Les logos et bandeaux d'écran
    """
    valid = []
    if raw_faces is None or len(raw_faces) == 0:
        return valid

    scale_x = orig_w / float(det_w)
    scale_y = orig_h / float(det_h)

    for f in raw_faces:
        conf = float(f[14]) if len(f) > 14 else 0.5
        # Confiance stricte pour éliminer le texte et motifs graphiques
        if conf < min_conf:
            continue

        fw = float(f[2]) * scale_x
        fh = float(f[3]) * scale_y
        fx = float(f[0]) * scale_x
        fy = float(f[1]) * scale_y
        cx = fx + fw / 2.0
        cy = fy + fh / 2.0
        area = fw * fh

        # 1. Aspect ratio d'un visage humain (élimine les lignes de texte horizontales ou étirées)
        aspect = fw / max(1.0, fh)
        if aspect < 0.55 or aspect > 1.45:
            continue

        # 2. Dimensions minimales d'un intervenant en plateau (élimine les B-roll miniatures / icônes)
        if fh < 55 or area < 6000:
            continue

        # 3. Zone spatiale valide (élimine les bandeaux inférieurs et coins extrêmes)
        if cy < 0.08 * orig_h or cy > 0.85 * orig_h:
            continue

        # 4. Validation géométrique des 5 repères faciaux anthropométriques (élimine 100% du texte, citations et motifs)
        # YuNet landmarks: rx, ry, lx, ly, nx, ny, rmx, rmy, lmx, lmy
        if len(f) >= 14 and any(f[4:14]):
            rex, rey = float(f[4]) * scale_x, float(f[5]) * scale_y
            lex, ley = float(f[6]) * scale_x, float(f[7]) * scale_y
            nx, ny = float(f[8]) * scale_x, float(f[9]) * scale_y
            rmx, rmy = float(f[10]) * scale_x, float(f[11]) * scale_y
            lmx, lmy = float(f[12]) * scale_x, float(f[13]) * scale_y

            # Écartement horizontal réaliste des deux yeux
            eye_dist = abs(lex - rex)
            if eye_dist < 0.15 * fw or eye_dist > 0.85 * fw:
                continue
            # Horizontalité des yeux (inclinaison max tête en plateau ~35°)
            if abs(ley - rey) > 0.35 * fh:
                continue
            # Nez sous la ligne des yeux
            eyes_mid_y = (rey + ley) * 0.5
            if ny < (eyes_mid_y - 0.05 * fh):
                continue
            # Bouche sous le nez
            mouth_mid_y = (rmy + lmy) * 0.5
            if mouth_mid_y <= ny:
                continue
            # Largeur de bouche proportionnée
            mouth_w = abs(lmx - rmx)
            if mouth_w < 0.10 * fw or mouth_w > 0.85 * fw:
                continue

        valid.append({
            "cx": cx,
            "cy": cy,
            "fw": fw,
            "fh": fh,
            "area": area,
            "conf": conf,
            "facing": get_face_facing_direction(f, scale_x),
        })

    return valid


def evaluate_duo_in_frame(valid_faces: List[dict], orig_w: int, orig_h: int = 1080) -> Tuple[bool, Optional[float], Optional[float]]:
    """
    Détermine si une frame contient 2 intervenants distincts en plateau (vrai plan à deux) :
    - Un intervenant à gauche (cx dans [0.08, 0.48] * orig_w)
    - Un intervenant à droite (cx dans [0.52, 0.92] * orig_w)
    - Écartement horizontal net (> 380px)
    - Tailles de visage équilibrées (au moins 30% de ratio de surface et 52% de ratio de hauteur)
    - Alignement vertical de plateau : têtes situées sur le même plan d'assise studio (delta_cy <= 22% de la hauteur)
    - Rejette formellement : B-rolls incrustés dans un coin, médaillons, photos d'archive, bandeaux et texte
    """
    if len(valid_faces) < 2:
        return False, None, None

    # Filtrer par zones latérales de plateau réalistes (anti-bords extrêmes et anti-centre)
    lefts = [f for f in valid_faces if 0.08 * orig_w <= f["cx"] < orig_w * 0.50]
    rights = [f for f in valid_faces if 0.50 * orig_w <= f["cx"] <= 0.92 * orig_w]

    if not lefts or not rights:
        return False, None, None

    # Visage dominant de chaque côté
    best_left = max(lefts, key=lambda f: f["area"])
    best_right = max(rights, key=lambda f: f["area"])

    # 1. Écartement horizontal réaliste entre deux personnes assises à table
    if (best_right["cx"] - best_left["cx"]) < 380:
        return False, None, None

    # 2. Règle anti-B-Roll / anti-Thumbnail (équilibre des dimensions) :
    # Si l'un des visages est plus de 3.3x plus petit en surface ou moitié moins haut, c'est une vignette/photo incrustée !
    area_ratio = min(best_left["area"], best_right["area"]) / max(best_left["area"], best_right["area"])
    if area_ratio < 0.30:
        return False, None, None

    if "fh" in best_left and "fh" in best_right:
        fh_ratio = min(best_left["fh"], best_right["fh"]) / max(best_left["fh"], best_right["fh"])
        if fh_ratio < 0.52:
            return False, None, None

    # 3. Alignement vertical plateau (anti-B-roll dans un coin supérieur/inférieur) :
    # En plateau studio / podcast, les intervenants sont assis au même niveau
    if "cy" in best_left and "cy" in best_right:
        if abs(best_left["cy"] - best_right["cy"]) > (0.22 * orig_h):
            return False, None, None

    # 4. Exclusion des marges verticales extrêmes (logos, bandeaux, vignettes coin)
    if "cy" in best_left and (best_left["cy"] < 0.10 * orig_h or best_left["cy"] > 0.82 * orig_h):
        return False, None, None
    if "cy" in best_right and (best_right["cy"] < 0.10 * orig_h or best_right["cy"] > 0.82 * orig_h):
        return False, None, None

    return True, best_left["cx"], best_right["cx"]


def analyze_hybrid_segments(
    video_path: str | Path,
    start_time: float,
    end_time: float,
    width: int = 1920,
    height: int = 1080
) -> Optional[List[dict]]:
    """
    Analyse fine seconde par seconde et sur coupures caméra réelles.
    Garantit qu'un plan n'est classé DUO que si 2 personnes distinctes
    sont SIMULTANÉMENT visibles dans la même image, évitant tout dédoublement.
    """
    model_path = str(DEFAULT_YUNET_MODEL.resolve())
    if not os.path.exists(model_path):
        return None

    duration = max(0.5, end_time - start_time)
    raw_cuts = detect_camera_cuts_ffmpeg(video_path, start_time, end_time, threshold=0.20)

    import numpy as np
    import cv2

    # Grille d'évaluation alignée sur les coupures caméra réelles (zéro micro-saut de 20ms)
    eval_times = set([0.0, round(duration, 2)])
    for c in raw_cuts:
        if 0.0 < c < duration:
            eval_times.add(round(c, 2))

    time_points = sorted(list(eval_times))

    try:
        cap = cv2.VideoCapture(str(video_path))
        if not cap.isOpened():
            return None

        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        det_w = 640
        det_h = max(320, int(640 * height / width))
        detector = _get_yunet_detector(model_path, det_w, det_h)

        audio = extract_audio_waveform_segment(video_path, start_time, duration)
        left_pitch, right_pitch = 0.0, 0.0
        last_speaker_side = "left"

        target_aspect = 9.0 / 16.0
        crop_w = int(height * target_aspect)
        if crop_w % 2 != 0:
            crop_w -= 1
        max_crop_x = width - crop_w

        # Pré-passe d'identification des plans solo pour calibrer la signature vocale F0 + spectre
        solo_shots = []
        for i in range(len(time_points) - 1):
            p_st = time_points[i]
            p_et = time_points[i + 1]
            p_dur = p_et - p_st
            mid_t = start_time + p_st + p_dur * 0.5
            cap.set(cv2.CAP_PROP_POS_FRAMES, int(mid_t * fps))
            ret, p_frame = cap.read()
            if not ret or p_frame is None:
                continue
            small = cv2.resize(p_frame, (det_w, det_h))
            _, faces = detector.detect(small)
            v_f = filter_valid_human_faces(faces, det_w, det_h, width, height)
            if len(v_f) == 1:
                cx = v_f[0]["cx"]
                if cx < width * 0.45:
                    solo_shots.append((p_st, p_et, "solo_left"))
                elif cx > width * 0.55:
                    solo_shots.append((p_st, p_et, "solo_right"))
                elif faces is not None and len(faces) >= 1:
                    facing = get_face_facing_direction(faces[0], width / float(det_w))
                    if facing == "faces_right":
                        solo_shots.append((p_st, p_et, "solo_left"))
                    elif facing == "faces_left":
                        solo_shots.append((p_st, p_et, "solo_right"))

        prof_left, prof_right = calibrate_speaker_profiles(
            audio=audio,
            solo_shots=solo_shots,
            sr=16000
        )
        left_pitch = prof_left.f0_median if prof_left.f0_median > 0 else 0.0
        right_pitch = prof_right.f0_median if prof_right.f0_median > 0 else 0.0

        intervals = []
        last_solo_cx = width / 2.0
        last_left_cx = width * 0.28
        last_right_cx = width * 0.72
        last_left_y = height * 0.40
        last_right_y = height * 0.40

        for i in range(len(time_points) - 1):
            st = time_points[i]
            et = time_points[i + 1]
            shot_dur = et - st

            sample_fractions = [0.25, 0.50, 0.75] if shot_dur >= 1.2 else [0.50]
            sampled_frames_faces = []
            duo_votes = 0
            duo_lefts = []
            duo_rights = []
            duo_left_ys = []
            duo_right_ys = []
            mid_frame_cached = None

            for idx_f, frac in enumerate(sample_fractions):
                sample_t = start_time + st + shot_dur * frac
                cap.set(cv2.CAP_PROP_POS_FRAMES, int(sample_t * fps))
                ret, frame = cap.read()
                if not ret or frame is None:
                    continue
                if idx_f == len(sample_fractions) // 2:
                    mid_frame_cached = frame

                small = cv2.resize(frame, (det_w, det_h))
                _, faces = detector.detect(small)

                # Filtrage strict des vrais visages humains (élimine texte, logos et B-roll)
                v_faces = filter_valid_human_faces(faces, det_w, det_h, width, height)
                sampled_frames_faces.append(v_faces)

                is_f_duo, f_left, f_right = evaluate_duo_in_frame(v_faces, width, height)
                if is_f_duo:
                    duo_votes += 1
                    duo_lefts.append(f_left)
                    duo_rights.append(f_right)
                    l_cands = [vf for vf in v_faces if 0.08 * width <= vf["cx"] < width * 0.50]
                    r_cands = [vf for vf in v_faces if width * 0.50 <= vf["cx"] <= 0.92 * width]
                    if l_cands:
                        duo_left_ys.append(max(l_cands, key=lambda vf: vf["area"])["cy"])
                    if r_cands:
                        duo_right_ys.append(max(r_cands, key=lambda vf: vf["area"])["cy"])

            # Règle d'or DUO : La majorité des frames sondées (>= 60%) doivent montrer clairement les 2 personnes à table
            is_duo = False
            left_cx = None
            right_cx = None
            left_y = None
            right_y = None

            if sampled_frames_faces and duo_votes >= (len(sampled_frames_faces) * 0.60) and duo_lefts and duo_rights:
                is_duo = True
                left_cx = float(np.median(duo_lefts))
                right_cx = float(np.median(duo_rights))
                last_left_cx = left_cx
                last_right_cx = right_cx
                if duo_left_ys:
                    left_y = float(np.median(duo_left_ys))
                    last_left_y = left_y
                if duo_right_ys:
                    right_y = float(np.median(duo_right_ys))
                    last_right_y = right_y

            all_detected_faces = [f for ff in sampled_frames_faces for f in ff]

            if is_duo:
                solo_cx = right_cx if last_speaker_side == "right" else left_cx
            elif all_detected_faces:
                solo_cx = float(np.median([f["cx"] for f in all_detected_faces]))
                last_solo_cx = solo_cx
                facings = [f.get("facing") for f in all_detected_faces if f.get("facing")]
                if facings:
                    fl = sum(1 for d in facings if d == "faces_left")
                    fr = sum(1 for d in facings if d == "faces_right")
                    last_speaker_side = "right" if fl >= fr else "left"
                else:
                    last_speaker_side = "left" if solo_cx < width * 0.5 else "right"
            else:
                # Anti-vide : détecteur sujet/personne YOLOv8n ONNX (si présent) puis saliency visuelle (ou centre)
                subj_det = get_subject_detector()
                subj_cx = subj_det.detect_subject_center_x(mid_frame_cached) if (mid_frame_cached is not None and subj_det.available) else None
                solo_cx = subj_cx if subj_cx is not None else (
                    estimate_visual_saliency_center_x(mid_frame_cached) if mid_frame_cached is not None else (width / 2.0)
                )

            crop_x = int(max(0, min(max_crop_x, solo_cx - crop_w / 2.0)))

            # Gestion intelligente des interventions en mode Duo (>= 1.4s) :
            # - Intervention minime (<= 3.5s : acquiescement, relance, rire) -> Split-Screen Duo haut/bas.
            # - Prise de parole soutenue (> 3.5s) -> Solo Full 9:16 centré sur le VRAI locuteur actif
            #   (même s'il n'y a qu'un seul sous-segment, ex: seule la personne de droite parle tout le plan !).
            sub_segments = None
            if is_duo and shot_dur >= 1.4:
                sub_segments = track_active_speaker_two_shot(
                    cap=cap,
                    detector=detector,
                    shot_abs_start=start_time + st,
                    shot_abs_end=start_time + et,
                    orig_w=width,
                    orig_h=height,
                    det_w=det_w,
                    det_h=det_h,
                    fps=fps,
                    left_cx=left_cx,
                    right_cx=right_cx,
                    audio=audio,
                    audio_clip_start=start_time,
                    left_pitch=left_pitch,
                    right_pitch=right_pitch,
                    last_speaker=last_speaker_side,
                    min_hold_duration=1.2,
                    profiles=(prof_left, prof_right)
                )

            if is_duo and sub_segments:
                for sub_st, sub_et, chosen_cx in sub_segments:
                    sub_dur = sub_et - sub_st
                    if sub_dur <= 0.05:
                        continue
                    seg_type = "duo" if sub_dur <= 3.5 else "solo"
                    seg_crop_x = int(max(0, min(max_crop_x, chosen_cx - crop_w / 2.0)))
                    intervals.append({
                        "st": round(st + sub_st, 3),
                        "et": round(st + sub_et, 3),
                        "type": seg_type,
                        "crop_x": seg_crop_x,
                        "cx": chosen_cx,
                        "left_x": left_cx,
                        "right_x": right_cx,
                        "left_y": left_y or last_left_y,
                        "right_y": right_y or last_right_y,
                    })
                    last_speaker_side = "left" if abs(chosen_cx - left_cx) <= abs(chosen_cx - right_cx) else "right"
                    last_solo_cx = chosen_cx
            else:
                intervals.append({
                    "st": st, "et": et,
                    "type": "duo" if is_duo else "solo",
                    "crop_x": crop_x,
                    "cx": solo_cx,
                    "left_x": left_cx or last_left_cx,
                    "right_x": right_cx or last_right_cx,
                    "left_y": left_y or last_left_y,
                    "right_y": right_y or last_right_y,
                })

        if not intervals:
            cap.release()
            return None

        # Fusion propre des sous-intervalles
        merged = []
        for iv in intervals:
            if not merged:
                merged.append(dict(iv))
                continue
            prev = merged[-1]
            if prev["type"] == iv["type"]:
                if iv["type"] == "duo":
                    prev["et"] = iv["et"]
                else:
                    if abs(prev["crop_x"] - iv["crop_x"]) <= 45:
                        prev["et"] = iv["et"]
                    else:
                        merged.append(dict(iv))
            else:
                merged.append(dict(iv))

        # Élimination des micro-glitches DUO (< 1.2s)
        clean_merged = []
        for m in merged:
            dur = m["et"] - m["st"]
            if m["type"] == "duo" and dur < 1.2:
                m["type"] = "solo"
            if clean_merged and clean_merged[-1]["type"] == m["type"]:
                if m["type"] == "duo" or abs(clean_merged[-1]["crop_x"] - m["crop_x"]) <= 45:
                    clean_merged[-1]["et"] = m["et"]
                else:
                    clean_merged.append(dict(m))
            else:
                clean_merged.append(dict(m))

        # Règle d'or de rétention Podcast : quand une seule personne parle en solo pendant plus de 10s,
        # vérifier STRICTEMENT si d'autres personnes sont visibles à l'écran à ce moment :
        # - Si OUI (plan large à deux) : insérer une respiration en mode Split (2.5s à 3.0s) pour relancer l'attention
        # - Si NON (plan serré / solo où une seule personne est cadrée) : RESTER en Full 9:16 solo sans jamais splitter le vide !
        final_segments = []
        for m in clean_merged:
            dur = m["et"] - m["st"]
            if m["type"] == "solo" and dur >= 10.0:
                split_dur = min(3.0, max(2.2, dur * 0.25))
                split_st = round(m["st"] + 7.5, 2)
                split_et = round(split_st + split_dur, 2)

                if split_et > m["et"] - 1.2:
                    split_st = round(max(m["st"] + 5.0, m["et"] - split_dur - 1.5), 2)
                    split_et = round(split_st + split_dur, 2)

                # Sondage rigoureux : d'autres personnes sont-elles RÉELLEMENT à l'écran pendant cette fenêtre ?
                resp_duo_votes = 0
                resp_lefts = []
                resp_rights = []
                resp_samples = [0.25, 0.50, 0.75]

                for r_frac in resp_samples:
                    sample_t = start_time + split_st + split_dur * r_frac
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int(sample_t * fps))
                    ret, r_frame = cap.read()
                    if not ret or r_frame is None:
                        continue
                    r_small = cv2.resize(r_frame, (det_w, det_h))
                    _, r_faces = detector.detect(r_small)
                    v_r_faces = filter_valid_human_faces(r_faces, det_w, det_h, width, height)
                    is_r_duo, r_left, r_right = evaluate_duo_in_frame(v_r_faces, width, height)
                    if is_r_duo:
                        resp_duo_votes += 1
                        resp_lefts.append(r_left)
                        resp_rights.append(r_right)

                # Condition absolue : Il faut que la majorité des frames confirment la présence d'au moins 2 personnes à l'écran
                if resp_duo_votes >= 2 and resp_lefts and resp_rights:
                    actual_left = float(np.median(resp_lefts))
                    actual_right = float(np.median(resp_rights))

                    # 1. Première partie Solo Full
                    p1 = dict(m)
                    p1["et"] = split_st
                    final_segments.append(p1)

                    # 2. Respiration en Duo Split
                    p_split = dict(m)
                    p_split["st"] = split_st
                    p_split["et"] = split_et
                    p_split["type"] = "duo"
                    p_split["left_x"] = actual_left
                    p_split["right_x"] = actual_right
                    final_segments.append(p_split)

                    # 3. Retour en Solo Full : sonder si le locuteur a changé
                    post_cx = m["cx"]
                    post_mid = (split_et + m["et"]) / 2.0
                    cap.set(cv2.CAP_PROP_POS_FRAMES, int((start_time + post_mid) * fps))
                    ret, post_frame = cap.read()
                    if ret and post_frame is not None:
                        small_post = cv2.resize(post_frame, (det_w, det_h))
                        _, post_faces = detector.detect(small_post)
                        v_post = filter_valid_human_faces(post_faces, det_w, det_h, width, height)
                        if v_post:
                            best_post = max(v_post, key=lambda f: f["area"])
                            if abs(best_post["cx"] - post_cx) > 200:
                                post_cx = best_post["cx"]

                    p2 = dict(m)
                    p2["st"] = split_et
                    p2["cx"] = post_cx
                    p2["crop_x"] = int(max(0, min(max_crop_x, post_cx - crop_w / 2.0)))
                    p2["type"] = "solo"
                    final_segments.append(p2)
                else:
                    # Aucune autre personne à l'écran (plan serré solo ou B-roll) : RESTER en Full Solo 9:16
                    final_segments.append(m)
            else:
                final_segments.append(m)

        cap.release()
        return final_segments
    except Exception:
        return None

def build_hybrid_reframing_filter(
    segments: List[dict],
    width: int = 1920,
    height: int = 1080,
    duo_mode: str = "split"
) -> Tuple[str, str]:
    """
    Construit le filtre FFmpeg combinant solo full 9:16 et split-screen duo adaptatif.
    Utilise un recadrage serré 1080x960 par personne avec règle des tiers verticale (y1/y2)
    pour éliminer tout dédoublement et toute tête coupée.
    """
    target_aspect = 9.0 / 16.0
    crop_w = int(height * target_aspect)
    if crop_w % 2 != 0:
        crop_w -= 1

    duo_segs = [s for s in segments if s["type"] == "duo"]
    solo_segs = [s for s in segments if s["type"] == "solo"]

    def _get_crop_x(s):
        if "crop_x" in s:
            return s["crop_x"]
        cx = s.get("cx") or s.get("right_x") or (width / 2.0)
        return int(max(0, min(width - crop_w, cx - crop_w / 2.0)))

    # Cas 1 : Aucun segment duo OU mode duo désactivé ('speaker') -> Cadrage 100% Solo Full 9:16
    if not duo_segs or duo_mode not in ("split", "smart"):
        solo_shots = [(s["st"], s["et"], _get_crop_x(s)) for s in segments]
        if len(solo_shots) > 1:
            expr = build_dynamic_crop_expression(solo_shots)
            filter_graph = (
                f"[0:v]crop={crop_w}:{height}:x='{expr}':y=0,"
                f"scale=1080:1920:flags=bicubic[v]"
            )
            return filter_graph, "full_9_16_multishot"
        else:
            cx = solo_shots[0][2]
            filter_graph = (
                f"[0:v]crop={crop_w}:{height}:{cx}:0,"
                f"scale=1080:1920:flags=bicubic[v]"
            )
            return filter_graph, "full_9_16_face_centered"

    # Cas 2 : Cadrage serré pro pour Split Screen (810x720 par interlocuteur -> scale 1080x960)
    crop_h_split = min(height, int(height * 0.70))
    crop_w_split = int(crop_h_split * (1080.0 / 960.0))
    if crop_w_split % 2 != 0:
        crop_w_split -= 1
    if crop_w_split > width:
        crop_w_split = width
        crop_h_split = int(crop_w_split * (960.0 / 1080.0))
        if crop_h_split % 2 != 0:
            crop_h_split -= 1

    default_y_split = int(max(0, min(height - crop_h_split, height * 0.10)))
    def split_crop(side):
        xs, ys = [], []
        for shot in duo_segs:
            x = max(0, min(width - crop_w_split, shot[f"{side}_x"] - crop_w_split / 2))
            face_y = shot.get(f"{side}_y")
            y = default_y_split if face_y is None else max(
                0, min(height - crop_h_split, face_y - crop_h_split * 0.36)
            )
            xs.append((shot["st"], shot["et"], int(x)))
            ys.append((shot["st"], shot["et"], int(y)))
        if len(xs) == 1:
            return f"crop={crop_w_split}:{crop_h_split}:{xs[0][2]}:{ys[0][2]}"
        x_expr = build_dynamic_crop_expression(xs)
        y_expr = build_dynamic_crop_expression(ys)
        return f"crop={crop_w_split}:{crop_h_split}:x='{x_expr}':y='{y_expr}'"

    top_crop = split_crop("left")
    bottom_crop = split_crop("right")

    if not solo_segs:
        filter_graph = (
            f"[0:v]{top_crop},scale=1080:960:flags=bicubic[top];"
            f"[0:v]{bottom_crop},scale=1080:960:flags=bicubic[bottom];"
            f"[top][bottom]vstack=inputs=2[v]"
        )
        return filter_graph, "split_adaptive"

    # Cas 3 : Hybride Solo + Duo Split
    solo_shots = [(s["st"], s["et"], _get_crop_x(s)) for s in segments]
    solo_expr = build_dynamic_crop_expression(solo_shots)

    enable_conditions = [f"between(t,{s['st']:.3f},{s['et']:.3f})" for s in duo_segs]
    enable_str = "+".join(enable_conditions)

    filter_graph = (
        f"[0:v]split=3[v_solo][v_top][v_bot];"
        f"[v_solo]crop={crop_w}:{height}:x='{solo_expr}':y=0,scale=1080:1920:flags=bicubic[solo];"
        f"[v_top]{top_crop},scale=1080:960:flags=bicubic[top];"
        f"[v_bot]{bottom_crop},scale=1080:960:flags=bicubic[bot];"
        f"[top][bot]vstack=inputs=2[duo];"
        f"[solo][duo]overlay=0:0:enable='{enable_str}'[v]"
    )
    return filter_graph, "hybrid_solo_duo_split"

def get_smart_reframing_filter(
    video_path: str | Path,
    start_time: float,
    end_time: float,
    width: int = 1920,
    height: int = 1080,
    mode: str = "smart",
    is_podcast: bool = False,
    duo_mode: str = "split",
    square_bg: str = "blur"
) -> Tuple[str, str]:
    """
    Point d'entrée principal pour sélectionner la meilleure stratégie de cadrage.
    """
    mode_lower = mode.lower()

    # Détection automatique : Si la vidéo source est déjà au format vertical 9:16 natif (ex: 1080x1920, 720x1280)
    # Ne jamais rogner en carré 1:1 ni ajouter de bandes noires destructrices
    aspect_ratio = width / max(1, height)
    if aspect_ratio <= 0.65 and mode_lower in ["smart", "1:1", "full", "passthrough", "native"]:
        if width == 1080 and height == 1920:
            return "[0:v]null[v]", "native_vertical_passthrough"
        return "[0:v]scale=1080:1920:flags=bicubic[v]", "native_vertical_passthrough"

    if mode_lower == "stream_split":
        from tools.layout_specs import get_format_spec

        # Normalized webcam bounds for the top-left overlay in the source.
        inset = get_format_spec(mode_lower)["source_webcam"]
        x = int(width * inset["x"] / 2) * 2
        y = int(height * inset["y"] / 2) * 2
        w = max(2, int(width * inset["width"] / 2) * 2)
        h = max(2, int(height * inset["height"] / 2) * 2)
        # Center the action, shifting right only when the webcam overlaps it.
        action_w = min(width - x - w, int(height * 1080 / 1280)) // 2 * 2
        if action_w < 2:
            raise ValueError("Source trop petite pour stream_split.")
        action_x = max(x + w, (width - action_w) // 2) // 2 * 2
        graph = (
            f"[0:v]split=2[action][cam];"
            f"[action]crop={action_w}:ih:{action_x}:0,"
            "scale=1080:1280:force_original_aspect_ratio=increase,"
            "crop=1080:1280,setsar=1[top];"
            f"[cam]crop={w}:{h}:{x}:{y},"
            "scale=1080:640:force_original_aspect_ratio=increase,"
            "crop=1080:640,setsar=1[bottom];"
            "[top][bottom]vstack=inputs=2[v]"
        )
        return graph, "stream_split"

    if mode_lower == "split":
        return get_split_screen_filter(width, height), "split_forced"

    def _is_dynamic_shots(shots: Optional[List[Tuple]]) -> bool:
        if not shots:
            return False
        if len(shots) > 1:
            return True
        seg0 = shots[0]
        return len(seg0) >= 4 and int(seg0[2]) != int(seg0[3])

    if mode_lower == "full":
        # 1. Recadrage hybride Solo + Split-Screen en mode duo_mode='split' ou 'smart'
        if duo_mode in ("split", "smart"):
            hybrid_segs = analyze_hybrid_segments(video_path, start_time, end_time, width, height)
            if hybrid_segs:
                return build_hybrid_reframing_filter(hybrid_segs, width, height, duo_mode=duo_mode)

        # 2. Format podcast standard (duo_mode='speaker') : focus 100% sur le locuteur actif via caméra cuts & YuNet
        shot_crops = detect_camera_cuts_and_crops(video_path, start_time, end_time, width, height, mode="full")
        crop_w = int(height * (9.0 / 16.0))
        if crop_w % 2 != 0:
            crop_w -= 1

        if _is_dynamic_shots(shot_crops):
            crop_expr = build_dynamic_crop_expression(shot_crops)
            filter_graph = (
                f"[0:v]crop={crop_w}:{height}:x='{crop_expr}':y=0,"
                f"scale=1080:1920:flags=bicubic[v]"
            )
            return filter_graph, "full_9_16_multishot"
        elif shot_crops and len(shot_crops) == 1:
            crop_x = shot_crops[0][2]
            filter_graph = (
                f"[0:v]crop={crop_w}:{height}:{crop_x}:0,"
                f"scale=1080:1920:flags=bicubic[v]"
            )
            return filter_graph, "full_9_16_face_centered"

        single, left, right = detect_speaker_positions(video_path, start_time, end_time)
        chosen_cx = single if single is not None else (width / 2.0)
        return get_full_vertical_filter(width, height, center_x=chosen_cx), "full_9_16"

    if mode_lower in ["card", "rounded", "rounded_corners", "crop_card_1to1", "card_1to1", "rounded_card_1to1", "crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"]:
        crop_size = min(width, height)
        # Positionnement de la carte : y=520 si crop_card_title pour laisser plus d'espace au titre, sinon y=460 (centré)
        card_y = 520 if mode_lower in ["crop_card_title", "card_title", "crop_card_header", "card_header", "card_with_title", "rounded_card_title"] else None
        # 1. Tenter la détection dynamique multi-plans avec tracking des visages
        # Podcasts also need per-shot tracking, never a clip-wide average.
        shot_crops = detect_camera_cuts_and_crops(video_path, start_time, end_time, width, height, mode="speaker_square")
        if _is_dynamic_shots(shot_crops):
            crop_expr = build_dynamic_crop_expression(shot_crops)
            return get_rounded_card_filter(width, height, crop_x_expr=crop_expr, card_y=card_y), "rounded_card_dynamic_multishot"
        elif shot_crops and len(shot_crops) == 1:
            crop_x = shot_crops[0][2]
            center_x = crop_x + (crop_size / 2.0)
            return get_rounded_card_filter(width, height, center_x=center_x, card_y=card_y), "rounded_card_face_centered"

        # 2. Cadrage statique intelligent avec détection faciale YuNet
        single, left, right = detect_speaker_positions(video_path, start_time, end_time)
        chosen_cx = single if single is not None else (width / 2.0)
        return get_rounded_card_filter(width, height, center_x=chosen_cx, card_y=card_y), "rounded_card_centered"

    if mode_lower in ["blur", "fit"]:
        return get_blurred_background_filter(width, height), "blur_background"

    # Format Carré 1:1 (1080x1080) avec vidéo 16:9 entière au centre et bandes/fond flou
    if mode_lower in ["square", "1:1", "square_blur", "square_black", "square_blackbars"]:
        if mode_lower in ["square_black", "square_blackbars"] or square_bg in ["black", "blackbars"]:
            return get_square_letterbox_filter(width, height), "1:1_black_bars"
        else:
            return get_square_blurred_background_filter(width, height), "1:1_blur_background"

    # Mode par défaut : Tri-Zone Smart 1:1 ou Carré Natif Pur 1:1
    is_square_native = mode_lower in ["square", "1:1"]
    crop_size = min(width, height)
    pad_y = (CANVAS_HEIGHT - 1080) // 2

    # 1. Tenter la détection multi-plans
    if not is_podcast:
        shot_crops = detect_camera_cuts_and_crops(video_path, start_time, end_time, width, height)
        if _is_dynamic_shots(shot_crops):
            crop_expr = build_dynamic_crop_expression(shot_crops)
            if is_square_native:
                filter_graph = (
                    f"[0:v]crop={crop_size}:{crop_size}:x='{crop_expr}':y=0,"
                    f"scale=1080:1080:flags=bicubic[v]"
                )
                return filter_graph, "1:1_dynamic_multishot_square"
            else:
                filter_graph = (
                    f"[0:v]crop={crop_size}:{crop_size}:x='{crop_expr}':y=0,"
                    f"scale=1080:1080:flags=bicubic,"
                    f"pad=1080:1920:0:{pad_y}:color=black[v]"
                )
                return filter_graph, "1:1_dynamic_multishot"
        elif shot_crops and len(shot_crops) == 1:
            crop_x = shot_crops[0][2]
            if is_square_native:
                filter_graph = (
                    f"[0:v]crop={crop_size}:{crop_size}:{crop_x}:0,"
                    f"scale=1080:1080:flags=bicubic[v]"
                )
                return filter_graph, "1:1_face_centered_square"
            else:
                filter_graph = (
                    f"[0:v]crop={crop_size}:{crop_size}:{crop_x}:0,"
                    f"scale=1080:1080:flags=bicubic,"
                    f"pad=1080:1920:0:{pad_y}:color=black[v]"
                )
                return filter_graph, "1:1_face_centered"

    # 2. Cadrage statique intelligent
    single, left, right = detect_speaker_positions(video_path, start_time, end_time)

    if left and right:
        dist = right - left
        if dist <= (crop_size * 0.82):
            mid = (left + right) / 2.0
            if is_square_native:
                return get_pure_square_filter(width, height, center_x=mid), "1:1_both_speakers_square"
            return get_1to1_canvas_filter(width, height, center_x=mid), "1:1_both_speakers"
        if is_podcast:
            return get_split_screen_filter(width, height, left_x=left, right_x=right), "split_podcast"
        if is_square_native:
            return get_pure_square_filter(width, height, center_x=single or ((left + right) / 2.0)), "1:1_single_speaker_square"
        return get_1to1_canvas_filter(width, height, center_x=single or ((left + right) / 2.0)), "1:1_single_speaker"

    if single:
        if is_square_native:
            return get_pure_square_filter(width, height, center_x=single), "1:1_single_speaker_square"
        return get_1to1_canvas_filter(width, height, center_x=single), "1:1_single_speaker"

    if is_square_native:
        return get_pure_square_filter(width, height, center_x=width / 2.0), "1:1_center_square"
    return get_1to1_canvas_filter(width, height, center_x=width / 2.0), "1:1_center"
