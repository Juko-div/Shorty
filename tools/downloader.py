"""
Téléchargeur de vidéos YouTube et web pour Shorty AI.
Utilise yt-dlp avec fusion audio/vidéo optimale et assainissement des noms.
"""

import os
import re
from pathlib import Path

from tools.ffmpeg import get_ffmpeg_exe

def sanitize_filename(name: str) -> str:
    """Nettoie le nom de fichier pour être compatible tous OS (Windows, Linux, macOS)."""
    cleaned = re.sub(r'[\\/*?:"<>|#%&{}\\<>*?/$!\'":@+`|=]', "", name)
    cleaned = cleaned.replace(" ", "_")
    cleaned = re.sub(r"_+", "_", cleaned)
    return cleaned[:90].strip("._ ")

def _refuse_incomplete(video: Path, announced) -> None:
    """A cut connection can leave a shorter file. It is put aside, so that the next try downloads again."""
    from tools.ffmpeg import get_video_metadata

    received = get_video_metadata(video)["duration"]
    if announced and received < announced - max(10, announced * 0.02):
        video.replace(video.with_name(video.name + ".incomplete"))
        raise ValueError(f"Téléchargement incomplet : {received / 60:.1f} min reçues sur {announced / 60:.1f}. Relancer la même commande.")


def download_youtube_video(url: str, output_dir: str | Path = "input", max_height: int = 1080, *, subtitles: bool = True) -> str:
    """
    Télécharge une vidéo YouTube (ou podcast/interview) en qualité optimale MP4.
    Retourne le chemin absolu du fichier téléchargé.
    """
    import yt_dlp  # Slow to load, and only needed here.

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
        "noplaylist": True,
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

    print(f"[Shorty Downloader] 🎬 Titre : {video_title}")
    print(f"[Shorty Downloader] 👤 Chaîne : {uploader} | Durée : {duration / 60.0:.1f} min ({duration}s)")

    ydl_opts = {
        "noplaylist": True,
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
        "skip_unavailable_fragments": False,  # Otherwise yt-dlp skips the missing parts and announces a success.
    }

    print(f"[Shorty Downloader] 📥 Téléchargement en cours...")
    with yt_dlp.YoutubeDL(ydl_opts) as ydl:
        ydl.download([url])

    # yt-dlp peut conserver le conteneur original. Écarter les captions et fichiers partiels.
    for suffix in (".mp4", ".webm", ".mkv", ".mov"):
        candidate = out_dir / f"{safe_title}{suffix}"
        if candidate.is_file() and candidate.stat().st_size > 0:
            _refuse_incomplete(candidate, duration)
            if subtitles:
                available = info.get("automatic_captions") or {}
                original = next((lang for lang in available if lang.endswith("-orig")), None)
                language = info.get("language") or (original.removesuffix("-orig") if original else "en")
                tracks = list(dict.fromkeys(filter(None, (original, language))))
                if not any(p.stat().st_size for track in tracks if (p := out_dir / f"{safe_title}.{track}.json3").is_file()):
                    caption_opts = {**extract_opts, "outtmpl": output_template, "skip_download": True,
                                    "writeautomaticsub": True, "writesubtitles": True,
                                    "subtitleslangs": tracks, "subtitlesformat": "json3", "retries": 0}
                    try:
                        with yt_dlp.YoutubeDL(caption_opts) as ydl:
                            ydl.download([url])
                    except yt_dlp.utils.DownloadError:
                        print("[Shorty Downloader] Pistes facultatives indisponibles. Vidéo conservée.")
            size_mb = candidate.stat().st_size / (1024 * 1024)
            print(f"[Shorty Downloader] ✅ Téléchargement terminé : {candidate} ({size_mb:.1f} Mo)")
            return str(candidate.resolve())

    raise FileNotFoundError(f"Échec de localisation de la vidéo téléchargée pour : {safe_title}")
