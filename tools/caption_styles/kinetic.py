"""Kinetic : les mots s'empilent en décalé et restent jusqu'à la fin de la phrase. Le dernier est écrit au pinceau, en rouge puis en orange."""
from dataclasses import replace

from . import Group, font
from ._composed import Followed, Row, slid, told

FONT, BRUSH = ("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf"), ("Yellowtail-Regular.ttf",)
COLOR, ACCENT, ORANGE = "#FFFFFF", "#F20C1A", "#F57E12"
POSITION = 0.54
GROUP = {"hold": 0.15}
WRITTEN, NARROWEST = 120, 250     # Size of the brush for a word chosen by the author, and least width of the column, in pixels.


def plan(words):
    from tools.kinetic_subtitles import KineticPlanner

    follow, asked = Followed(words), any(word.strong for word in words)
    for scene in KineticPlanner().plan_from_words(told(words))["scenes"]:
        found = [follow(item, line=number, align=line.get("align", "center"), offset=line.get("offset_x", 0),
                        size=item["size"],
                        brush=item["font"] == "yellowtail", color=item["color"])
                 for number, line in enumerate(scene["lines"]) for item in line["words"]]
        if asked:  # The brush is for the words of the author.
            found = [replace(word, look={**word.look, "brush": word.strong, "size": WRITTEN if word.strong else min(88, word.look["size"]),
                                         "color": "red" if word.strong else "white"}) for word in found]
        yield Group(tuple(found), scene["start"], scene["end"])


def draw(scene):
    lines, most = [], scene.across()
    for word in scene.words:
        full = lines and (word.look["line"] != lines[-1][-1].look["line"] or len(lines[-1]) == most)
        if not lines or full:
            lines.append([])
        lines[-1].append(word)
    rows, height = [], 0
    for line in lines:
        parts = [Row((word,), font(BRUSH if word.look["brush"] else FONT), word.look["size"] * scene.scale,
                     0.0 if word.look["brush"] else -0.05) for word in line]
        space = 0.25 * sum(part.size for part in parts) / len(parts)
        wide = sum(part.wide for part in parts) + space * (len(parts) - 1)
        rows.append((line[0].look, parts, space, wide))
    column = max(min(scene.room, NARROWEST * scene.scale), *(row[3] + abs(row[0]["offset"]) for row in rows))
    shrink = min(1.0, scene.room / column)
    rows = [(look, [replace(part, size=part.size * shrink) for part in parts], space * shrink, wide * shrink)
            for look, parts, space, wide in rows]
    tops, y = [], 0.0
    for number, (look, parts, _, _) in enumerate(rows):
        top, bottom = min(part.ink[0] for part in parts), max(part.ink[1] for part in parts)
        y += _gap(rows[number - 1][1], parts) * shrink if number else 0
        tops.append(y - top)                       # Middle of the line: its ink starts at y.
        y += bottom - top
        height = max(height, y)
    start, column = scene.top(height), column * shrink
    for (look, parts, space, wide), middle in zip(rows, tops):
        left = {"left": scene.centre - column / 2, "right": scene.centre + column / 2 - wide}.get(look["align"], scene.centre - wide / 2)
        left = max(scene.centre - scene.room / 2, min(left + look["offset"] * shrink, scene.centre + scene.room / 2 - wide))
        for part in parts:
            chosen = {"red": scene.accent, "orange": ORANGE if scene.accent == ACCENT else scene.accent}
            brush = part.words[0].look["brush"]
            color = chosen.get(part.words[0].look["color"], scene.color)
            for _, piece in part.pieces(left, start + middle + part.ink[0], scene.end, color, halo=not brush, layer=3 if brush else 1):
                yield slid(replace(piece, tags=r"\fad(0,120)"), 0, 6, 100, "AA", 150)
            left += part.wide + space


def _gap(above, below):
    """Pixels between two lines. The brush climbs on its neighbours."""
    return -14 if any(part.words[0].look["brush"] for part in (*above, *below)) else 2
