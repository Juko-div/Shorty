"""
Moteur léger de petits modèles IA locaux (100 % CPU, optimisé pour PC portable type ThinkPad E580).
Chaque modèle est optionnel avec repli automatique et transparent :
1. FaceMeshLipTracker (MediaPipe FaceMesh, ~3 Mo) :
   Mesure l'ouverture réelle de la bouche (MAR = Mouth Aspect Ratio) insensible aux hochements
   de tête, sourires et variations de lumière.
2. LocalVoiceActivityDetector (Silero VAD ONNX, ~2 Mo) :
   Distingue la vraie parole humaine de la musique, des rires, des applaudissements et du bruit.
3. LocalSpeakerEmbedder (WeSpeaker / ECAPA-TDNN ONNX, ~6-15 Mo) :
   Calcule une empreinte vocale neuronale (embedding) capable de séparer 2 hommes ou 2 femmes
   ayant des voix très proches.
4. LocalSubjectDetector (YOLOv8n / YOLO11n ONNX, ~6 Mo via OpenCV DNN) :
   Suit le corps (`person`) ou l'objet principal quand aucun visage n'est visible (personne de dos,
   profil extrême, scène cinéma/action, B-roll produit).
"""

from __future__ import annotations

import math
import threading
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from config import (
    DEFAULT_YUNET_MODEL,
    DEFAULT_SILERO_VAD_MODEL,
    DEFAULT_SPEAKER_EMBEDDING_MODEL,
    DEFAULT_SUBJECT_DETECTOR_MODEL,
)

_MODELS_TLS = threading.local()


# ==============================================================================
# FONCTIONS PURES (TESTABLES SANS DÉPENDANCES C/GPU)
# ==============================================================================

def compute_mouth_aspect_ratio(
    upper_inner: Tuple[float, float],
    lower_inner: Tuple[float, float],
    left_corner: Tuple[float, float],
    right_corner: Tuple[float, float],
) -> float:
    """
    Calcule le Mouth Aspect Ratio (MAR) géométrique :
      MAR = distance(lèvre_sup_int, lèvre_inf_int) / distance(coin_gauche, coin_droit)
    Invariant à la taille du visage, à la lumière et aux hochements de tête.
    Bouche fermée : ~0.00 à 0.05 | Parole active : ~0.10 à 0.45+.
    """
    mouth_width = math.hypot(
        float(right_corner[0]) - float(left_corner[0]),
        float(right_corner[1]) - float(left_corner[1]),
    )
    if mouth_width <= 1e-6:
        return 0.0
    mouth_open = math.hypot(
        float(lower_inner[0]) - float(upper_inner[0]),
        float(lower_inner[1]) - float(upper_inner[1]),
    )
    return max(0.0, min(1.5, mouth_open / mouth_width))


def cosine_similarity(vec_a: Sequence[float], vec_b: Sequence[float]) -> float:
    """Similarité cosinus pure Python entre deux embeddings vocaux [-1.0, 1.0]."""
    n = min(len(vec_a), len(vec_b))
    if n == 0:
        return 0.0
    dot = 0.0
    norm_a = 0.0
    norm_b = 0.0
    for i in range(n):
        a = float(vec_a[i])
        b = float(vec_b[i])
        dot += a * b
        norm_a += a * a
        norm_b += b * b
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return max(-1.0, min(1.0, dot / math.sqrt(norm_a * norm_b)))


def mar_to_lip_activity_score(mar: float, prev_mar: Optional[float] = None) -> float:
    """
    Convertit l'ouverture géométrique MAR (et sa vélocité |MAR(t) - MAR(t-1)|)
    sur la même échelle d'activité labiale (~0 à 18) que le moteur multimodal.
    Un visage bouche fermée qui hoche la tête reste proche de 0.
    """
    open_excess = max(0.0, float(mar) - 0.045)
    vel = abs(float(mar) - float(prev_mar)) if prev_mar is not None else 0.0
    # L'articulation vocale combine ouverture effective + variation rapide entre frames
    score = (open_excess * 26.0) + (vel * 45.0)
    return min(25.0, max(0.0, score))


# ==============================================================================
# 1. MEDIAPIPE FACEMESH LIP TRACKER (CPU ~2-4ms/visage, ~3 Mo)
# ==============================================================================

class FaceMeshLipTracker:
    """
    Wrapper léger autour de MediaPipe FaceMesh (si installé).
    Extrait le Mouth Aspect Ratio (MAR) directement sur le crop du visage détecté par YuNet.
    """

    def __init__(self) -> None:
        self._mesh = None
        self._available = False
        try:
            import mediapipe as mp  # type: ignore
            if hasattr(mp, "solutions") and hasattr(mp.solutions, "face_mesh"):
                self._mesh = mp.solutions.face_mesh.FaceMesh(
                    static_image_mode=True,
                    max_num_faces=1,
                    refine_landmarks=False,
                    min_detection_confidence=0.45,
                )
                self._available = True
        except Exception:
            self._mesh = None
            self._available = False

    @property
    def available(self) -> bool:
        return self._available and self._mesh is not None

    def measure_mar(
        self,
        frame,
        face,
        orig_w: int,
        orig_h: int,
        det_w: int,
        det_h: int,
    ) -> Optional[float]:
        """Retourne le MAR géométrique pour un visage YuNet, ou None si indisponible."""
        if not self.available or frame is None or face is None:
            return None
        try:
            import cv2
            scale_x = orig_w / float(det_w)
            scale_y = orig_h / float(det_h)
            fx, fy, fw, fh = [float(v) for v in face[:4]]
            x0 = int(max(0, (fx - 0.25 * fw) * scale_x))
            y0 = int(max(0, (fy - 0.25 * fh) * scale_y))
            x1 = int(min(orig_w, (fx + 1.25 * fw) * scale_x))
            y1 = int(min(orig_h, (fy + 1.25 * fh) * scale_y))
            if (x1 - x0) < 24 or (y1 - y0) < 24:
                return None

            roi = frame[y0:y1, x0:x1]
            if roi.size == 0:
                return None
            # Limiter la taille du crop pour garder < 3ms sur CPU ThinkPad E580
            if roi.shape[1] > 192 or roi.shape[0] > 192:
                roi = cv2.resize(roi, (160, 160))
            rgb = cv2.cvtColor(roi, cv2.COLOR_BGR2RGB)
            res = self._mesh.process(rgb)
            if not res or not res.multi_face_landmarks:
                return None
            lms = res.multi_face_landmarks[0].landmark
            # Landmarks MediaPipe 468 : 13=lèvre sup int, 14=lèvre inf int, 61=coin gauche, 291=coin droit
            upper = (lms[13].x, lms[13].y)
            lower = (lms[14].x, lms[14].y)
            left_c = (lms[61].x, lms[61].y)
            right_c = (lms[291].x, lms[291].y)
            return compute_mouth_aspect_ratio(upper, lower, left_c, right_c)
        except Exception:
            return None


def get_facemesh_lip_tracker() -> FaceMeshLipTracker:
    tracker = getattr(_MODELS_TLS, "facemesh_tracker", None)
    if tracker is None:
        tracker = FaceMeshLipTracker()
        _MODELS_TLS.facemesh_tracker = tracker
    return tracker


# ==============================================================================
# 2. SILERO VAD ONNX (CPU < 1ms/fenêtre, ~2 Mo)
# ==============================================================================

class LocalVoiceActivityDetector:
    """
    Détecteur d'activité vocale (parole humaine vs musique/bruit/rires).
    Utilise `models/silero_vad.onnx` via onnxruntime si présent ; sinon retourne None
    pour laisser le pipeline utiliser son seuil RMS spectral.
    """

    def __init__(self, model_path: Path = DEFAULT_SILERO_VAD_MODEL) -> None:
        self._session = None
        self._available = False
        self._model_path = Path(model_path)
        if not self._model_path.exists():
            return
        try:
            import onnxruntime as ort  # type: ignore
            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = 2
            sess_opts.inter_op_num_threads = 1
            self._session = ort.InferenceSession(
                str(self._model_path),
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"],
            )
            self._available = True
        except Exception:
            self._session = None
            self._available = False

    @property
    def available(self) -> bool:
        return self._available and self._session is not None

    def speech_probability(self, audio, sr: int, t_sec: float, win_sec: float = 0.064) -> Optional[float]:
        """Retourne la probabilité de parole humaine [0..1] à l'instant t_sec, ou None si modèle absent."""
        if not self.available or audio is None or sr != 16000:
            return None
        try:
            import numpy as np
            chunk_len = 512  # Silero VAD v5 16kHz chunk
            center = int(t_sec * sr)
            st = max(0, center - chunk_len // 2)
            et = st + chunk_len
            if et > len(audio):
                st = max(0, len(audio) - chunk_len)
                et = len(audio)
            chunk = audio[st:et].astype(np.float32)
            if len(chunk) < chunk_len:
                chunk = np.pad(chunk, (0, chunk_len - len(chunk)))

            inp_names = {i.name for i in self._session.get_inputs()}
            feed: Dict[str, Any] = {"input": chunk.reshape(1, -1)}
            if "sr" in inp_names:
                feed["sr"] = np.array(16000, dtype=np.int64)
            if "state" in inp_names:
                feed["state"] = np.zeros((2, 1, 128), dtype=np.float32)
            elif "h" in inp_names and "c" in inp_names:
                feed["h"] = np.zeros((2, 1, 64), dtype=np.float32)
                feed["c"] = np.zeros((2, 1, 64), dtype=np.float32)
            out = self._session.run(None, feed)
            prob = float(np.ravel(out[0])[0])
            return max(0.0, min(1.0, prob))
        except Exception:
            return None


def get_voice_activity_detector() -> LocalVoiceActivityDetector:
    vad = getattr(_MODELS_TLS, "silero_vad", None)
    if vad is None:
        vad = LocalVoiceActivityDetector()
        _MODELS_TLS.silero_vad = vad
    return vad


# ==============================================================================
# 3. SPEAKER EMBEDDING ONNX (WeSpeaker / ECAPA-TDNN CPU ~15ms, ~6-15 Mo)
# ==============================================================================

class LocalSpeakerEmbedder:
    """
    Extrait un embedding vocal neuronal depuis `models/speaker_embedding.onnx` (si présent).
    Permet de séparer 2 locuteurs de même sexe / même registre tonal sur CPU.
    """

    def __init__(self, model_path: Path = DEFAULT_SPEAKER_EMBEDDING_MODEL) -> None:
        self._session = None
        self._available = False
        self._model_path = Path(model_path)
        if not self._model_path.exists():
            return
        try:
            import onnxruntime as ort  # type: ignore
            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = 2
            sess_opts.inter_op_num_threads = 1
            self._session = ort.InferenceSession(
                str(self._model_path),
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"],
            )
            self._available = True
        except Exception:
            self._session = None
            self._available = False

    @property
    def available(self) -> bool:
        return self._available and self._session is not None

    def extract_embedding(self, audio, sr: int, t_sec: float, win_sec: float = 0.8) -> Optional[List[float]]:
        """Extrait un vecteur d'empreinte vocale normalisé L2 autour de t_sec (ou None si indisponible)."""
        if not self.available or audio is None or sr != 16000:
            return None
        try:
            import numpy as np
            win_len = int(win_sec * sr)
            center = int(t_sec * sr)
            st = max(0, center - win_len // 2)
            et = min(len(audio), st + win_len)
            seg = audio[st:et].astype(np.float32)
            if len(seg) < int(0.3 * sr):
                return None

            inp = self._session.get_inputs()[0]
            inp_shape = inp.shape
            # Support des modèles prenant directement une forme d'onde 1D [1, T]
            if len(inp_shape) == 2:
                out = self._session.run(None, {inp.name: seg.reshape(1, -1)})
            else:
                # Modèles prenant des fbanks log-mel [1, T_frames, 80] (standard WeSpeaker/ECAPA)
                fbanks = _compute_log_mel_fbank(seg, sr=sr, n_mels=80)
                if fbanks is None:
                    return None
                out = self._session.run(None, {inp.name: fbanks[np.newaxis, :, :].astype(np.float32)})

            emb = np.ravel(out[0]).astype(np.float32)
            norm = float(np.linalg.norm(emb))
            if norm <= 1e-8:
                return None
            return (emb / norm).tolist()
        except Exception:
            return None


def _compute_log_mel_fbank(wav, sr: int = 16000, n_mels: int = 80):
    """Calcule une matrice log-Mel fbank légère (25ms / 10ms) en NumPy pur pour WeSpeaker/ECAPA ONNX."""
    try:
        import numpy as np
        frame_len = int(0.025 * sr)  # 400
        hop_len = int(0.010 * sr)    # 160
        n_fft = 512
        if len(wav) < frame_len:
            return None
        n_frames = 1 + (len(wav) - frame_len) // hop_len
        idx = np.arange(frame_len)[None, :] + np.arange(n_frames)[:, None] * hop_len
        frames = wav[idx] * np.hanning(frame_len).astype(np.float32)
        mag_sq = np.abs(np.fft.rfft(frames, n=n_fft)) ** 2

        # Banc de filtres Mel triangulaires (20 Hz -> 7600 Hz)
        def _hz_to_mel(hz):
            return 2595.0 * np.log10(1.0 + hz / 700.0)

        def _mel_to_hz(mel):
            return 700.0 * (10.0 ** (mel / 2595.0) - 1.0)

        mel_pts = np.linspace(_hz_to_mel(20.0), _hz_to_mel(7600.0), n_mels + 2)
        hz_pts = _mel_to_hz(mel_pts)
        bins = np.floor((n_fft + 1) * hz_pts / sr).astype(int)
        fbank = np.zeros((n_mels, n_fft // 2 + 1), dtype=np.float32)
        for m in range(1, n_mels + 1):
            b_l, b_c, b_r = bins[m - 1], bins[m], bins[m + 1]
            if b_c > b_l:
                fbank[m - 1, b_l:b_c] = (np.arange(b_l, b_c) - b_l) / float(b_c - b_l)
            if b_r > b_c:
                fbank[m - 1, b_c:b_r] = (b_r - np.arange(b_c, b_r)) / float(b_r - b_c)

        mel_spec = np.maximum(1e-10, mag_sq @ fbank.T)
        log_mel = np.log(mel_spec)
        log_mel -= np.mean(log_mel, axis=0, keepdims=True)
        return log_mel
    except Exception:
        return None


def get_speaker_embedder() -> LocalSpeakerEmbedder:
    emb = getattr(_MODELS_TLS, "speaker_embedder", None)
    if emb is None:
        emb = LocalSpeakerEmbedder()
        _MODELS_TLS.speaker_embedder = emb
    return emb


# ==============================================================================
# 4. YOLOV8N / YOLO11N SUBJECT DETECTOR (OpenCV DNN CPU ~25ms, ~6 Mo)
# ==============================================================================

class LocalSubjectDetector:
    """
    Détecte les personnes entières (même de dos / profil extrême) ou l'objet principal
    sur les plans sans visage via `models/yolov8n.onnx` (OpenCV DNN, zéro dépendance supplémentaire).
    """

    def __init__(self, model_path: Path = DEFAULT_SUBJECT_DETECTOR_MODEL) -> None:
        self._net = None
        self._available = False
        self._model_path = Path(model_path)
        if not self._model_path.exists():
            return
        try:
            import cv2
            self._net = cv2.dnn.readNetFromONNX(str(self._model_path))
            self._available = True
        except Exception:
            self._net = None
            self._available = False

    @property
    def available(self) -> bool:
        return self._available and self._net is not None

    def detect_subject_center_x(self, frame, conf_thresh: float = 0.35) -> Optional[float]:
        """Retourne le centre horizontal (cx) de la personne/objet principal, ou None si absent."""
        if not self.available or frame is None or getattr(frame, "size", 0) == 0:
            return None
        try:
            import cv2
            import numpy as np
            orig_h, orig_w = frame.shape[:2]
            inp_size = 320
            blob = cv2.dnn.blobFromImage(frame, 1.0 / 255.0, (inp_size, inp_size), swapRB=True, crop=False)
            self._net.setInput(blob)
            outputs = self._net.forward()
            preds = outputs[0]
            # YOLOv8/11 ONNX output : (1, 84, N) ou (84, N) -> transposer en (N, 84)
            if preds.ndim == 3:
                preds = preds[0]
            if preds.shape[0] < preds.shape[1]:
                preds = preds.T

            best_person = None
            best_other = None
            scale_x = orig_w / float(inp_size)

            for row in preds:
                if len(row) < 6:
                    continue
                class_scores = row[4:]
                cls_id = int(np.argmax(class_scores))
                score = float(class_scores[cls_id])
                if score < conf_thresh:
                    continue
                cx = float(row[0]) * scale_x
                bw = float(row[2]) * scale_x
                bh = float(row[3]) * (orig_h / float(inp_size))
                weight = score * (bw * bh)
                if cls_id == 0:  # COCO class 0 = person
                    if best_person is None or weight > best_person[0]:
                        best_person = (weight, cx)
                else:
                    if best_other is None or weight > best_other[0]:
                        best_other = (weight, cx)

            chosen = best_person or best_other
            if chosen is not None:
                return float(max(orig_w * 0.10, min(orig_w * 0.90, chosen[1])))
            return None
        except Exception:
            return None


def get_subject_detector() -> LocalSubjectDetector:
    det = getattr(_MODELS_TLS, "subject_detector", None)
    if det is None:
        det = LocalSubjectDetector()
        _MODELS_TLS.subject_detector = det
    return det


# ==============================================================================
# DIAGNOSTIC SYSTÈME (pour `python shorty.py info`)
# ==============================================================================

def get_local_models_status() -> Dict[str, Any]:
    """Retourne l'état exact des petits modèles IA locaux CPU (ThinkPad / Laptop friendly)."""
    def _has_pkg(name: str) -> bool:
        try:
            __import__(name)
            return True
        except Exception:
            return False

    has_mp = _has_pkg("mediapipe")
    has_ort = _has_pkg("onnxruntime")
    has_cv2 = _has_pkg("cv2")

    yunet_ok = DEFAULT_YUNET_MODEL.exists()
    vad_ok = DEFAULT_SILERO_VAD_MODEL.exists() and has_ort
    spk_ok = DEFAULT_SPEAKER_EMBEDDING_MODEL.exists() and has_ort
    yolo_ok = DEFAULT_SUBJECT_DETECTOR_MODEL.exists() and has_cv2

    return {
        "runtimes": {
            "opencv": has_cv2,
            "mediapipe": has_mp,
            "onnxruntime": has_ort,
        },
        "models": {
            "yunet_face": {
                "active": yunet_ok and has_cv2,
                "path": str(DEFAULT_YUNET_MODEL),
                "role": "Détection visages + 5 landmarks (CPU ~8ms)",
            },
            "mediapipe_facemesh": {
                "active": has_mp,
                "package": "mediapipe",
                "role": "Ouverture géométrique des lèvres MAR (anti-hochement de tête, CPU ~3ms)",
            },
            "silero_vad": {
                "active": vad_ok,
                "path": str(DEFAULT_SILERO_VAD_MODEL),
                "role": "VAD parole humaine vs musique/rires/bruit (CPU <1ms)",
            },
            "speaker_embedding": {
                "active": spk_ok,
                "path": str(DEFAULT_SPEAKER_EMBEDDING_MODEL),
                "role": "Empreinte vocale neuronale WeSpeaker/ECAPA (sépare 2 voix proches, CPU ~15ms)",
            },
            "yolov8n_subject": {
                "active": yolo_ok,
                "path": str(DEFAULT_SUBJECT_DETECTOR_MODEL),
                "role": "Suivi personne de dos / objet sur plans sans visage (CPU ~25ms)",
            },
        },
    }
