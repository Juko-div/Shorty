"""
Contrôle Qualité (QA) automatique post-rendu pour Shorty AI.
Vérifie avant publication :
- Intégrité vidéo (résolution, ratio 9:16, durée conforme aux bornes de campagne)
- Audio (niveau moyen / pics / absence de silence total via FFmpeg volumedetect)
- Frames noires anormales en début/fin de clip (via FFmpeg blackdetect)
- Conformité des légendes/mentions/hashtags de campagne (dont mention en ligne 1)
- Optionnel : génération automatique de planches contact pour inspection visuelle.
"""

import json
import re
import subprocess
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

from tools.campaign import load_campaign_profile
from tools.ffmpeg import get_ffmpeg_exe, get_video_metadata


class _Errors(List[str]):
    """Messages pour les personnes, avec un code stable par message pour les programmes."""

    def __init__(self):
        super().__init__()
        self.codes: List[str] = []

    def add(self, code: str, message: str) -> None:
        self.append(message)
        self.codes.append(code)


def audit_caption_compliance(
    caption: Optional[str],
    campaign_data: Optional[Dict[str, Any]],
) -> Dict[str, List[str]]:
    """
    Vérifie qu'une légende respecte les mentions, hashtags et la règle
    `first_line_mention_mandatory` d'une campagne.
    """
    errors = _Errors()
    warnings: List[str] = []

    if not campaign_data:
        return {"errors": errors, "error_codes": errors.codes, "warnings": warnings}

    if not caption or not caption.strip():
        errors.add("CAPTION_MISSING", "Légende absente alors qu'une campagne est active.")
        return {"errors": errors, "error_codes": errors.codes, "warnings": warnings}

    cap_text = caption.strip()
    cap_lower = cap_text.lower()
    first_line = cap_text.splitlines()[0].strip().lower() if cap_text.splitlines() else ""

    mentions = [m.strip() for m in campaign_data.get("mentions", []) if isinstance(m, str) and m.strip()]
    hashtags = [h.strip() for h in campaign_data.get("hashtags", []) if isinstance(h, str) and h.strip()]

    for mention in mentions:
        if mention.lower() not in cap_lower:
            errors.add("CAPTION_MENTION_MISSING", f"Mention obligatoire manquante dans la légende : {mention}")

    if campaign_data.get("first_line_mention_mandatory") and mentions:
        if not any(m.lower() in first_line for m in mentions):
            errors.add(
                "CAPTION_FIRST_LINE",
                f"La règle 'first_line_mention_mandatory' exige une mention ({', '.join(mentions)}) sur la première ligne."
            )

    missing_tags = [h for h in hashtags if h.lower() not in cap_lower]
    if missing_tags:
        warnings.append(f"Hashtag(s) de campagne absent(s) : {' '.join(missing_tags)}")

    return {"errors": errors, "error_codes": errors.codes, "warnings": warnings}


def probe_audio_and_black_frames(
    video_path: Union[str, Path],
    timeout: int = 45,
) -> Dict[str, Any]:
    """
    Exécute une passe FFmpeg légère (-f null -) combinant volumedetect et blackdetect
    pour détecter les silences anormaux, la saturation ou les écrans noirs.
    """
    result: Dict[str, Any] = {
        "probed": False,
        "mean_volume_db": None,
        "max_volume_db": None,
        "black_segments": [],
        "freeze_starts": [],
        "error": None,
    }

    try:
        ffmpeg_exe = get_ffmpeg_exe()
    except Exception as exc:
        result["error"] = str(exc)
        return result

    cmd = [
        ffmpeg_exe,
        "-hide_banner",
        "-nostats",
        "-xerror",
        "-i", str(video_path),
        "-vf", "blackdetect=d=0.4:pix_th=0.10,freezedetect=n=-60dB:d=2",
        "-af", "volumedetect",
        "-f", "null",
        "-",
    ]
    try:
        proc = subprocess.run(
            cmd,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        stderr = proc.stderr or ""
        if proc.returncode != 0:
            result["error"] = "\n".join(stderr.strip().splitlines()[-5:]) or f"Code FFmpeg {proc.returncode}"
            return result
        result["probed"] = True
        result["freeze_starts"] = [
            float(start) for start in re.findall(r"freeze_start:\s*([\d.]+)", stderr)
        ]

        m_mean = re.search(r"mean_volume:\s*([-\d.]+)\s*dB", stderr)
        m_max = re.search(r"max_volume:\s*([-\d.]+)\s*dB", stderr)
        if m_mean:
            result["mean_volume_db"] = float(m_mean.group(1))
        if m_max:
            result["max_volume_db"] = float(m_max.group(1))

        for m_blk in re.finditer(
            r"black_start:([\d.]+)\s+black_end:([\d.]+)\s+black_duration:([\d.]+)",
            stderr,
        ):
            result["black_segments"].append({
                "start": float(m_blk.group(1)),
                "end": float(m_blk.group(2)),
                "duration": float(m_blk.group(3)),
            })
    except Exception as exc:
        result["error"] = str(exc)

    return result


def audit_export_clip(
    video_path: Union[str, Path],
    campaign_data: Optional[Dict[str, Any]] = None,
    caption: Optional[str] = None,
    check_ffmpeg: bool = True,
    contact_sheet_dir: Optional[Union[str, Path]] = None,
    samples: int = 6,
    expected_mode: Optional[str] = None,
    probe_cache: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Audite un clip vidéo exporté (intégrité, durée, ratio, audio, frames noires, légende).
    """
    vp = Path(video_path)
    errors = _Errors()
    warnings: List[str] = []
    metrics: Dict[str, Any] = {}
    contact_sheet_path: Optional[str] = None

    if not vp.exists():
        return {
            "file": str(vp),
            "name": vp.name,
            "passed": False,
            "errors": [f"Fichier introuvable : {vp}"],
            "error_codes": ["FILE_MISSING"],
            "warnings": [],
            "metrics": {},
            "contact_sheet": None,
        }

    size_bytes = vp.stat().st_size
    metrics["size_bytes"] = size_bytes
    if size_bytes < 1024:
        errors.add("FILE_TOO_SMALL", f"Fichier vidéo anormalement petit ({size_bytes} octets).")

    duration = 0.0
    if check_ffmpeg and size_bytes >= 1024:
        try:
            meta = get_video_metadata(str(vp))
            width = int(meta.get("width", 0))
            height = int(meta.get("height", 0))
            duration = float(meta.get("duration", 0.0))
            ratio = width / max(1, height)
            metrics.update({
                "width": width,
                "height": height,
                "duration": round(duration, 2),
                "aspect_ratio": round(ratio, 3),
                "fps": meta.get("fps"),
            })

            if width == 0 or height == 0:
                errors.add("METADATA_UNREADABLE", "Métadonnées vidéo illisibles (largeur/hauteur = 0).")
            elif expected_mode is not None or campaign_data:
                from tools.layout_specs import resolve_format_id

                mode = resolve_format_id(expected_mode or (campaign_data or {}).get("default_mode") or "full")
                expected_ratio, layout = (1, "1:1") if mode == "square" else (9 / 16, "9:16")
                if abs(ratio - expected_ratio) > 0.02:
                    errors.add("RATIO_MISMATCH", f"Ratio incompatible avec le format {mode} ({width}x{height}, attendu {layout}).")
            elif ratio > 0.70:
                warnings.append(f"Format non vertical détecté ({width}x{height}, ratio={ratio:.2f}).")

            if duration <= 0.5:
                errors.add("DURATION_INVALID", f"Durée vidéo invalide ({duration:.2f}s).")
        except Exception as exc:
            errors.add("METADATA_UNREADABLE", f"Impossible de lire les métadonnées vidéo via FFmpeg : {exc}")

    # Vérification des bornes de campagne
    if campaign_data and duration > 0:
        min_d = campaign_data.get("min_duration")
        max_d = campaign_data.get("max_duration")
        if min_d is not None and duration < float(min_d) - 0.5:
            errors.add("DURATION_TOO_SHORT", f"Durée trop courte ({duration:.1f}s < min campagne {float(min_d):.1f}s).")
        if max_d is not None and duration > float(max_d) + 0.5:
            errors.add("DURATION_TOO_LONG", f"Durée trop longue ({duration:.1f}s > max campagne {float(max_d):.1f}s).")

    # Analyse audio + frames noires
    if check_ffmpeg and size_bytes >= 1024:
        timeout = max(45, int(duration * 3) + 15)
        if probe_cache is None:
            probe = probe_audio_and_black_frames(vp, timeout=timeout)
        else:
            from tools.probe_cache import measure

            try:
                probe = measure(vp, probe_cache, get_ffmpeg_exe(), probe_audio_and_black_frames, timeout)
            except (OSError, RuntimeError):
                probe = probe_audio_and_black_frames(vp, timeout=timeout)
        if probe["probed"]:
            mean_db = probe["mean_volume_db"]
            max_db = probe["max_volume_db"]
            metrics["mean_volume_db"] = mean_db
            metrics["max_volume_db"] = max_db
            metrics["black_segments_count"] = len(probe["black_segments"])
            freeze_starts = probe.get("freeze_starts", [])
            metrics["freeze_segments_count"] = len(freeze_starts)
            for start in freeze_starts:
                warnings.append(f"Image quasi fixe pendant au moins 2 s à partir de {start:.2f} s.")

            if mean_db is None or mean_db < -45.0:
                errors.add("AUDIO_SILENT", f"Piste audio quasi-muette détectée (mean_volume={mean_db} dB).")
            elif mean_db < -28.0:
                warnings.append(f"Volume audio moyen faible ({mean_db:.1f} dB, cible idéale ~ -14 à -18 dB).")
            elif mean_db > -7.0:
                warnings.append(f"Volume audio moyen très élevé ({mean_db:.1f} dB), risque de saturation.")

            for blk in probe["black_segments"]:
                if blk["start"] <= 0.2 and blk["duration"] >= 0.6:
                    warnings.append(f"Écran noir en ouverture ({blk['duration']:.2f}s) — risque de drop de rétention.")
                elif duration > 0 and blk["end"] >= duration - 0.3 and blk["duration"] >= 1.0:
                    warnings.append(f"Écran noir prolongé en fin de clip ({blk['duration']:.2f}s).")
                elif blk["duration"] >= 1.5:
                    warnings.append(f"Écran noir détecté au milieu du clip ({blk['start']:.1f}s -> {blk['end']:.1f}s).")
        else:
            errors.add("PROBE_FAILED", f"Échec du contrôle audio/vidéo FFmpeg : {probe.get('error') or 'cause inconnue'}")

    # Conformité légende
    if campaign_data:
        cap_audit = audit_caption_compliance(caption, campaign_data)
        for code, message in zip(cap_audit["error_codes"], cap_audit["errors"]):
            errors.add(code, message)
        warnings.extend(cap_audit["warnings"])

    # Planche contact optionnelle
    if contact_sheet_dir and size_bytes >= 1024:
        try:
            from tools.inspection import create_contact_sheet
            sheet_dir = Path(contact_sheet_dir)
            sheet_dir.mkdir(parents=True, exist_ok=True)
            sheet_file = sheet_dir / f"{vp.stem}_qa.jpg"
            saved = create_contact_sheet(str(vp), str(sheet_file), samples=samples)
            contact_sheet_path = str(Path(saved).resolve())
        except Exception as exc:
            warnings.append(f"Planche contact non générée : {exc}")

    return {
        "file": str(vp.resolve()),
        "name": vp.name,
        "passed": len(errors) == 0,
        "errors": errors,
        "error_codes": errors.codes,
        "warnings": warnings,
        "metrics": metrics,
        "contact_sheet": contact_sheet_path,
    }


def audit_exports_folder(
    target_path: Union[str, Path],
    campaign_name: Optional[str] = None,
    check_ffmpeg: bool = True,
    generate_sheets: bool = False,
    samples: int = 6,
    *,
    include_names: Optional[set[str]] = None,
    captions_for_qa: Optional[Dict[str, str]] = None,
    expected_mode: Optional[str] = None,
    probe_cache: Optional[Path] = None,
) -> Dict[str, Any]:
    """
    Audite un dossier d'exports complet (tous les .mp4 + POSTS.md + captions_ready_to_post.json)
    ou un fichier .mp4 isolé.
    """
    target = Path(target_path)
    campaign_data = load_campaign_profile(campaign_name) if campaign_name else None

    single_file = target if target.is_file() else None
    if single_file is not None:
        target = target.parent

    if not target.exists() or not target.is_dir():
        raise FileNotFoundError(f"Dossier ou fichier introuvable pour le QA : {target}")

    folder_warnings: List[str] = []
    posts_md = target / "POSTS.md"
    if not posts_md.exists():
        folder_warnings.append("Fichier POSTS.md absent du dossier d'export.")

    captions_map: Dict[str, str] = {}
    cap_candidates = [
        target / ".manifests" / "captions_ready_to_post.json",
        target / "captions_ready_to_post.json",
    ]
    found_cap_file = None
    for cand in cap_candidates:
        if cand.exists():
            found_cap_file = cand
            try:
                raw_caps = json.loads(cand.read_text(encoding="utf-8"))
                if isinstance(raw_caps, list):
                    for item in raw_caps:
                        slug = item.get("slug") or Path(item.get("file", "")).stem
                        if slug:
                            captions_map[slug] = item.get("caption", "")
            except Exception as exc:
                folder_warnings.append(f"Impossible de lire {cand.name} : {exc}")
            break

    if not found_cap_file:
        folder_warnings.append("Fichier captions_ready_to_post.json absent.")

    mp4_files = [single_file] if single_file is not None else sorted(path for path in target.glob("*.mp4") if not path.name.startswith(".") and not path.name.endswith(".part.mp4"))
    if include_names is not None:
        mp4_files = [path for path in mp4_files if path.name in include_names]
    if not mp4_files:
        return {
            "status": "failed",
            "passed": False,
            "target": str((single_file or target).resolve()),
            "campaign": campaign_name,
            "total_clips": 0,
            "failed_clips": 0,
            "warnings_count": len(folder_warnings),
            "folder_warnings": folder_warnings + ["Aucun fichier .mp4 trouvé dans le dossier."],
            "clips": [],
        }

    sheet_dir = (target / ".qa_sheets") if generate_sheets else None
    clip_reports = []
    for mp4 in mp4_files:
        if captions_for_qa is not None:
            cap_text = captions_for_qa.get(mp4.name)
        else:
            cap_text = captions_map.get(mp4.stem) if found_cap_file else None
        report = audit_export_clip(
            video_path=mp4,
            campaign_data=campaign_data,
            caption=cap_text,
            check_ffmpeg=check_ffmpeg,
            contact_sheet_dir=sheet_dir,
            samples=samples,
            expected_mode=expected_mode,
            probe_cache=probe_cache,
        )
        clip_reports.append(report)

    failed_clips = sum(1 for c in clip_reports if not c["passed"])
    warnings_count = len(folder_warnings) + sum(len(c["warnings"]) for c in clip_reports)
    all_passed = failed_clips == 0

    return {
        "status": "passed" if all_passed else "failed",
        "passed": all_passed,
        "target": str((single_file or target).resolve()),
        "campaign": campaign_name,
        "total_clips": len(clip_reports),
        "failed_clips": failed_clips,
        "warnings_count": warnings_count,
        "has_posts_md": posts_md.exists(),
        "has_captions_json": found_cap_file is not None,
        "folder_warnings": folder_warnings,
        "clips": clip_reports,
    }
