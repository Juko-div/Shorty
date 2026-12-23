"""Everything laid over the framed picture, except captions: colour, opening, title, logo and end card."""
from pathlib import Path

from tools.clip_files import canvas, flash
from tools.engine.capabilities import node
from tools.engine.render_plan import effective_title
from tools.title import create_title_overlay


def colour(exposure, sharpen, video_filter):
    nodes = []
    if exposure:
        nodes.append(node("image.exposure", stops=exposure))
    if sharpen:
        nodes.append(node("image.sharpen") if sharpen is True else node("image.sharpen", amount=float(sharpen)))
    if video_filter and str(video_filter).strip():
        nodes.append(node("image.filter", text=str(video_filter).strip()))
    if nodes:
        print(f"[Shorty Cutter] 🎨 Étalonnage vidéo actif : {', '.join(item.type for item in nodes)}")
    return nodes


def opening(intro, montage, mode, mask):
    """Effect that opens the clip. The flash reads the silhouettes in the picture as it stands."""
    if intro == "pixel":
        return [node("intro.pixel")]
    return flash(montage, mask, canvas(mode)) if intro == "flash" else []


def title(text, file, mode, *, enabled, duration, guest, keywords, font, template):
    """Draw the title in `file`. Nothing is written when the layout or the caller has no title."""
    enabled, duration = effective_title(mode, enabled, duration)
    if not enabled or not text or not text.strip():
        return []
    if not font and "advercase" in str(template).lower():
        default = Path("assets/fonts/Advercase-Bold.otf")
        font = default if default.exists() else None
    width, height = canvas(mode)
    create_title_overlay(title_text=text, output_png=file, layout_mode=mode, canvas_w=width, canvas_h=height,
                         guest_text=guest, keywords=keywords, with_box=False if height == width else None, font_path=font)
    return [node("overlay.title", file=str(file.resolve()), end=duration if duration and duration > 0 else None)]


def logo(path, config):
    if not path or not Path(path).exists():
        return []
    names = {"scale_width": "width", "position": "position", "margin_x": "margin_x", "margin_y": "margin_y"}
    settings = {names[key]: value for key, value in (config or {}).items() if key in names}
    if settings.get("position") not in ("top_left", "top_right", "bottom_right"):
        settings["position"] = "bottom_left"
    return [node("overlay.logo", file=str(Path(path).resolve()), **settings)]


def end_card(card, duration):
    config = card if isinstance(card, dict) else {"file": card}
    if not config.get("file") or not Path(config["file"]).exists():
        return []
    path = Path(config["file"]).resolve()
    length, position = float(config.get("duration", 3.0)), config.get("position")
    print(f"[Shorty Cutter] 📣 Carton de fin : {path.name} (à partir de {max(0.0, duration - length):.2f} s)")
    return [node("overlay.end_card", file=str(path), start={"from": "end", "offset": -length},
                 position=position if position in ("center", "top_center") else "bottom_center",
                 width=int(config.get("scale_width", 760)), margin_y=int(config.get("margin_y", 230)),
                 crop=[float(value) for value in config.get("vertical_crop") or ()][:2] or None)]
