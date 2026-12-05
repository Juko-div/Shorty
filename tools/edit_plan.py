"""Validate the director's clip-relative decisions and compile their FFmpeg filters."""

import json
import math
from pathlib import Path

from config import CANVAS_HEIGHT, CANVAS_WIDTH

CARD_TITLE_MODES = {"crop_card_title", "card_title", "crop_card_header", "card_header",
                    "card_with_title", "rounded_card_title"}
CARD_MODES = CARD_TITLE_MODES | {"card", "rounded", "rounded_corners", "crop_card_1to1",
                                "card_1to1", "rounded_card_1to1"}
PODCAST_MODES = CARD_MODES | {"full", "smart", "split"}


def load_edit_plan(path, start, end):
    path = Path(path)
    plan = json.loads(path.read_text(encoding="utf-8"))
    return validate_edit_plan(plan, start, end, path.parent)


def validate_edit_plan(plan, start, end, media_root=None):
    if plan.get("schema_version") != "shorty.edit/v1" or plan.get("timebase") != "clip_relative":
        raise ValueError("Plan de montage shorty.edit/v1 en temps relatif requis")
    if not math.isclose(float(plan["source_start"]), start, rel_tol=0, abs_tol=0.001):
        raise ValueError("Le plan de montage correspond à une autre coupe")
    intervals = plan.get("intervals")
    if not isinstance(intervals, list) or not 1 <= len(intervals) <= 24:
        raise ValueError("Le montage doit contenir de 1 à 24 intervalles")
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


def compile_edit_plan(plan, base_filter, width, height, fps, mode="full", reserve_title=False):
    """Apply planned shots over the automatic composition before captions and branding."""
    card = mode in CARD_MODES and plan.get("montage_version")
    w, h = (1000, 1000) if card else (CANVAS_WIDTH, CANVAS_HEIGHT)
    if card:
        base_filter = (f"[0:v]scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                       f"pad={w}:{h}:(ow-iw)/2:(oh-ih)/2,setsar=1[v]")
    items = [item for item in plan["intervals"] if item["frame"] != "auto"]
    sequential = bool(plan.get("montage_version")) and len(items) == len(plan["intervals"]) and all(
        item["frame"] != "broll" for item in items)
    source_items = [i for i, item in enumerate(items) if item["frame"] != "broll"]
    reset = "[0:v]setpts=PTS-STARTPTS"
    if sequential:
        if len(items) > 1:
            labels = "".join(f"[ed_input{i}]" for i in source_items)
            parts = [f"{reset},split={len(items)}{labels}"]
        else:
            parts = [f"{reset}[ed_input0]"]
    else:
        if source_items:
            labels = "".join(f"[edit_src{i}]" for i in source_items)
            reset += f",split={len(source_items) + 1}[v_pts]{labels}"
        else:
            reset += "[v_pts]"
        parts = [reset, base_filter.replace("[0:v]", "[v_pts]").replace("[v]", "[base]")]
    inputs = []
    current = "base"
    fps = fps or 30
    for i, item in enumerate(items):
        frame = item["frame"]
        left, right = item["start"], item["end"]
        source = f"[edit_src{i}]"
        if sequential:
            parts.append(f"[ed_input{i}]trim=start={left:.6f}:end={right:.6f}{source}")
        if frame == "wide":
            shot = f"{source}scale={w}:{h}:force_original_aspect_ratio=decrease:force_divisible_by=2,pad={w}:{h}:(ow-iw)/2:(oh-ih)/2"
        elif frame == "typography":
            shot = f"{source}scale={w}:{h},drawbox=color=0x191922:t=fill"
        elif frame == "panels":
            seam = int(width * item["seam"]) // 2 * 2
            person_left = item["x"] < item["seam"]
            panel_h = (h - (100 if card else 140)) // 2
            title_space = 370 if reserve_title and not card else 0
            person_h = panel_h - title_space
            person_fit = (f"scale={w}:{person_h}:force_original_aspect_ratio=decrease:"
                          f"force_divisible_by=2,pad={w}:{person_h}:(ow-iw)/2:(oh-ih)/2")
            graphic_fit = (f"scale={w}:{panel_h}:force_original_aspect_ratio=decrease:"
                           f"force_divisible_by=2,pad={w}:{panel_h}:(ow-iw)/2:(oh-ih)/2")
            person_x, person_w = (0, seam) if person_left else (seam, width - seam)
            graphic_x, graphic_w = (seam, width - seam) if person_left else (0, seam)
            face_offset = width * item["x"] - person_x
            symmetric_w = max(int(person_w * 0.75), int(2 * min(face_offset, person_w - face_offset)))
            symmetric_w = min(person_w, symmetric_w // 2 * 2)
            symmetric_x = int(max(0, min(person_w - symmetric_w, face_offset - symmetric_w / 2))) // 2 * 2
            parts.extend([
                f"{source}split[ed_l{i}][ed_r{i}]",
                f"[ed_l{i}]crop={symmetric_w}:ih:{person_x + symmetric_x}:0,{person_fit},"
                f"pad={w}:{h-panel_h}:0:{title_space}[ed_top{i}]",
                f"[ed_r{i}]crop={graphic_w}:ih:{graphic_x}:0,{graphic_fit}[ed_bottom{i}]",
            ])
            shot = f"[ed_top{i}][ed_bottom{i}]vstack"
        elif frame in ("focus", "split"):
            panel_h = h if frame == "focus" else h // 2
            crop_w = int(min(width, height * w / panel_h)) // 2 * 2
            crop_h = int(min(height, width * panel_h / w)) // 2 * 2

            def crop(x, track=()):
                def offset(cx):
                    return int(max(0, min(width - crop_w, width * cx - crop_w / 2))) // 2 * 2

                origin = str(offset(x))
                if track:
                    from tools.reframer import build_dynamic_crop_expression

                    origin = build_dynamic_crop_expression([
                        (0, track[0][0], offset(track[0][1])),
                        *((a[0], b[0], offset(a[1]), offset(b[1])) for a, b in zip(track, track[1:])),
                        (track[-1][0], max(right, track[-1][0]), offset(track[-1][1])),
                    ])
                return f"crop={crop_w}:{crop_h}:x='{origin}':y=(ih-oh)/2,scale={w}:{panel_h}"

            if frame == "focus":
                shot = source + crop(item["x"], item.get("track", ()))
            else:
                parts.extend([
                    f"{source}split[ed_l{i}][ed_r{i}]",
                    f"[ed_l{i}]{crop(item['x'])}[ed_top{i}]",
                    f"[ed_r{i}]{crop(item['second_x'])}[ed_bottom{i}]",
                ])
                shot = f"[ed_top{i}][ed_bottom{i}]vstack"
        else:
            index = 1 + sum(previous["frame"] == "broll" for previous in items[:i])
            media = item["media"]
            still = Path(media).suffix.lower() in (".png", ".jpg", ".jpeg", ".webp")
            inputs.extend((["-loop", "1", "-framerate", str(fps)] if still else ["-stream_loop", "-1"]) + ["-i", media])
            motion = item["motion"]
            target_w = w if motion == "none" else int(w * 1.12) // 2 * 2
            fraction = f"min(1,t/{right - left:.6f})"
            if motion == "pan_left":
                fraction = f"1-{fraction}"
            x = "(iw-ow)/2" if motion == "none" else f"(iw-ow)*({fraction})"
            shot = (
                f"[{index}:v]fps={fps},setpts=PTS-STARTPTS,"
                f"scale={target_w}:{h}:force_original_aspect_ratio=increase:force_divisible_by=2,"
                f"crop={w}:{h}:x='{x}':y=(ih-oh)/2,trim=duration={right-left:.6f},setpts=PTS+{left:.6f}/TB"
            )
        if sequential:
            parts.append(f"{shot},setsar=1,format=yuv420p,setpts=PTS-STARTPTS[ed_shot{i}]")
        else:
            parts.append(f"{shot},setsar=1[ed_shot{i}]")
            parts.append(
                f"[{current}][ed_shot{i}]overlay=eof_action=pass:"
                f"enable='gte(t,{left:.6f})*lt(t,{right:.6f})'[ed_out{i}]"
            )
            current = f"ed_out{i}"
    if sequential:
        current = "ed_seq"
        labels = "".join(f"[ed_shot{i}]" for i in range(len(items)))
        parts.append(f"{labels}concat=n={len(items)}:v=1:a=0[{current}]")
    if card:
        from tools.reframer import get_rounded_card_filter

        card_filter = get_rounded_card_filter(w, h, card_y=520 if mode in CARD_TITLE_MODES else None)
        parts.append(card_filter.replace("[0:v]", f"[{current}]").replace("[v]", "[ed_card]")
                     .replace("[bg]", "[ed_bg]").replace("x1920[ed_bg]", f"x1920:r={fps}[ed_bg]"))
        current = "ed_card"
    return ";".join(parts), f"[{current}]", inputs
