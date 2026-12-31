"""Validate the director's clip-relative decisions."""

import json
import math
from pathlib import Path

CARD_TITLE_MODES = {"crop_card_title", "card_title", "crop_card_header", "card_header",
                    "card_with_title", "rounded_card_title"}
CARD_MODES = CARD_TITLE_MODES | {"card", "rounded", "rounded_corners", "crop_card_1to1",
                                "card_1to1", "rounded_card_1to1"}
MOST_SHOTS = 48  # In a plan written by hand. Those that Shorty computes follow the cuts of the source, however many.
PODCAST_MODES = CARD_MODES | {"full", "smart", "split"}


def load_edit_plan(path, start, end, video=None):
    """Read a plan. With the video, also refuse an area that leaves its picture."""
    path = Path(path)
    plan = validate_edit_plan(json.loads(path.read_text(encoding="utf-8")), start, end, path.parent)
    if len(plan["intervals"]) > MOST_SHOTS:
        raise ValueError(f"Le montage doit contenir de 1 à {MOST_SHOTS} intervalles")
    if video and Path(video).is_file() and any(item["frame"] == "areas" for item in plan["intervals"]):
        from tools.ffmpeg import get_video_metadata

        meta = get_video_metadata(video)
        _check_areas(plan, meta["width"], meta["height"])
    return plan


def _read_area(item, name):
    """Part of the source in pixels: left edge, top edge, width and height. The encoder needs even numbers."""
    try:
        area = [int(value) // 2 * 2 for value in item.get(name)]
    except (TypeError, ValueError, OverflowError):
        area = []
    if len(area) != 4 or min(area) < 0 or min(area[2:]) < 2:
        raise ValueError(f"Zone « {name} » invalide : écrire [gauche, haut, largeur, hauteur] en pixels de la source")
    return area


def _check_areas(plan, width, height):
    for item in plan["intervals"]:
        for name in ("top", "bottom") if item["frame"] == "areas" else ():
            x, y, wide, high = item[name]
            if x + wide > width or y + high > height:
                raise ValueError(f"La zone « {name} » {item[name]} sort de la source, qui fait {width}x{height}")


def validate_edit_plan(plan, start, end, media_root=None):
    if plan.get("schema_version") != "shorty.edit/v1" or plan.get("timebase") != "clip_relative":
        raise ValueError("Plan de montage shorty.edit/v1 en temps relatif requis")
    if not math.isclose(float(plan["source_start"]), start, rel_tol=0, abs_tol=0.001):
        raise ValueError("Le plan de montage correspond à une autre coupe")
    intervals = plan.get("intervals")
    if not isinstance(intervals, list) or not intervals:
        raise ValueError("Le montage doit contenir au moins un intervalle")
    output = []
    last = 0.0
    for item in intervals:
        left, right = float(item["start"]), float(item["end"])
        if not math.isclose(left, last, rel_tol=0, abs_tol=0.001) or not left < right <= end - start + 0.001:
            raise ValueError("Les intervalles de montage doivent se suivre sans trou ni chevauchement")
        frame = item["frame"]
        entry = {"start": last, "end": right, "frame": frame}
        if frame == "focus":
            x = float(item["x"])
            if not 0 <= x <= 1:
                raise ValueError("Le centre du cadre doit être compris entre 0 et 1")
            entry["x"] = x
            entry.update({name: item[name] for name in ("y", "zoom", "shape") if item.get(name) is not None})
            track = item.get("track", [])
            if track:
                points = [[float(t), float(cx)] for t, cx in track]
                if (len(points) > 24 or any(not 0 <= t <= end - start or not 0 <= cx <= 1 for t, cx in points)
                        or any(a[0] >= b[0] for a, b in zip(points, points[1:]))):
                    raise ValueError("Trajectoire de cadrage invalide")
                entry["track"] = points
        elif frame == "split":
            x, second = float(item["x"]), float(item["second_x"])
            if not 0 <= x < second <= 1:
                raise ValueError("Le split demande deux centres distincts, de gauche à droite")
            entry.update(x=x, second_x=second)
        elif frame == "panels":
            x, seam = float(item["x"]), float(item["seam"])
            if not 0 <= x <= 1 or not 0.2 <= seam <= 0.8 or abs(x - seam) < 0.1:
                raise ValueError("Panneaux source invalides")
            entry.update(x=x, seam=seam)
        elif frame == "areas":
            entry.update(top=_read_area(item, "top"), bottom=_read_area(item, "bottom"))
        elif frame == "broll":
            media = Path(item["media"])
            if media_root is not None:
                media = (media_root / media).resolve()
            if not media.is_file():
                raise ValueError(f"Média de montage introuvable : {media}")
            if media.suffix.lower() not in (".mp4", ".mov", ".mkv", ".webm", ".png", ".jpg", ".jpeg", ".webp"):
                raise ValueError("Le B-roll doit être une image ou une vidéo locale")
            motion = item.get("motion", "none")
            if motion not in ("none", "pan_left", "pan_right"):
                raise ValueError("Mouvement B-roll inconnu")
            entry.update(media=str(media.resolve()), motion=motion)
        elif frame not in ("auto", "wide", "typography"):
            raise ValueError(f"Composition de montage inconnue : {frame}")
        entry.update({name: float(item[name]) for name in ("picture_start", "picture_end") if item.get(name) is not None})
        last = right
        output.append(entry)
    if not math.isclose(last, end - start, rel_tol=0, abs_tol=0.001):
        raise ValueError("Le plan de montage doit couvrir toute la durée du clip")
    return {**plan, "intervals": output}


def validate_edit_layout(plan, mode, width, height):
    if plan and any(item["frame"] != "auto" for item in plan["intervals"]):
        if mode not in (PODCAST_MODES if plan.get("montage_version") else {"full", "smart", "split"}):
            raise ValueError("Les compositions de montage demandent un format vertical plein écran")
        if width / height <= 0.65 and any(item["frame"] in ("focus", "split", "panels") for item in plan["intervals"]):
            raise ValueError("Utiliser auto ou wide pour préserver le cadrage d'une source verticale")
        _check_areas(plan, width, height)
