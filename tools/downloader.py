"""
Téléchargeur de vidéos YouTube et web pour Shorty AI.
Utilise yt-dlp avec fusion audio/vidéo optimale et assainissement des noms.
"""

import os
import re
from pathlib import Path
from typing import Optional
import yt_dlp

from tools.ffmpeg import get_ffmpeg_exe

def sanitize_filename(name: str) -> str:
    """Nettoie le nom de fichier pour être compatible tous OS (Windows, Linux, macOS)."""
    cleaned = re.sub(r'[\\/*?:"<>|#%&{}\\<>*?/$!\'":@+`|=]', "", name)
    cleaned = cleaned.replace(" ", "_")
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned[:90].strip("._ ")

def download_youtube_video(url: str, output_dir: str | Path = "input", max_height: int = 1080) -> str:
    """
    Télécharge une vidéo YouTube (ou podcast/interview) en qualité optimale MP4.
    Retourne le chemin absolu du fichier téléchargé.
    """
    out_dir = Path(output_dir)
    out_dir.mkdir(parents=True, exist_ok=True)

    ffmpeg_exe = get_ffmpeg_exe()
    ffmpeg_dir = os.path.dirname(ffmpeg_exe)

    # Assurer que ffmpeg est accessible dans le PATH pour yt-dlp
    if ffmpeg_dir not in os.environ.get("PATH", ""):
        os.environ["PATH"] = ffmpeg_dir + os.pathsep + os.environ.get("PATH", "")

    # Assurer que ffmpeg.exe standard existe dans le dossier de binaires
    ffmpeg_std = os.path.join(ffmpeg_dir, "ffmpeg.exe")
    if not os.path.exists(ffmpeg_std) and os.path.exists(ffmpeg_exe):
        try:
            import shutil
            shutil.copy2(ffmpeg_exe, ffmpeg_std)
        except Exception:
            pass

    print(f"\n[Shorty Downloader] 🔍 Analyse du lien : {url}")

    base_extractor_args = {
        "youtube": {
            "player_client": ["web_embedded", "web", "mweb"]
        }
    }

    extract_opts = {
        "quiet": True,
        "no_warnings": True,
        "extract_flat": False,
        "extractor_args": base_extractor_args,
        "js_runtimes": {"node": {}},
        "remote_components": ["ejs:github"],
        "ffmpeg_location": ffmpeg_dir,
    }

    with yt_dlp.YoutubeDL(extract_opts) as ydl:
        info = ydl.extract_info(url, download=False)
        video_title = info.get("title", "youtube_video")
        duration = info.get("duration", 0)
        uploader = info.get("uploader", "Unknown")

    safe_title = sanitize_filename(video_title)
    if not safe_title:
        safe_title = f"video_{info.get('id', 'yt')}"

    output_template = str(out_dir / f"{safe_title}.%(ext)s")
    final_mp4 = str(out_dir / f"{safe_title}.mp4")

    print(f"[Shorty Downloader] 🎬 Titre : {video_title}")
    print(f"[Shorty Downloader] 👤 Chaîne : {uploader} | Durée : {duration / 60.0:.1f} min ({duration}s)")

    ydl_opts = {
        "format": f"bestvideo[height<={max_height}][ext=mp4]+bestaudio[ext=m4a]/bestvideo[height<={max_height}]+bestaudio/best[height<={max_height}]/best",
        "outtmpl": output_template,
        "merge_output_format": "mp4",
        "ffmpeg_location": ffmpeg_dir,
        "extractor_args": base_extractor_args,
        "js_runtimes": {"node": {}},
        "remote_components": ["ejs:github"],
        "quiet": False,
        "no_warnings": True,
        "prefer_ffmpeg": True,
        "writeautomaticsub": True,
        "writesubtitles": True,
        "subtitleslangs": ["en-orig", "en"],
        "subtitlesformat": "json3",
    }

    print(f"[Shorty Downloader] 📥 Téléchargement en cours...")
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    if os.path.exists(final_mp4):
        file_size_mb = os.path.getsize(final_mp4) / (1024 * 1024)
        print(f"[Shorty Downloader] ✅ Téléchargement terminé : {final_mp4} ({file_size_mb:.1f} Mo)")
        return os.path.abspath(final_mp4)

    # Recherche si l'extension a varié
    candidates = list(out_dir.glob(f"{safe_title}.*"))
    if candidates:
        found = str(candidates[0].resolve())
        print(f"[Shorty Downloader] ✅ Fichier téléchargé : {found}")
        return found

    raise FileNotFoundError(f"Échec de localisation de la vidéo téléchargée pour : {safe_title}")
