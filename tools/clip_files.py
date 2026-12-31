"""Files that FFmpeg needs and that depend on the cut: caption files, stretched sounds, silhouettes, corners.

They are written just before each rendering, from the montage alone.
"""
import os
from dataclasses import replace
from functools import lru_cache
from pathlib import Path

from PIL import Image

from config import SUBTITLE_TEMPLATES
from tools import caption_styles, clip_fx
from tools.bleeper import bleep_files, is_profanity, mask_profane_word
from tools.decide.words import said, spoken
from tools.editorial_plan import COMPOSED_CAPTION_STYLES, EDITORIAL_STYLES, KINETIC_STYLES
from tools.engine.capabilities import node, thaw
from tools.engine.errors import EngineError
from tools.engine.montage import Montage
from tools.engine.windows import WINDOWS
from tools.money_sfx import DEFAULT_CHA_CHING_PATH
from tools.subtitles import generate_subtitles_ass
from tools.title import create_title_overlay
from tools.window_covers import cover, rounded_card

TEMPLATES = sorted(set(SUBTITLE_TEMPLATES) - COMPOSED_CAPTION_STYLES - {"none"})  # Those of « captions.written ».
SQUARE_MODES = {"square", "1:1", "square_blur", "square_black", "square_blackbars"}


def canvas(layout):
    """Width and height of the clip."""
    return (1080, 1080) if layout.lower() in SQUARE_MODES else (1080, 1920)


def prepare(montage: Montage, folder: Path, name: str) -> tuple[Montage, list[Path]]:
    """Return the montage with its files and its times on the clip, and the files to delete afterwards."""
    files = []
    try:
        return _prepared(montage, folder, name, files), files
    except BaseException:
        for file in files:
            file.unlink(missing_ok=True)
        raise


def _prepared(montage, folder, name, files):
    placed, nodes = _waiting(montage.placed()), []
    for index, item in enumerate(placed.nodes):
        if item.type == "captions.written":
            file = folder / f"sub_{name}_{index}.ass"
            files += [file, file.with_name(file.stem + "_montage.ass")]
            nodes += _captions(item, placed, *files[-2:])
        elif item.type == "captions.animated":
            files += [folder / f"sub_{name}_{index}.ass", folder / f"sub_{name}_{index}_inverted.ass"]
            nodes += _animated(item, placed, _taken(nodes, placed), *files[-2:])
        elif item.type == "overlay.title" and item.text:
            files.append(folder / f"title_{name}_{index}.png")
            nodes.append(_with_title(item, files[-1]))
        elif item.type == "audio.bleep":
            nodes.append(replace(item, files=tuple(str(path) for path in bleep_files(item.intervals, item.sound))))
        elif item.type in ("image.color", "image.lut", "image.tone"):
            nodes.append(replace(item, matrix=_matrix(placed.source)))
        elif item.type == "audio.money" and not item.file:
            nodes.append(replace(item, file=str(DEFAULT_CHA_CHING_PATH.resolve())))
        elif item.type == "frame.window":
            nodes.append(replace(item, cover=str(cover(item.shape))))
        elif item.type == "frame.card":
            nodes.append(_with_corners(item))
        elif item.type == "frame.shots" and item.base and item.base.type == "frame.card":
            nodes.append(replace(item, base=_with_corners(item.base)))
        elif item.type == "intro.flash" and not (item.mask and item.made_for == placed.start and Path(item.mask).is_file()):
            files.append(folder / f"flash_{name}.rgba")
            nodes += flash(replace(placed, nodes=tuple(nodes)), files[-1], item.size)
        else:
            nodes.append(item)
    captions = placed.captions
    if captions:
        words = _clip_words(placed, captions.masked)
        plan = captions.plan or _scenes(captions.style, words)
        # After a cut, nothing may be left to say.
        captions = node("captions.drawn", **{**_settings(captions), "plan": plan, "words": words}) \
            if plan["scenes"] or not montage.passage else None
    present = {item.type for item in nodes}
    return replace(placed, nodes=tuple(filter(None, (_with_partner(item, present) for item in nodes))), captions=captions)


def _waiting(placed):
    """Captions stay hidden while a title wants to be alone."""
    alone = tuple((0.0, item.end) for item in placed.nodes if item.type == "overlay.title" and item.alone and item.end)
    if not alone:
        return placed

    def wait(item):
        return replace(item, hidden=(*alone, *item.hidden)) if item and item.type.startswith("captions.") and hasattr(item, "hidden") else item
    return replace(placed, nodes=tuple(map(wait, placed.nodes)), captions=wait(placed.captions))


def _settings(effect):
    return {key: getattr(effect, key) for key in effect.kinds}


def _with_partner(item, present):
    """Leave out the sounds of an effect that is absent."""
    if item.type != "audio.accents":
        return item
    cues = tuple(cue for cue in item.cues if cue.get("only_with", item.type) in present)
    return replace(item, cues=cues) if cues else None


def _with_corners(card):
    return card if card.mask and Path(card.mask).is_file() else replace(card, mask=str(rounded_card()))


@lru_cache(maxsize=32)
def _matrix(source):
    """How the source turns its values into colours. An HD video that does not say it is read as BT.709."""
    import av

    try:
        with av.open(source) as video:
            return {5: "bt601", 6: "bt601", 9: "bt2020"}.get(int(video.streams.video[0].codec_context.colorspace), "bt709")
    except (OSError, IndexError, ValueError):
        return "bt709"


def _with_title(item, file):
    return replace(item, file=str(Path(drawn_title(item, file)).resolve()))


def drawn_title(item, file):
    """Draw a title as it will lie on the clip."""
    width, height = canvas(item.layout)
    return create_title_overlay(title_text=item.text, output_png=file, layout_mode=item.layout, canvas_w=width, canvas_h=height,
                         guest_text=item.guest, keywords=item.keywords, with_box=False if height == width else None,
                         font_path=item.font, top=item.top)


def flash(montage, file, size):
    """Look for silhouettes in the picture as it stands. Return the effect, or nothing when there is none."""
    geometry = clip_fx.flash_geometry(*size, montage.fps)
    try:
        if clip_fx.make_flash(file, montage.graph(), montage.start, montage.duration, geometry):
            return [node("intro.flash", size=size, mask=str(file), mask_size=geometry[:2], fps=geometry[2],
                         made_for=montage.start)]
    except Exception as error:  # The opening is optional: the clip is worth more than its flash.
        print(f"[Shorty] Masque indisponible ({type(error).__name__}).")
    print("[Shorty] Flash et déclencheur ignorés, silhouette non confirmée.")
    return []


def _fonts():
    for folder in (Path("assets/fonts").resolve(), Path(os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts"))):
        if folder.exists():
            return str(folder)
    return None


def _transcript(words, language):
    """Words in the form of a transcript, sentence by sentence."""
    segments, last = [], None
    for word in words:
        if word.get("phrase"):
            segments.append({"start": word["start"], "end": word["end"], "text": word["text"]})
            last = None
            continue
        if last is None or word.get("segment", 0) != last:
            segments.append({"words": []})
            last = word.get("segment", 0)
        segments[-1]["words"] += spoken([word])
    return {"language": language, "segments": segments}


def _captions(item, montage, file, extra):
    """Write the caption files of the cut. Return the effects that show them."""
    if item.template not in TEMPLATES:
        raise EngineError("invalid_setting", f"captions.written.template: unknown template {item.template}",
                          effect=item.type, setting="template", allowed=TEMPLATES)
    words = montage.words if item.corrected is None else item.corrected
    source, special = _transcript(words, montage.language), thaw(item.special)
    end = montage.end if item.until is None else min(montage.end, round(montage.start + item.until, 6))
    generate_subtitles_ass(transcript_path=source, clip_start=montage.start, clip_end=end, output_ass_path=file,
                           template=item.template, layout_mode=item.layout, mask_profanity=item.masked,
                           excluded_intervals=[*((shot["start"], shot["end"]) for shot in special), *item.hidden])
    if special:
        from tools.montage_captions import write_montage_captions

        write_montage_captions(extra, source, {"source_start": montage.start, "intervals": special}, item.layout,
                               item.template, item.masked)
    settings, plain = {"fonts": _fonts(), "hidden": item.hidden}, [str(extra.resolve())] if special else []
    if item.template.startswith("difference") or SUBTITLE_TEMPLATES[item.template].get("style_mode") == "difference":
        nodes = [node("captions.ass", files=plain, **settings)] if plain else []
        nodes.append(node("captions.difference", file=str(file.resolve()), size=canvas(item.layout), **settings))
    else:
        nodes = [node("captions.ass", files=[*plain, str(file.resolve())], **settings)]
    return nodes


def _animated(item, montage, busy, file, inverted):
    """Write the files of an animated style. Return the effects that show them."""
    timed = zip(said(montage.words, montage.start, montage.end), _clip_words(montage, item.masked))
    words = [caption_styles.Word(word["id"], found["word"], found["start"], found["end"], segment=word.get("segment"))
             for word, found in timed]
    areas = [(start, end, WINDOWS[frame.shape]) for frame in montage.nodes if frame.type == "frame.window"
             for start, end in frame.during or ((0.0, montage.duration),)]
    subject = [(time - montage.start, *seen) for time, *seen in item.subject]
    matrix = "TV.601" if _matrix(montage.source) == "bt601" else "TV.709"
    size, settings = canvas(item.layout), {"fonts": _fonts(), "hidden": item.hidden}
    grey = caption_styles.write(file, inverted, item, words, size, montage.duration, areas, subject, _card(montage), busy, matrix)
    nodes = [node("image.grey", during=grey)] if grey else []
    nodes.append(node("captions.ass", files=[str(file.resolve())], **settings))
    if inverted.is_file():
        nodes.append(node("captions.difference", file=str(inverted.resolve()), size=size, **settings))
    return nodes


def _taken(nodes, montage):
    """What the title and the logo already cover, as (start, end, box in pixels)."""
    found = []
    for item in nodes:
        if item.type not in ("overlay.title", "overlay.logo") or not Path(item.file).is_file():
            continue
        with Image.open(item.file) as picture:
            wide, tall = picture.size
            box = picture.convert("RGBA").getchannel("A").getbbox()
        if item.type == "overlay.title":
            if box:
                found.append((0.0, montage.duration if item.end is None else item.end, box))
            continue
        width, height = item.width, item.width * tall / wide
        x = 1080 - width - item.margin_x if item.position.endswith("right") else item.margin_x
        y = item.margin_y if item.position.startswith("top") else 1920 - height - item.margin_y
        found.append((0.0, montage.duration, (x, y, x + width, y + height)))
    return found


def _card(montage):
    """Edges of the picture when it is a card: left, top, right, bottom."""
    for frame in montage.nodes:
        card = frame.base if frame.type == "frame.shots" else frame
        if card and card.type == "frame.card":
            left = (1080 - card.size) // 2
            return left, card.top, left + card.size, card.top + card.size
    return None


def _clip_words(montage, masked):
    """Words of the clip, on its own clock."""
    found = []
    for word in said(montage.words, montage.start, montage.end):
        begin, text = max(0.0, round(word["start"] - montage.start, 3)), word["text"]
        if masked and is_profanity(text, lang=montage.language):
            text = mask_profane_word(text)
        found.append({"word": text, "start": begin, "end": max(begin + 0.05, round(word["end"] - montage.start, 3)),
                      "score": 1.0})
    return found


def _scenes(style, words):
    """Let the local planner of a style compose the captions."""
    if style == "spatial":
        from tools.spatial_subtitles import spatial_plan

        return spatial_plan(words)
    if style in EDITORIAL_STYLES:
        from tools.editorial_subtitles import EditorialPlanner

        return EditorialPlanner(use_api=False).plan_from_words_deterministic(words)
    if style in KINETIC_STYLES:
        from tools.kinetic_subtitles import KineticPlanner

        return KineticPlanner().plan_from_words(words)
    from tools.motion_subtitles import MotionPlanner

    return MotionPlanner().plan_from_words(words)
