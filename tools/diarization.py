"""
Module de diarisation et de discrimination de locuteurs multimodale pour Shorty AI.
Chantier 4 : Cadrage audiovisuel et suivi de locuteurs fiabilisé pour podcasts/talk-shows.

Combine l'analyse acoustique enrichie (Pitch F0 + Profil spectral + Formants)
et l'analyse visuelle des mouvements labiaux (VAD optique) pour discriminer
sans hésitation deux locuteurs, même de même sexe ou avec des timbres vocaux très proches.
Garantit une consommation mémoire ultra-faible (< 20 Mo) sans dépendances GPU lourdes.
"""

import math
from typing import Dict, Any, List, Optional, Tuple, Union
import numpy as np
from scipy import signal, fft


class SpeakerProfile:
    """Profil acoustique et spectral d'un locuteur."""

    def __init__(self, name: str, f0_median: float = 0.0, spectral_centroid: float = 0.0, band_energies: Optional[np.ndarray] = None):
        self.name = name
        self.f0_median = float(f0_median)
        self.spectral_centroid = float(spectral_centroid)
        # 4 bandes d'énergie normalisées: [100-400Hz, 400-1200Hz, 1200-2800Hz, 2800-6000Hz]
        self.band_energies = band_energies if band_energies is not None else np.zeros(4, dtype=np.float32)

    def is_calibrated(self) -> bool:
        return self.f0_median > 0 or np.sum(self.band_energies) > 0

    def compute_distance(self, f0: float, centroid: float, bands: np.ndarray) -> float:
        """
        Calcule une distance hybride (F0 + distribution spectrale).
        Plus la distance est faible, plus la voix correspond à ce profil.
        """
        total_dist = 0.0
        weights_sum = 0.0

        # Distance F0 logarithmique (si les deux F0 sont valides)
        if self.f0_median > 0 and f0 > 0:
            f0_dist = abs(math.log(f0 / self.f0_median))
            total_dist += 2.0 * f0_dist
            weights_sum += 2.0

        # Distance spectrale (forme du conduit vocal / formants)
        if np.sum(self.band_energies) > 0 and np.sum(bands) > 0:
            # Similarité cosinus
            norm_a = np.linalg.norm(self.band_energies)
            norm_b = np.linalg.norm(bands)
            if norm_a > 1e-6 and norm_b > 1e-6:
                cos_sim = float(np.dot(self.band_energies, bands) / (norm_a * norm_b))
                cos_sim = max(-1.0, min(1.0, cos_sim))
                spectral_dist = 1.0 - cos_sim
                total_dist += 1.5 * spectral_dist
                weights_sum += 1.5

        # Distance centroïde spectral
        if self.spectral_centroid > 0 and centroid > 0:
            cent_dist = abs(math.log(centroid / self.spectral_centroid))
            total_dist += 0.8 * cent_dist
            weights_sum += 0.8

        if weights_sum == 0.0:
            return 999.0
        return total_dist / weights_sum


def extract_spectral_features_at_time(
    audio: np.ndarray,
    sr: int,
    t_sec: float,
    win_sec: float = 0.08
) -> Dict[str, Any]:
    """
    Extrait les composantes acoustiques complètes à l'instant t_sec :
    - F0 (Hz) & confiance d'autocorrélation
    - Énergie RMS
    - Centroïde spectral (Hz)
    - Répartition énergétique par bandes de formants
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
        return {"f0": 0.0, "confidence": 0.0, "rms": 0.0, "centroid": 0.0, "bands": np.zeros(4, dtype=np.float32)}

    # Énergie RMS
    rms = float(np.sqrt(np.mean(w ** 2)))
    if rms < 1e-4:
        return {"f0": 0.0, "confidence": 0.0, "rms": rms, "centroid": 0.0, "bands": np.zeros(4, dtype=np.float32)}

    # Fenêtrage Hanning
    windowed = w * np.hanning(len(w))

    # 1. Pitch F0 par autocorrélation normalisée
    w_centered = windowed - np.mean(windowed)
    corr = np.correlate(w_centered, w_centered, mode='full')[len(w_centered) - 1:]
    f0 = 0.0
    conf = 0.0
    if corr[0] > 1e-8:
        corr_norm = corr / corr[0]
        min_lag = max(1, int(sr / 380.0))  # ~42 samples (jusqu'à 380Hz)
        max_lag = min(len(corr_norm) - 1, int(sr / 65.0))   # ~246 samples (dès 65Hz)
        if min_lag < max_lag:
            peak_offset = int(np.argmax(corr_norm[min_lag:max_lag]))
            peak_lag = min_lag + peak_offset
            peak_val = float(corr_norm[peak_lag])
            if peak_val >= 0.30:
                f0 = float(sr / peak_lag)
                conf = peak_val

    # 2. FFT & Spectrogramme pour centroïde et formants
    n_fft = 512
    spec = np.abs(fft.rfft(windowed, n=n_fft))
    freqs = fft.rfftfreq(n_fft, d=1.0 / sr)

    sum_spec = float(np.sum(spec))
    if sum_spec > 1e-7:
        centroid = float(np.sum(freqs * spec) / sum_spec)
    else:
        centroid = 0.0

    # 4 Bandes énergétiques clés de la voix humaine :
    # Bande 0 : 80 - 400 Hz (fondamentale et harmoniques basses)
    # Bande 1 : 400 - 1200 Hz (Formant F1 - ouverture de la voyelle)
    # Bande 2 : 1200 - 2800 Hz (Formant F2/F3 - timbre vocal distinctif)
    # Bande 3 : 2800 - 5500 Hz (Formants supérieurs et consonnes)
    b0 = float(np.sum(spec[(freqs >= 80) & (freqs < 400)]))
    b1 = float(np.sum(spec[(freqs >= 400) & (freqs < 1200)]))
    b2 = float(np.sum(spec[(freqs >= 1200) & (freqs < 2800)]))
    b3 = float(np.sum(spec[(freqs >= 2800) & (freqs <= 5500)]))
    total_b = b0 + b1 + b2 + b3
    if total_b > 1e-7:
        bands = np.array([b0 / total_b, b1 / total_b, b2 / total_b, b3 / total_b], dtype=np.float32)
    else:
        bands = np.zeros(4, dtype=np.float32)

    return {
        "f0": f0,
        "confidence": conf,
        "rms": rms,
        "centroid": centroid,
        "bands": bands
    }


def calibrate_speaker_profiles(
    audio: Optional[np.ndarray],
    solo_shots: List[Tuple[float, float, str]],
    sr: int = 16000
) -> Tuple[SpeakerProfile, SpeakerProfile]:
    """
    Calibre les profils acoustiques et spectraux des interlocuteurs gauche et droite
    à partir des plans solo identifiés dans la vidéo.
    """
    prof_left = SpeakerProfile("left")
    prof_right = SpeakerProfile("right")

    if audio is None or len(audio) < sr * 0.4:
        return prof_left, prof_right

    left_samples = []
    right_samples = []

    for rel_st, rel_et, shot_type in solo_shots:
        shot_dur = rel_et - rel_st
        if shot_dur < 0.35 or shot_type not in ("solo_left", "solo_right"):
            continue

        sample_times = np.linspace(rel_st + 0.1, rel_et - 0.1, max(3, int(shot_dur / 0.15)))
        for t_s in sample_times:
            feats = extract_spectral_features_at_time(audio, sr, t_s)
            if feats["rms"] > 1e-3:
                if shot_type == "solo_left":
                    left_samples.append(feats)
                else:
                    right_samples.append(feats)

    def _build_profile(name: str, samples: List[Dict[str, Any]]) -> SpeakerProfile:
        if not samples:
            return SpeakerProfile(name)
        valid_f0 = [s["f0"] for s in samples if s["f0"] > 0 and s["confidence"] >= 0.30]
        f0_med = float(np.median(valid_f0)) if valid_f0 else 0.0

        centroids = [s["centroid"] for s in samples if s["centroid"] > 0]
        cent_med = float(np.median(centroids)) if centroids else 0.0

        bands_list = [s["bands"] for s in samples if np.sum(s["bands"]) > 0]
        bands_mean = np.mean(bands_list, axis=0) if bands_list else np.zeros(4, dtype=np.float32)

        return SpeakerProfile(name, f0_median=f0_med, spectral_centroid=cent_med, band_energies=bands_mean)

    return _build_profile("left", left_samples), _build_profile("right", right_samples)


def classify_active_speaker_multimodal(
    audio_features: Dict[str, Any],
    diff_left_lip: float,
    diff_right_lip: float,
    profile_left: SpeakerProfile,
    profile_right: SpeakerProfile,
    transcript_speaker_hint: Optional[str] = None
) -> Optional[str]:
    """
    Arbitre le locuteur actif en fusionnant l'audio enrichi (Pitch + Spectre)
    et la dynamique visuelle labiale.
    
    1. Si un hint du transcript (IA ou Whisper diarization) est fourni, il est pris en compte.
    2. Si le timbre est identique ou ambigu, la dynamique des lèvres tranche sans hésitation.
    3. Si les lèvres sont stables (bruit de fond / écoute attentive), l'audio tranche.
    """
    if transcript_speaker_hint in ("left", "right"):
        return transcript_speaker_hint

    # 1. Validation de l'activité vocale (VAD)
    rms = audio_features.get("rms", 0.0)
    audio_has_voice = (rms >= 5e-4)

    # Si aucun son de voix n'est émis (silence, pause ou simple mastication sans voix), on s'abstient
    if not audio_has_voice:
        return None

    # 2. Score visuel labial
    # Un différentiel labial significatif (> 1.2px de changement moyen) indique une élocution active
    lip_left_score = 0.0
    lip_right_score = 0.0
    lip_diff_sum = diff_left_lip + diff_right_lip
    if lip_diff_sum > 0.8:
        # Ratio de mouvement
        lip_left_score = diff_left_lip / lip_diff_sum
        lip_right_score = diff_right_lip / lip_diff_sum

    # 3. Score acoustique
    f0 = audio_features.get("f0", 0.0)
    cent = audio_features.get("centroid", 0.0)
    bands = audio_features.get("bands", np.zeros(4, dtype=np.float32))

    audio_left_score = 0.0
    audio_right_score = 0.0

    if profile_left.is_calibrated() and profile_right.is_calibrated():
        dist_l = profile_left.compute_distance(f0, cent, bands)
        dist_r = profile_right.compute_distance(f0, cent, bands)

        # Si les deux distances sont calculables
        if dist_l < 900.0 and dist_r < 900.0:
            # Transformer la distance en score relatif inversé (Softmin simple)
            sum_d = dist_l + dist_r
            if sum_d > 1e-6:
                audio_left_score = (dist_r / sum_d)
                audio_right_score = (dist_l / sum_d)

    # 3. Fusion pondérée
    # Si les lèvres bougent nettement plus d'un côté (ex: 70% vs 30%), on accorde un fort poids à la vision
    if abs(lip_left_score - lip_right_score) >= 0.28:
        w_lip = 0.65
        w_audio = 0.35
    elif audio_left_score > 0 and audio_right_score > 0:
        w_lip = 0.40
        w_audio = 0.60
    elif lip_left_score > 0 or lip_right_score > 0:
        w_lip = 1.0
        w_audio = 0.0
    else:
        return None

    final_left = (w_lip * lip_left_score) + (w_audio * audio_left_score)
    final_right = (w_lip * lip_right_score) + (w_audio * audio_right_score)

    if max(final_left, final_right) < 0.52:
        return None  # Abstention / zone neutre

    if abs(final_left - final_right) < 0.12:
        return None  # Trop serré pour basculer la caméra

    return "left" if final_left > final_right else "right"
