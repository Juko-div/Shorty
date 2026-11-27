"""
Module de transcription audio haute performance pour Shorty AI.
Utilise faster-whisper (moteur CTranslate2 int8) pour une transcription
locale rapide, économique en RAM, avec timestamps mot-à-mot et mise en cache automatique.
Prend en charge le décodage direct en mémoire RAM (Zero-Disk I/O) pour une vitesse maximale.
"""

import os
import sys
import json
import subprocess
import urllib.request
import urllib.error
from pathlib import Path
from typing import Dict, Any, Optional, Union

if sys.platform == "win32":
    try:
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
        sys.stderr.reconfigure(encoding="utf-8", errors="replace")
    except Exception:
        pass

from tools.ffmpeg import run_ffmpeg, get_ffmpeg_exe
from config import DEFAULT_TEMP_DIR, DEFAULT_WHISPER_MODEL, DEFAULT_WHISPER_BEAM_SIZE, DEFAULT_GEMINI_MODEL

def extract_audio_waveform(video_path: str | Path) -> Any:
    """
    Extrait la piste audio d'une vidéo directement en mémoire vive (RAM)
    sous forme d'un tableau NumPy float32 normalisé [-1.0, 1.0] à 16 kHz Mono.
    Élimine 100% des I/O disque (zéro fichier WAV écrit sur le SSD).
    """
    import numpy as np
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


def get_gemini_api_key() -> Optional[str]:
    """Récupère la clé API Gemini depuis l'environnement ou le fichier .env."""
    key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
    if key and len(key.strip()) > 10:
        return key.strip()

    env_file = Path(".env")
    if env_file.exists():
        try:
            with open(env_file, "r", encoding="utf-8") as f:
                for line in f:
                    line = line.strip()
                    if line.startswith("GEMINI_API_KEY="):
                        val = line.split("=", 1)[1].strip().strip('"\'')
                        if val:
                            return val
                    if line.startswith("GOOGLE_API_KEY="):
                        val = line.split("=", 1)[1].strip().strip('"\'')
                        if val:
                            return val
        except Exception:
            pass
    return None


def refine_transcript_with_gemini(
    transcript_data: Dict[str, Any],
    api_key: Optional[str] = None,
    model_name: str = DEFAULT_GEMINI_MODEL,
    batch_size: int = 25
) -> Dict[str, Any]:
    """
    Supervision sémantique Gemini Flash (Chantier Transcription Hybride).
    Relit les segments transcrits par Whisper pour rectifier les mots déformés par
    des accents, de l'argot, du bruit ou des mots avalés, tout en préservant
    STRICTEMENT les horodatages (start, end) originaux de chaque mot.
    """
    key = api_key or get_gemini_api_key()
    if not key:
        return transcript_data

    segments = transcript_data.get("segments", [])
    if not segments:
        return transcript_data

    print(f"\n[Shorty Gemini Refiner] 🤖 Supervision sémantique active via {model_name}...")
    url = f"https://generativelanguage.googleapis.com/v1beta/models/{model_name}:generateContent?key={key}"

    total_corrections = 0
    succeeded_batches = 0
    failed_batches = 0
    last_error = None
    # Traitement par blocs de segments pour optimiser la latence réseau
    for b_start in range(0, len(segments), batch_size):
        b_segments = segments[b_start : b_start + batch_size]

        block_items = []
        for s_idx, seg in enumerate(b_segments):
            words = seg.get("words", [])
            if not words:
                continue
            word_tokens = [w.get("word", "") for w in words]
            block_items.append({
                "seg_idx": b_start + s_idx,
                "tokens": word_tokens
            })

        if not block_items:
            continue

        prompt_text = (
            "You are an expert subtitle transcription auditor and phonetic corrector.\n"
            "Below is a list of segments, each containing an ordered list of transcribed words from an audio recording.\n"
            "Some words may be phonetically distorted, misspelled, slang terms, names, or food items misheard due to accents.\n"
            "TASK: Correct misspelled or misheard words using context, slang knowledge, and natural speech flow.\n\n"
            "CRITICAL INVARIANTS:\n"
            "1. For each segment, you MUST return a list of EXACTLY the same number of words as the input segment.\n"
            "2. NEVER add, remove, merge, or split words. Each output word corresponds 1:1 to the input index.\n"
            "3. Preserve all attached punctuation (commas, periods, question marks).\n"
            "4. Return strict JSON format: {\"segments\": [{\"seg_idx\": int, \"words\": [\"word1\", \"word2\", ...]}]}\n\n"
            f"INPUT SEGMENTS:\n{json.dumps(block_items, ensure_ascii=False)}"
        )

        payload = {
            "contents": [{"parts": [{"text": prompt_text}]}],
            "generationConfig": {"responseMimeType": "application/json"}
        }

        try:
            req = urllib.request.Request(
                url,
                data=json.dumps(payload).encode("utf-8"),
                headers={"Content-Type": "application/json"},
                method="POST"
            )
            with urllib.request.urlopen(req, timeout=30) as resp:
                resp_json = json.loads(resp.read().decode("utf-8"))
                out_text = resp_json["candidates"][0]["content"]["parts"][0]["text"]
                out_data = json.loads(out_text)
                succeeded_batches += 1

                for s_res in out_data.get("segments", []):
                    target_idx = s_res.get("seg_idx")
                    corr_words = s_res.get("words", [])
                    if target_idx is not None and 0 <= target_idx < len(segments):
                        seg = segments[target_idx]
                        orig_words = seg.get("words", [])
                        if len(corr_words) == len(orig_words):
                            for i in range(len(orig_words)):
                                if orig_words[i]["word"] != corr_words[i]:
                                    orig_words[i]["word"] = corr_words[i]
                                    total_corrections += 1
                            seg["text"] = " ".join(corr_words)
        except Exception as err:
            failed_batches += 1
            last_error = str(err)
            # Arrêt rapide sur erreur critique de modèle / authentification pour éviter N timeouts
            if any(code in last_error for code in ("404", "401", "403", "API_KEY_INVALID")):
                print(f"[Shorty Gemini Refiner] ⚠️ API Gemini indisponible ({last_error}). Supervision ignorée, transcript Whisper conservé.")
                break

    if succeeded_batches == 0 and failed_batches > 0:
        print(f"[Shorty Gemini Refiner] ⚠️ Aucun bloc audité ({failed_batches} échec(s) : {last_error}). Transcript Whisper conservé tel quel.")
    elif total_corrections > 0:
        warn_suffix = f" ({failed_batches} bloc(s) ignoré(s))" if failed_batches > 0 else ""
        print(f"[Shorty Gemini Refiner] ✨ {total_corrections} mots corrigés par {model_name}{warn_suffix} (timestamps 100% préservés) !")
    else:
        warn_suffix = f" ({failed_batches} bloc(s) ignoré(s))" if failed_batches > 0 else ""
        print(f"[Shorty Gemini Refiner] ✅ Transcript audité par {model_name}{warn_suffix} : aucune correction requise.")

    return transcript_data


def parse_youtube_json3(
    json3_path: Union[str, Path],
    duration: Optional[float] = None,
    language: Optional[str] = None
) -> Dict[str, Any]:
    """
    Parse le format de sous-titres YouTube json3 en dictionnaire de transcription
    compatible à 100% avec le format Shorty AI (mot-à-mot et segments).
    Zéro calcul CPU, instantané et gratuit.
    """
    with open(json3_path, "r", encoding="utf-8") as f:
        data = json.load(f)

    events = data.get("events", [])
    segments = []
    all_words = []
    seg_id = 0

    for ev in events:
        t_start_ms = ev.get("tStartMs", 0)
        d_dur_ms = ev.get("dDurationMs", 0)
        seg_start = t_start_ms / 1000.0
        seg_end = (t_start_ms + d_dur_ms) / 1000.0

        ev_words = []
        full_text_parts = []
        raw_segs = ev.get("segs", [])

        for s in raw_segs:
            text = s.get("utf8", "")
            if not text:
                continue
            full_text_parts.append(text)
            clean_text = text.strip()
            if not clean_text or clean_text == "\n":
                continue

            offset_ms = s.get("tOffsetMs", 0)
            w_start = (t_start_ms + offset_ms) / 1000.0
            ev_words.append({
                "word": clean_text,
                "start": round(w_start, 3),
                "end": round(w_start + 0.35, 3),
                "probability": 1.0
            })

        seg_text = "".join(full_text_parts).strip()
        if not seg_text or not ev_words:
            continue

        for i in range(len(ev_words) - 1):
            next_start = ev_words[i + 1]["start"]
            if next_start > ev_words[i]["start"]:
                ev_words[i]["end"] = min(ev_words[i]["start"] + 1.2, next_start)
        if ev_words:
            ev_words[-1]["end"] = max(ev_words[-1]["start"] + 0.2, min(seg_end, ev_words[-1]["start"] + 0.8))

        segments.append({
            "id": seg_id,
            "start": round(seg_start, 3),
            "end": round(seg_end, 3),
            "text": seg_text,
            "words": ev_words
        })
        all_words.extend(ev_words)
        seg_id += 1

    for i in range(len(all_words) - 1):
        if all_words[i]["end"] <= all_words[i]["start"]:
            all_words[i]["end"] = all_words[i + 1]["start"]

    max_dur = duration if duration else (segments[-1]["end"] if segments else 0.0)

    # Inférence légère de la langue depuis le nom de fichier (ex: video.fr.json3) si non fournie
    resolved_lang = language
    if not resolved_lang:
        stem_parts = Path(json3_path).name.split(".")
        if len(stem_parts) >= 3 and 2 <= len(stem_parts[-2]) <= 5:
            cand_lang = stem_parts[-2].lower().split("-")[0]
            if cand_lang.isalpha():
                resolved_lang = cand_lang
    resolved_lang = resolved_lang or "en"

    return {
        "language": resolved_lang,
        "language_probability": 1.0,
        "duration": round(max_dur, 2),
        "source": "youtube_captions",
        "segments": segments,
        "words": all_words
    }


def transcribe_audio(
    audio_source: Union[str, Path, Any],
    model_size: str = DEFAULT_WHISPER_MODEL,
    language: Optional[str] = None,
    output_json_path: Optional[str | Path] = None,
    beam_size: int = DEFAULT_WHISPER_BEAM_SIZE,
    initial_prompt: Optional[str] = None,
    gemini_refine: bool = False
) -> Dict[str, Any]:
    """
    Transcrit un fichier audio ou un tableau NumPy en mémoire avec faster-whisper.
    Génère les horodatages précis au niveau de chaque mot pour le karaoké et le découpage propre.
    """
    from faster_whisper import WhisperModel

    if not isinstance(audio_source, (str, Path)):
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
        "vad_parameters": dict(min_silence_duration_ms=400, speech_pad_ms=300)
    }
    if language:
        transcribe_kwargs["language"] = language
    if initial_prompt:
        transcribe_kwargs["initial_prompt"] = initial_prompt

    try:
        segments_raw, info = model.transcribe(audio_input, **transcribe_kwargs)
    except Exception as mem_err:
        if "MemoryError" in type(mem_err).__name__ or "allocate" in str(mem_err).lower():
            print(f"[Shorty Transcriber] ⚠️ Mémoire saturée avec {model_size} ({mem_err}), repli sécurisé sur 'small.en'...")
            fallback_model = "small.en" if (language == "en" or not language) else "small"
            model = WhisperModel(fallback_model, device=device, compute_type=compute_type, cpu_threads=threads)
            segments_raw, info = model.transcribe(audio_input, **transcribe_kwargs)
        else:
            raise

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

    # 4. Supervision et raffinement sémantique Gemini Flash (Chantier Transcription)
    if gemini_refine:
        transcript_data = refine_transcript_with_gemini(transcript_data)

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
    initial_prompt: Optional[str] = None,
    gemini_refine: bool = False,
    use_youtube_subs: bool = False
) -> Dict[str, Any]:
    """
    Pipeline complet haute performance : Vidéo -> Décodage Audio RAM -> Transcription Whisper -> Supervision Gemini -> JSON.
    Élimine les fichiers WAV intermédiaires sur le disque avec repli automatique si nécessaire.
    Gère la mise en cache pour ne pas recalculer inutilement.
    Les sous-titres YouTube .json3 ne court-circuitent plus Whisper par défaut (opt-in via use_youtube_subs=True)
    afin de garantir une ponctuation fiable et des timestamps mot-à-mot précis.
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

    # 2. Optionnel (opt-in) : Sous-titres natifs YouTube (json3)
    if use_youtube_subs:
        yt_candidates = (
            list(v_path.parent.glob(f"{v_path.stem}*.json3")) +
            list(DEFAULT_TEMP_DIR.glob(f"{v_path.stem}*.json3"))
        )
        if yt_candidates:
            cand = yt_candidates[0]
            try:
                from tools.ffmpeg import get_video_metadata
                v_meta = get_video_metadata(str(v_path))
                parsed = parse_youtube_json3(cand, duration=v_meta.get("duration"), language=language)
                max_w_end = max((w.get("end", 0.0) for w in parsed.get("words", [])), default=0.0)
                v_dur = float(v_meta.get("duration") or 0.0)
                if v_dur <= 0 or abs(max_w_end - v_dur) <= max(15.0, v_dur * 0.15):
                    print(f"[Shorty Transcriber] 🎯 Mode YouTube JSON3 activé ({cand.name})...")
                    if gemini_refine:
                        parsed = refine_transcript_with_gemini(parsed)
                    with open(target_json, "w", encoding="utf-8") as f:
                        json.dump(parsed, f, ensure_ascii=False, indent=2)
                    print(f"[Shorty Transcriber] ⚡ Transcription JSON3 finalisée ({len(parsed['words'])} mots) dans {target_json.name} !")
                    return parsed
            except Exception as e:
                print(f"[Shorty Transcriber] ⚠️ Erreur conversion sous-titres YouTube : {e}")

    # 3. Priorité 2 & 3 : Décodage audio et transcription Whisper local / API
    try:
        audio_waveform = extract_audio_waveform(v_path)
        return transcribe_audio(
            audio_waveform,
            model_size=model_size,
            language=language,
            output_json_path=target_json,
            beam_size=beam_size,
            initial_prompt=initial_prompt,
            gemini_refine=gemini_refine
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
            initial_prompt=initial_prompt,
            gemini_refine=gemini_refine
        )
