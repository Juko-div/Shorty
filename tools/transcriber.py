"""
Module de transcription audio haute performance pour Shorty AI.
Utilise faster-whisper (moteur CTranslate2 int8) pour une transcription
locale rapide, économique en RAM, avec timestamps mot-à-mot et mise en cache automatique.
Prend en charge le décodage direct en mémoire RAM (Zero-Disk I/O) pour une vitesse maximale.
"""

import os
import json
import subprocess
from pathlib import Path
from typing import Dict, Any, Optional, Union
import numpy as np

from tools.ffmpeg import run_ffmpeg, get_ffmpeg_exe
from config import DEFAULT_TEMP_DIR, DEFAULT_WHISPER_MODEL, DEFAULT_WHISPER_BEAM_SIZE

def extract_audio_waveform(video_path: str | Path) -> np.ndarray:
    """
    Extrait la piste audio d'une vidéo directement en mémoire vive (RAM)
    sous forme d'un tableau NumPy float32 normalisé [-1.0, 1.0] à 16 kHz Mono.
    Élimine 100% des I/O disque (zéro fichier WAV écrit sur le SSD).
    """
    v_path = Path(video_path)
    if not v_path.exists():
        raise FileNotFoundError(f"Vidéo introuvable : {v_path}")

    ffmpeg_exe = get_ffmpeg_exe()
    cmd = [
        ffmpeg_exe,
        "-y",
        "-v", "error",
        "-i", str(v_path.resolve()),
        "-vn",
        "-f", "s16le",
        "-ar", "16000",
        "-ac", "1",
        "-"
    ]

    print(f"[Shorty Transcriber] ⚡ Décodage audio direct en mémoire (16kHz Mono) : {v_path.name} ...")
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
    raw_bytes, stderr = proc.communicate()

    if proc.returncode != 0:
        err_msg = stderr.decode("utf-8", errors="replace").strip()
        raise RuntimeError(f"Échec du décodage audio en mémoire pour {v_path.name} : {err_msg}")

    # Conversion PCM 16-bit signé -> float32 normalisé pour Whisper
    audio_array = np.frombuffer(raw_bytes, dtype=np.int16).astype(np.float32) / 32768.0
    return audio_array

def extract_audio(video_path: str | Path, output_wav_path: Optional[str | Path] = None) -> str:
    """
    Extrait la piste audio d'une vidéo en fichier WAV 16kHz Mono (standard Whisper).
    Réutilise le fichier s'il a déjà été extrait pour économiser les I/O disque.
    """
    v_path = Path(video_path)
    if not v_path.exists():
        raise FileNotFoundError(f"Vidéo introuvable : {v_path}")

    if output_wav_path is None:
        out_wav = DEFAULT_TEMP_DIR / f"{v_path.stem}_audio.wav"
    else:
        out_wav = Path(output_wav_path)

    out_wav.parent.mkdir(parents=True, exist_ok=True)

    # Réutilisation du cache si le WAV existe déjà et n'est pas vide
    if out_wav.exists() and out_wav.stat().st_size > 1024:
        return str(out_wav.resolve())

    args = [
        "-y",
        "-i", str(v_path.resolve()),
        "-vn",
        "-acodec", "pcm_s16le",
        "-ar", "16000",
        "-ac", "1",
        str(out_wav.resolve())
    ]

    print(f"[Shorty Transcriber] 🎵 Extraction audio 16kHz Mono : {v_path.name} -> {out_wav.name} ...")
    run_ffmpeg(args)
    return str(out_wav.resolve())

def transcribe_audio(
    audio_source: Union[str, Path, np.ndarray],
    model_size: str = DEFAULT_WHISPER_MODEL,
    language: Optional[str] = None,
    output_json_path: Optional[str | Path] = None,
    beam_size: int = DEFAULT_WHISPER_BEAM_SIZE,
    initial_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Transcrit un fichier audio ou un tableau NumPy en mémoire avec faster-whisper.
    Génère les horodatages précis au niveau de chaque mot pour le karaoké et le découpage propre.
    """
    from faster_whisper import WhisperModel

    if isinstance(audio_source, np.ndarray):
        audio_input = audio_source
        source_name = f"Buffer RAM ({len(audio_source)/16000:.1f}s)"
    else:
        a_path = Path(audio_source)
        if not a_path.exists():
            raise FileNotFoundError(f"Fichier audio introuvable : {a_path}")
        audio_input = str(a_path.resolve())
        source_name = a_path.name

    # Détection automatique de dispositif
    device = "cpu"
    compute_type = "int8"
    try:
        import torch
        if torch.cuda.is_available():
            device = "cuda"
            compute_type = "float16"
    except Exception:
        pass

    print(f"[Shorty Transcriber] 🧠 Modèle Whisper '{model_size}' sur {device.upper()} ({compute_type}, beam={beam_size})...")
    threads = min(8, os.cpu_count() or 4)
    model = WhisperModel(model_size, device=device, compute_type=compute_type, cpu_threads=threads)

    print(f"[Shorty Transcriber] 🎙️ Transcription mot-à-mot en cours : {source_name} ...")
    transcribe_kwargs = {
        "beam_size": beam_size,
        "word_timestamps": True,
        "vad_filter": True,
        "vad_parameters": dict(min_silence_duration_ms=400)
    }
    if language:
        transcribe_kwargs["language"] = language
    if initial_prompt:
        transcribe_kwargs["initial_prompt"] = initial_prompt

    segments_raw, info = model.transcribe(audio_input, **transcribe_kwargs)

    transcript_data = {
        "language": info.language,
        "language_probability": round(info.language_probability, 3),
        "duration": round(info.duration, 2),
        "segments": []
    }

    print(f"[Shorty Transcriber] 🌍 Langue : {info.language} ({info.language_probability:.1%}) | Durée : {info.duration:.1f}s")

    last_pct = -1
    for seg_idx, segment in enumerate(segments_raw):
        if info.duration > 0:
            pct = int((segment.end / info.duration) * 100)
            if pct != last_pct and pct % 10 == 0:
                print(f"  ⏳ Progression: {pct}% ({segment.end:.0f}s / {info.duration:.0f}s)")
                last_pct = pct

        words_list = []
        if segment.words:
            for w in segment.words:
                words_list.append({
                    "word": w.word.strip(),
                    "start": round(w.start, 3),
                    "end": round(w.end, 3),
                    "probability": round(w.probability, 3)
                })

        transcript_data["segments"].append({
            "id": seg_idx,
            "start": round(segment.start, 3),
            "end": round(segment.end, 3),
            "text": segment.text.strip(),
            "words": words_list
        })

    if output_json_path:
        out_json = Path(output_json_path)
        out_json.parent.mkdir(parents=True, exist_ok=True)
        with open(out_json, "w", encoding="utf-8") as f:
            json.dump(transcript_data, f, ensure_ascii=False, indent=2)
        print(f"[Shorty Transcriber] ✅ Sauvegardé dans : {out_json}")

    return transcript_data

def process_video_to_transcript(
    video_path: str | Path,
    model_size: str = DEFAULT_WHISPER_MODEL,
    language: Optional[str] = None,
    output_json: Optional[str | Path] = None,
    force_recompute: bool = False,
    beam_size: int = DEFAULT_WHISPER_BEAM_SIZE,
    initial_prompt: Optional[str] = None
) -> Dict[str, Any]:
    """
    Pipeline complet haute performance : Vidéo -> Décodage Audio RAM -> Transcription Whisper -> JSON.
    Élimine les fichiers WAV intermédiaires sur le disque avec repli automatique si nécessaire.
    Gère la mise en cache pour ne pas recalculer inutilement.
    """
    v_path = Path(video_path)
    if output_json is None:
        target_json = DEFAULT_TEMP_DIR / f"{v_path.stem}_transcript.json"
    else:
        target_json = Path(output_json)

    # 1. Vérification du cache principal (propre à cette vidéo)
    if not force_recompute and target_json.exists() and target_json.stat().st_size > 100:
        try:
            with open(target_json, "r", encoding="utf-8") as f:
                data = json.load(f)
            if "segments" in data and len(data["segments"]) > 0:
                print(f"[Shorty Transcriber] ⚡ Cache trouvé : réutilisation de {target_json.name}")
                return data
        except Exception:
            pass

    # 2. Décodage ultra-rapide direct en mémoire vive (RAM)
    try:
        audio_waveform = extract_audio_waveform(v_path)
        return transcribe_audio(
            audio_waveform,
            model_size=model_size,
            language=language,
            output_json_path=target_json,
            beam_size=beam_size,
            initial_prompt=initial_prompt
        )
    except Exception as e:
        print(f"[Shorty Transcriber] ⚠️ Décodage RAM échoué ({e}), repli sur extraction WAV disque...")
        wav_file = extract_audio(v_path)
        return transcribe_audio(
            wav_file,
            model_size=model_size,
            language=language,
            output_json_path=target_json,
            beam_size=beam_size,
            initial_prompt=initial_prompt
        )
