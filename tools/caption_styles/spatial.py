"""Spatial : deux lignes, droite puis italique crème, posées dans un vide de l'image. Les mots arrivent un par un et le texte change de place à chaque phrase."""
from dataclasses import replace

from . import Group, font
from ._composed import Followed, Row, told

FONT, ITALIC = ("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf"), ("InstrumentSerif-Italic.ttf",)
COLOR, ACCENT = "#FFFFFF", "#FFF3D6"
POSITION, AVOID, WANDER = 0.7, "person", 0.35
GROUP = {"hold": 0.0}
STRAIGHT, SLANTED = 80, 114       # Sizes in pixels.


def plan(words):
    from tools.spatial_subtitles import spatial_plan

    follow = Followed(words)
    for scene in spatial_plan(told(words))["scenes"]:
        yield Group(tuple(follow(item) for item in scene["words"]), scene["start"], scene["end"])


def draw(scene):
    rows = [Row(tuple(words), font(files), size * scene.scale, space=0.24, stretch=1.0)
            for words, files, size in zip(_split(scene.words), (FONT, ITALIC), (STRAIGHT, SLANTED)) if words]
    shrink = min(1.0, *(scene.room / row.wide for row in rows))
    rows = [replace(row, size=row.size * shrink) for row in rows]
    gap = 14 * scene.scale * shrink
    top = scene.top(sum(row.tall for row in rows) + gap * (len(rows) - 1))
    for row in rows:
        slanted = row.font is font(ITALIC)
        for _, piece in row.pieces(scene.centre - row.wide / 2, top, scene.end, scene.accent if slanted else scene.color, bold=1):
            yield piece
        top += row.tall + gap


def _split(words):
    """The straight line, then the slanted one. A strong word starts the slanted one."""
    strong = next((index for index, word in enumerate(words) if word.strong), None)
    if strong is not None:
        return words[:strong], words[strong:]
    if len(words) == 1:
        return (), words
    size = [len(word.text) + 1 for word in words]
    at = min(range(1, len(words)), key=lambda index: abs(sum(size[:index]) - 1.2 * sum(size[index:])))
    return words[:at], words[at:]
