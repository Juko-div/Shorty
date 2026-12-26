"""Editorial : un mot à la fois, et le mot clé en capitales géantes entre deux petites lignes. Les fins de phrase inversent l'image."""
import math
from dataclasses import replace

from . import Group, font
from ._composed import Followed, Row, blinking, slid, told

FONT, HOOK, DRAWN = ("Roboto-Bold.ttf",), ("Helvetica-Bold.ttf",), ("RelationshipOfMelodrame.ttf",)
COLOR, ACCENT, EMERALD = "#FFFFFF", "#D62828", "#00998A"
POSITION = 0.54
GROUP = {"hold": 0.3}
SIZES = {"side": (56, 42), "hook": (180, 135), "climax": (200, 152), "drawn": (175, 135)}  # In the whole picture, in a card.
TALL = 1.15
NEON = (True, False, True, True, False, True, True, True)


def plan(words):
    from tools.editorial_subtitles import EditorialPlanner

    follow = Followed(words)
    for scene in EditorialPlanner(use_api=False).plan_from_words_deterministic(told(words))["scenes"]:
        if scene["type"] == "zigzag":
            hero, after = scene["hero"], scene.get("resolution", {})
            found = [follow(item, role="before") for item in scene.get("amorce", ())]
            found.append(follow(hero, role="hero", hook=hero["font"] == "helvetica_bold", move=hero.get("animation")))
            found += [follow(item, role="after") for item in after.get("words", ())]
            yield Group(tuple(sorted(found, key=lambda word: word.start)), scene["start"], scene["end"], "zigzag")
            continue
        for item in scene["words"]:
            drawn = item.get("blend_mode") == "difference" or item["font"] in ("relationship", "melodrame")
            word = follow(item, move=item.get("animation", "none"), red=bool(item.get("color")))
            yield Group((word,), item["start"], item["end"], "drawn" if drawn and not word.strong else "climax")


def draw(scene):
    if scene.kind == "zigzag" and any(word.look.get("role") == "hero" for word in scene.words):
        yield from _zigzag(scene)
        return
    kind = "drawn" if scene.kind == "drawn" else "climax"
    row = _row(scene, scene.words, kind).within(scene.room)
    word = scene.words[0]
    red = kind == "climax" and (word.strong or word.look.get("red"))
    for _, piece in row.pieces(scene.centre - row.wide / 2, scene.top(row.tall), scene.end, scene.accent if red else scene.color,
                               halo=not red, bold=0 if kind == "drawn" else 1, inverted=kind == "drawn"):
        yield from _moved(piece, word.look.get("move"))


def _row(scene, words, kind):
    size = SIZES[kind][scene.card] * scene.scale
    files, spacing = {"hook": (HOOK, -8 / 180), "climax": (FONT, -0.07), "drawn": (DRAWN, 0.0)}.get(kind, (FONT, 0.0))
    return Row(tuple(words), font(files), size, spacing, TALL if kind == "climax" else 1.0)


def _zigzag(scene):
    hero = next(word for word in scene.words if word.look["role"] == "hero")
    hook = hero.look["hook"] and not hero.strong
    middle = _row(scene, (hero,), "hook" if hook else "climax").within(scene.room)
    sides = [[word for word in scene.words if word.look["role"] == role] for role in ("before", "after")]
    above, below = (_row(scene, words, "side").within(scene.room) if words else None for words in sides)
    gap, left = 14 * scene.scale, scene.centre - middle.wide / 2
    height = middle.tall + sum(row.tall + gap for row in (above, below) if row)
    top = scene.top(height) + (above.tall + gap if above else 0)
    edge = scene.centre + scene.room / 2
    if above:
        for _, piece in above.pieces(min(left, edge - above.wide), top - gap - above.tall, scene.end, scene.color):
            yield piece
    color = scene.accent if not hook or scene.accent != ACCENT else EMERALD
    for _, piece in middle.pieces(left, top, scene.end, color, halo=hook, bold=0 if hook else 1, layer=3):
        yield from _moved(piece, hero.look["move"])
    if below:
        start = max(scene.centre - scene.room / 2, left + middle.wide - below.wide)
        for _, piece in below.pieces(start, top + middle.tall + gap, scene.end, scene.color):
            yield piece


def _moved(piece, move):
    """The moves of the style: a slide, a rise, a neon that hesitates or a short shake."""
    if move == "side_slide":
        yield slid(piece, -25 if piece.inverted else -40, 0, 250, "FF" if not piece.inverted else "00", 200)
    elif move == "bottom_rise":
        yield slid(piece, 0, 22, 220, "FF" if not piece.inverted else "00", 200)
    elif move == "neon_flicker":
        yield replace(piece, tags=blinking(NEON, 1000 / 24))
    elif move == "glitch" and piece.end - piece.start > 0.25:
        for step in range(6):
            at = step * 0.0367
            yield replace(piece, x=piece.x + math.sin(at * 55) * 14 * (1 - at / 0.22), start=piece.start + at, end=piece.start + at + 0.0367)
        yield replace(piece, start=piece.start + 0.22)
    else:
        yield piece
