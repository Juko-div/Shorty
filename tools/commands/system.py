"""
Commandes système et utilitaires (info, clean, list, formats, templates).
Supporte les retours structurés JSON pour les Agents IA.
"""

import os
import sys
import glob
import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Dict, Any

from config import (
    MODELS_DIR,
    VERSION,
    DEFAULT_INPUT_DIR,
    DEFAULT_EXPERIMENTS_INPUT_DIR,
    DEFAULT_OUTPUT_DIR,
    SUBTITLE_TEMPLATES,
)
from tools.ffmpeg import (
    get_ffmpeg_exe,
    get_optimal_encoder,
    test_encoder_support,
    get_video_metadata,
)
from tools.engine import caption_styles
from tools.cleanup import cleanup_temp_files
from tools.source_files import iter_local_videos
from tools.layout_specs import get_all_formats

LOCAL_MODELS = {
    "face_detection_yunet_2023mar.onnx": "trouver les visages",
    "speaking_lr_asd.onnx": "savoir qui parle",
    "face_recognition_sface_2021dec.onnx": "montrer d'abord certaines personnes (facultatif)",
    "selfie_segmentation.onnx": "séparer la personne du fond",
    "modnet.onnx": "contours fins de l'intro flash",
    "podcast/segmentation.onnx": "séparer les voix d'une transcription locale",
    "podcast/campplus.onnx": "reconnaître une voix dans une transcription locale",
}


def cmd_info(args):
    """Diagnostic système et accélérateurs matériels."""
    ffmpeg_exe = None
    try:
        ffmpeg_exe = get_ffmpeg_exe()
    except Exception as e:
        ffmpeg_exe = f"ERROR: {e}"

    qsv_ok = test_encoder_support("h264_qsv")
    nvenc_ok = test_encoder_support("h264_nvenc")
    vt_ok = test_encoder_support("h264_videotoolbox")
    enc_name, enc_opts = get_optimal_encoder("auto")

    models_status = {file: {"present": (MODELS_DIR / file).is_file(), "use": use} for file, use in LOCAL_MODELS.items()}

    if getattr(args, "json", False):
        info_data = {
            "version": VERSION,
            "python_version": sys.version.split()[0],
            "ffmpeg_path": ffmpeg_exe,
            "hardware_acceleration": {
                "intel_quicksync": qsv_ok,
                "nvidia_nvenc": nvenc_ok,
                "apple_videotoolbox": vt_ok,
            },
            "active_encoder": enc_name,
            "encoder_options": enc_opts,
            "local_ai_models": models_status,
        }
        print(json.dumps(info_data, indent=2, ensure_ascii=False))
        return

    print("\n" + "=" * 56)
    print(f"ℹ️  SHORTY AI v{VERSION} - DIAGNOSTIC SYSTÈME")
    print("=" * 56)
    print(f"Python          : {sys.version.split()[0]}")
    print(f"FFmpeg          : {ffmpeg_exe}")
    print(f"Intel QuickSync : {'✅ DISPONIBLE' if qsv_ok else '❌ Non supporté'}")
    print(f"Nvidia NVENC    : {'✅ DISPONIBLE' if nvenc_ok else '❌ Non supporté'}")
    print(f"Apple VT        : {'✅ DISPONIBLE' if vt_ok else '❌ Non supporté'}")
    print(f"Encodeur actif  : 🚀 {enc_name} ({' '.join(enc_opts)})")
    print("-" * 56)
    print("Modèles locaux :")
    for file, model in models_status.items():
        print(f"  {'présent' if model['present'] else 'ABSENT '} {file} : {model['use']}")
    print("=" * 56 + "\n")


def cmd_clean(args):
    """Nettoie les fichiers temporaires du dossier temp/."""
    cnt, bytes_cleared = cleanup_temp_files(
        current_video_stem=getattr(args, "video", None),
        force_all=getattr(args, "all", False),
        keep_transcripts=not getattr(args, "all", False),
        verbose=not getattr(args, "json", False)
    )
    if getattr(args, "json", False):
        print(json.dumps({
            "status": "success",
            "deleted_files_count": cnt,
            "bytes_cleared": bytes_cleared
        }, indent=2, ensure_ascii=False))
        return
    if cnt == 0:
        print("[Shorty Cleaner] ✅ Le dossier temp/ est déjà propre !")


def cmd_list(args):
    """Liste les fichiers d'entrée et les shorts générés."""
    inputs_list = []
    for root in (DEFAULT_INPUT_DIR, DEFAULT_EXPERIMENTS_INPUT_DIR):
        for path in iter_local_videos(root):
            stat = path.stat()
            item = {
                "filename": path.name,
                "path": str(path.resolve()),
                "location": root.as_posix(),
                "size_bytes": stat.st_size,
                "modified_at": datetime.fromtimestamp(stat.st_mtime, timezone.utc).isoformat(),
            }
            try:
                meta = get_video_metadata(path)
                item.update(resolution=[meta["width"], meta["height"]], duration=meta["duration"])
            except Exception as exc:
                item["metadata_error"] = str(exc)
            inputs_list.append(item)
    inputs_list.sort(key=lambda item: (item["modified_at"], item["path"]), reverse=True)

    subfolders = [d for d in glob.glob(str(DEFAULT_OUTPUT_DIR / "*")) if os.path.isdir(d)]
    direct_files = glob.glob(str(DEFAULT_OUTPUT_DIR / "*.mp4"))
    outputs_list = []
    for folder in subfolders:
        folder_p = Path(folder)
        files = list(folder_p.glob("*.mp4"))
        outputs_list.append({
            "campaign": folder_p.name,
            "clips_count": len(files),
            "files": [f.name for f in files]
        })
    for f in direct_files:
        p = Path(f)
        outputs_list.append({"file": p.name, "size_bytes": p.stat().st_size})

    if getattr(args, "json", False):
        print(json.dumps({"inputs": inputs_list, "outputs": outputs_list}, indent=2, ensure_ascii=False))
        return

    print("\n--- 📁 VIDÉOS BRUTES (input/ et experiments/inputs/) ---")
    if not inputs_list:
        print("  (Aucune vidéo source locale)")
    else:
        for item in inputs_list:
            res = item.get("resolution")
            dur = item.get("duration")
            if res and dur:
                print(f"  • {item['path']} ({res[0]}x{res[1]} - {dur:.1f}s)")
            else:
                print(f"  • {item['path']}")

    print("\n--- 🎬 SHORTS GÉNÉRÉS (output/) ---")
    if not outputs_list:
        print("  (Aucun short pour le moment)")
    else:
        for out in outputs_list:
            if "campaign" in out:
                print(f"  📂 {out['campaign']}/ ({out['clips_count']} shorts)")
                for fn in out["files"]:
                    print(f"     • {fn}")
            else:
                mb = out.get("size_bytes", 0) / (1024 * 1024)
                print(f"  • {out['file']} ({mb:.1f} Mo)")
    print()


def effects_catalogue(name=None):
    """Catalogue du moteur, complété par les styles de sous-titres. Un nom limite la liste à cet effet."""
    from tools.clip_files import TEMPLATES
    from tools.engine.capabilities import known, node
    from tools.engine.catalogue import catalogue

    found = catalogue()
    if name:
        if name not in known():
            node(name)  # Refus habituel, avec les noms permis.
        found = {"effects": [item for item in found["effects"] if item["type"] == name], "times": found["times"]}
    for item in found["effects"]:
        if item["type"] == "captions.written":
            item["settings"]["template"]["choices"] = TEMPLATES
    return found


def sounds_catalogue(search=None):
    """Sons utilisables par l'effet audio.sfx. Une recherche porte sur le nom et l'usage."""
    from tools.engine.library import sounds

    words = (search or "").lower().split()
    found = [
        {"sound": name, "use": item["use"], "duration": item["duration"], "before": item["hit"]}
        for name, item in sounds().items() if all(word in f"{name} {item['use']}".lower() for word in words)]
    hint = {} if found else {"hint": "No match. Try one English word, such as click, bell, woosh, camera, joke, or no search to see all."}
    return {"use": "audio.sfx", "sounds": found, **hint}


def cmd_sounds(args):
    """Liste les sons à poser sur un mot."""
    found = sounds_catalogue(args.search)
    if args.json:
        print(json.dumps(found, ensure_ascii=False))
        return
    for item in found["sounds"]:
        print(f"{item['sound']:34} {item['duration']:5.2f} s   {item['use']}")
    print(found.get("hint") or f"{len(found['sounds'])} son(s)")


def cmd_effects(args):
    """Liste les effets d'un montage, leurs réglages et les valeurs permises."""
    from tools.engine.errors import EngineError

    try:
        found = effects_catalogue(args.name)
    except EngineError as error:
        print(json.dumps({"error": error.to_dict()}, ensure_ascii=False, indent=2) if args.json else f"❌ {error}")
        sys.exit(2)
    if args.json:
        print(json.dumps(found, ensure_ascii=False, indent=2))
        return
    for item in found["effects"]:
        print(f"\n{item['type']}\n   {item['description'].splitlines()[0]}")
        for key, setting in item["settings"].items():
            value = "obligatoire" if setting.get("required") else f"défaut : {json.dumps(setting['default'], ensure_ascii=False)}"
            choices = f", {' | '.join(setting['choices'])}" if "choices" in setting else ""
            print(f"   • {key} ({setting['type']}{choices}) {value}")
            limits = [f"{name} {setting[key]}" for key, name in (("min", "au moins"), ("max", "au plus")) if key in setting]
            if args.name and (limits or "help" in setting):
                print(f"       {' '.join(filter(None, [setting.get('help'), ', '.join(limits)]))}")


def cmd_formats(args):
    """Consulte les formats de cadrage vidéo et leurs invariants techniques."""
    formats = get_all_formats()
    if getattr(args, "json", False):
        print(json.dumps(formats, indent=2, ensure_ascii=False))
        return

    print("\n" + "=" * 60)
    print("📐 SHORTY AI - FORMATS DE CADRAGE & INVARIANTS TECHNIQUES")
    print("=" * 60)
    for fid, fspec in formats.items():
        aliases = ", ".join(fspec.get("aliases", []))
        print(f"\n🎥 Format ID : {fid} (alias: {aliases})")
        print(f"   Nom        : {fspec.get('name')}")
        print(f"   Description: {fspec.get('description')}")
        rules = fspec.get("invariants", [])
        if rules:
            print("   Règles strictes :")
            for r in rules:
                print(f"     • {r}")
    print("=" * 60 + "\n")


def cmd_templates(args):
    """Affiche les templates de sous-titres disponibles."""
    if getattr(args, "json", False):
        animated = {name: {"description": caption_styles.description(name), "style_mode": "animated"} for name in caption_styles.names()}
        print(json.dumps({**SUBTITLE_TEMPLATES, **animated}, indent=2, ensure_ascii=False))
        return

    print("\n" + "=" * 50)
    print("🎨 SHORTY AI - TEMPLATES DE SOUS-TITRES DISPONIBLES")
    print("=" * 50)
    for key, val in SUBTITLE_TEMPLATES.items():
        name = val.get("name", key)
        font = val.get("font_name", "Arial")
        size = val.get("font_size", 14)
        style = val.get("style_mode", "standard")
        print(f"• {key:<16} : {name:<26} (Police: {font}, Taille: {size}, Mode: {style})")
    for name in caption_styles.names():
        print(f"• {name:<16} : {caption_styles.description(name)}")
    print("=" * 50)
    print("Utilisation : python shorty.py render VIDEO -s START -e END --sub-template <nom>\n")
