"""
Utilitaires FFmpeg & PyAV pour Shorty AI.
Gestion de l'accélération matérielle (Intel QuickSync, Nvidia NVENC, etc.),
détection d'exécutable et extraction ultra-rapide des métadonnées vidéo.
"""

import os
import shutil
import subprocess
import threading
from pathlib import Path
from typing import Dict, Any, Tuple, Optional

from tools.engine.graph import SOURCE_AUDIO_FILTER  # noqa: F401  Partagé avec la transcription.

_CACHED_FFMPEG_EXE: Optional[str] = None
_CACHED_ENCODER_INFO: Optional[Tuple[str, list]] = None

def get_ffmpeg_exe() -> str:
    """Trouve l'exécutable FFmpeg le plus approprié."""
    global _CACHED_FFMPEG_EXE
    if _CACHED_FFMPEG_EXE and os.path.exists(_CACHED_FFMPEG_EXE):
        return _CACHED_FFMPEG_EXE

    # 1. imageio_ffmpeg (fourni dans le venv Python)
    try:
        import imageio_ffmpeg
        exe = imageio_ffmpeg.get_ffmpeg_exe()
        if os.path.exists(exe):
            _CACHED_FFMPEG_EXE = exe
            return exe
    except Exception:
        pass

    # 2. FFmpeg installé au niveau du système
    system_ffmpeg = shutil.which("ffmpeg")
    if system_ffmpeg:
        _CACHED_FFMPEG_EXE = system_ffmpeg
        return system_ffmpeg

    raise FileNotFoundError(
        "FFmpeg est introuvable sur le système. Veuillez installer 'imageio-ffmpeg' ou ajouter ffmpeg au PATH."
    )

def test_encoder_support(encoder_name: str) -> bool:
    """Vérifie si un encodeur spécifique fonctionne sur cette machine."""
    try:
        exe = get_ffmpeg_exe()
        cmd = [
            exe,
            "-hide_banner",
            "-loglevel", "error",
            "-f", "lavfi",
            "-i", "nullsrc=s=64x64:d=0.1",
            "-c:v", encoder_name,
            "-f", "null",
            "-"
        ]
        res = subprocess.run(cmd, capture_output=True, text=True, timeout=30)  # Jusqu'à 10 s sur un PC chargé.
        return res.returncode == 0
    except Exception:
        return False

def get_optimal_encoder(preferred: str = "auto") -> Tuple[str, list]:
    """
    Détecte et retourne l'encodeur H.264 le plus performant avec ses options optimales.
    Supporte 'auto', 'qsv' (Intel), 'nvenc' (Nvidia), 'videotoolbox' (Apple), 'cpu' (libx264).
    """
    global _CACHED_ENCODER_INFO
    if preferred == "auto" and _CACHED_ENCODER_INFO is not None:
        return _CACHED_ENCODER_INFO

    pref = preferred.lower()

    if pref in ["qsv", "intel"] or pref == "auto":
        if test_encoder_support("h264_qsv"):
            result = ("h264_qsv", ["-preset", "veryfast", "-global_quality", "22"])
            if pref == "auto":
                _CACHED_ENCODER_INFO = result
            return result

    if pref in ["nvenc", "nvidia"] or pref == "auto":
        if test_encoder_support("h264_nvenc"):
            result = ("h264_nvenc", ["-preset", "p4", "-cq", "22"])
            if pref == "auto":
                _CACHED_ENCODER_INFO = result
            return result

    if pref in ["videotoolbox", "apple"] or pref == "auto":
        if test_encoder_support("h264_videotoolbox"):
            result = ("h264_videotoolbox", ["-q:v", "65"])
            if pref == "auto":
                _CACHED_ENCODER_INFO = result
            return result

    # Fallback standard CPU universel
    result = ("libx264", ["-preset", "veryfast", "-crf", "20"])
    if pref == "auto":
        _CACHED_ENCODER_INFO = result
    return result

def run_ffmpeg(args: list, show_progress: bool = False) -> Tuple[str, str]:
    """Exécute une commande FFmpeg avec gestion robuste des erreurs."""
    ffmpeg_exe = get_ffmpeg_exe()
    full_cmd = [ffmpeg_exe] + [str(a) for a in args]

    process = subprocess.Popen(
        full_cmd,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace"
    )

    stdout, stderr = process.communicate()
    _check(process.returncode, stderr)
    return stdout, stderr


def _check(code: int, stderr: str) -> None:
    if code != 0:
        lines = stderr.strip().splitlines()
        summary = "\n".join(lines[-15:]) if len(lines) > 15 else stderr
        raise RuntimeError(f"Échec de FFmpeg (code {code}) :\n{summary}")


def _run_with_pictures(args: list, pictures) -> None:
    """Envoie des images brutes à FFmpeg pendant qu'il encode."""
    process = subprocess.Popen([get_ffmpeg_exe(), *map(str, args)], stdin=subprocess.PIPE,
                               stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    errors = []
    reader = threading.Thread(target=lambda: errors.append(process.stderr.read()), daemon=True)
    reader.start()
    try:
        for picture in pictures:
            try:
                process.stdin.write(picture)
            except OSError:
                break  # FFmpeg s'est arrêté. Son code et son message disent pourquoi.
        try:
            process.stdin.close()
        except OSError:
            pass
        process.wait()
    finally:
        if process.poll() is None:  # Le dessin d'une image a échoué.
            process.kill()
            process.wait()
        reader.join(timeout=2.0)
        process.stderr.close()
    _check(process.returncode, b"".join(errors).decode("utf-8", errors="replace"))


def encode(before: list, encoder: Tuple[str, list], after: list, *, spare: Optional[list] = None,
           pictures=None, cpu_threads: Optional[int] = None) -> None:
    """
    Seul lancement d'encodage du rendu de production.
    Si l'encodeur matériel échoue, recommence avec libx264 et les réglages de secours.
    `pictures` est appelé à chaque essai et fournit les images brutes de l'entrée standard.
    """
    attempts = [encoder]
    if spare and encoder[0] != "libx264":
        attempts.append(("libx264", spare))
    for name, flags in attempts:
        threads = ["-threads:v", str(cpu_threads)] if cpu_threads and name == "libx264" else []
        args = [*before, "-c:v", name, *flags, *threads, *after]
        try:
            if pictures:
                _run_with_pictures(args, pictures())
            else:
                run_ffmpeg(args)
            return
        except RuntimeError:
            if (name, flags) == attempts[-1]:
                raise
            print(f"[Shorty] Encodeur '{name}' en échec. Nouvel essai avec libx264 (CPU).")


_VIDEO_METADATA_CACHE: Dict[Tuple[str, int, int], Dict[str, Any]] = {}

def get_video_metadata(video_path: str | Path) -> Dict[str, Any]:
    """
    Extrait instantanément les métadonnées vidéo (résolution, durée, fps, rotation).
    Utilise un cache mémoire par (chemin résolu, taille, mtime_ns), puis PyAV (<5ms),
    avec repli sur l'analyse FFmpeg si nécessaire.
    """
    path_str = str(video_path)
    if not os.path.exists(path_str):
        raise FileNotFoundError(f"Fichier vidéo introuvable : {path_str}")

    cache_key = None
    try:
        resolved = str(Path(path_str).resolve())
        st = os.stat(resolved)
        cache_key = (resolved, st.st_size, st.st_mtime_ns)
        if cache_key in _VIDEO_METADATA_CACHE:
            return dict(_VIDEO_METADATA_CACHE[cache_key])
    except OSError:
        pass

    # 1. Tentative PyAV
    try:
        import av
        with av.open(path_str) as container:
            duration = float(container.duration / av.time_base) if container.duration else 0.0
            video_stream = next((s for s in container.streams if s.type == "video"), None)
            audio_stream = next((s for s in container.streams if s.type == "audio"), None)
            has_audio = (audio_stream is not None)
            if video_stream is not None:
                width = int(video_stream.codec_context.width or 1920)
                height = int(video_stream.codec_context.height or 1080)
                fps = float(video_stream.average_rate or 30.0)

                # Gestion de la rotation éventuelle dans les métadonnées (ex: vidéos smartphone)
                rotation = 0
                for side_data in getattr(video_stream, "side_data", []):
                    if hasattr(side_data, "rotation"):
                        rotation = int(side_data.rotation)
                if rotation in (90, 270):
                    width, height = height, width

                meta = {
                    "duration": round(duration, 3),
                    "width": width,
                    "height": height,
                    "fps": round(fps, 2),
                    "rotation": rotation,
                    "aspect_ratio": round(width / height, 3) if height > 0 else 1.778,
                    "has_audio": has_audio
                }
                if cache_key is not None:
                    _VIDEO_METADATA_CACHE[cache_key] = dict(meta)
                return meta
    except Exception:
        pass

    # 2. Repli FFmpeg via subprocess
    ffmpeg_exe = get_ffmpeg_exe()
    cmd = [ffmpeg_exe, "-hide_banner", "-i", path_str]
    process = subprocess.Popen(
        cmd,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        encoding="utf-8",
        errors="replace"
    )
    _, stderr = process.communicate()

    duration = 0.0
    width = 1920
    height = 1080
    fps = 30.0

    for line in stderr.splitlines():
        if "Duration:" in line:
            try:
                parts = line.split("Duration:")[1].split(",")[0].strip().split(":")
                duration = float(parts[0]) * 3600 + float(parts[1]) * 60 + float(parts[2])
            except Exception:
                pass
        if "Video:" in line and "x" in line:
            try:
                for token in line.split(","):
                    token = token.strip()
                    if "fps" in token:
                        try:
                            fps = float(token.split("fps")[0].strip())
                        except Exception:
                            pass
                    if "x" in token and any(c.isdigit() for c in token):
                        dim = token.split(" ")[0].strip()
                        if "x" in dim:
                            w, h = dim.split("x")
                            width = int(w)
                            height = int(h)
            except Exception:
                pass

    meta = {
        "duration": round(duration, 3),
        "width": width,
        "height": height,
        "fps": round(fps, 2),
        "rotation": 0,
        "aspect_ratio": round(width / height, 3) if height > 0 else 1.778,
        "has_audio": ("Audio:" in stderr)
    }
    if cache_key is not None:
        _VIDEO_METADATA_CACHE[cache_key] = dict(meta)
    return meta
