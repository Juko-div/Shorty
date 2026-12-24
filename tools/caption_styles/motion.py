"""Motion : une petite amorce en minuscules, puis le mot géant qui claque. Une ou deux cartes de couleur avec un « ! » ou un « ? » immense."""
import math
from dataclasses import replace
from itertools import groupby

from . import Grey, Group, Piece, font
from ._composed import Followed, Row, blinking, slid, told

FONT, GIANT = ("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf"), ("Helvetica-Bold.ttf",)
COLOR, ACCENT = "#FFFFFF", "#FFFFFF"
POSITION, AVOID = 0.2, "person"
GROUP = {"hold": 0.2}
SIZES = {"small": (54, 46), "medium": (72, 60), "giant": (152, 126)}   # In the whole picture, in a card.
TIGHT = -0.045
GROUNDS = {"broll_crimson": "#D62828", "broll_emerald": "#00998A", "broll_light": "#EAE6E8"}
BLINK = blinking((True, False, True), 37)
BLOCK, SLIT = (52, 20), 10        # Blocks of the loading bar, in pixels.


def plan(words):
    from tools.motion_subtitles import MotionPlanner

    follow = Followed(words)
    for scene in MotionPlanner().plan_from_words(told(words))["scenes"]:
        found = tuple(follow(item, giant=item.get("tier") == "giant", move=item.get("anim"), color=item.get("color")) for item in scene["words"])
        if any(word.strong for word in found):
            found = tuple(replace(word, look={**word.look, "giant": word.strong, "move": "slide_up" if word.strong else "slide_side"}) for word in found)
        yield Group(found, scene["start"], scene["end"], scene["type"], scene)


def draw(scene):
    if scene.kind in GROUNDS and scene.limit is None:  # Never over a window.
        yield from _card(scene)
        return
    if scene.kind in ("head_ghost", "head_fade_sync", "head_bw_focus") and not any(word.strong for word in scene.words):
        yield from _line(scene)
        return
    inverted = scene.look.get("blend_mode") == "difference"
    rows = _rows(scene, scene.room)
    block = max(row.wide for row in rows)
    left = scene.centre - block / 2
    first = next((row.words[0].start for row in rows if _giant(row)), None)
    alone = scene.kind in ("head_bar_punch", "head_flicker_punch") and len(rows) == 2 and _giant(rows[1])
    gap = 14 * scene.scale
    if alone:  # The lead leaves, and the giant word takes its place.
        lead, punch = rows
        said, silence = max(word.end for word in lead.words), 0.06
        bar = scene.kind == "head_bar_punch" and first - said >= 0.1
        gone = max(lead.words[-1].start + 0.1, first - 0.15 if bar else first - silence)
        gone = min(gone, first)
        middle = scene.top(punch.tall) + punch.tall / 2
        yield from _said(lead, left, middle - lead.tall / 2, gone, scene, inverted)
        if bar:
            yield from _bar(left, middle, gone, first - 0.03, scene.color)
        yield from _said(punch, left, middle - punch.tall / 2, scene.end, scene, inverted)
        return
    top = scene.top(sum(row.tall for row in rows) + gap * (len(rows) - 1))
    for row in rows:
        yield from _said(row, left, top, scene.end, scene, inverted)
        top += row.tall + gap


def _giant(row):
    return row.words[0].look["giant"]


def _rows(scene, room):
    """The small words and the giant ones on their own lines."""
    rows = []
    for giant, words in groupby(scene.words, key=lambda word: word.look["giant"]):
        words = list(words)
        for part in (words[index:index + scene.across()] for index in range(0, len(words), scene.across())):
            size = SIZES["giant" if giant else "small"][scene.card] * scene.scale
            rows.append(Row(tuple(part), font(GIANT if giant else FONT), size, TIGHT).within(room))
    return rows


def _said(row, left, top, end, scene, inverted=False, color=None, halo=True):
    giant = _giant(row)
    color = color or (scene.accent if giant else scene.color)
    for word, piece in row.pieces(left, top, end, color, halo=halo, inverted=inverted, layer=5 if giant else 4):
        move, unit = word.look["move"], scene.scale
        if move == "flicker":
            yield replace(piece, tags=BLINK, move=(piece.x, piece.y + 45 * unit, 110))
        else:
            dx, dy = {"slide_down": (0, -50), "slide_side": (60, 0)}.get(move, (0, 55))
            yield slid(piece, min(dx * unit, _free(piece, scene)), dy * unit, 110)


def _free(piece, scene):
    """Pixels left between a word and the edge of the picture."""
    return max(0.0, scene.frame[2] - 10 - piece.x - piece.font.width(piece.text, piece.size, piece.spacing) / 2)


def _bar(left, middle, start, end, color):
    """Four blocks that light up one after the other during a silence."""
    wide, tall = BLOCK
    for number in range(4):
        x, light = left + number * (wide + SLIT) + wide / 2, round((end - start) * 1000 * number / 4)
        yield Piece("", x, middle, 0, start, end, color, rf"\alpha&HA6&\t({light},{light + 1},\alpha&H00&)", layer=4, box=(wide, tall, 1))


def _line(scene):
    """Every word waits, pale, then lights up when it is said. Or one short word on a grey picture."""
    grey, most = scene.kind == "head_bw_focus", scene.across()
    size = SIZES["medium"][scene.card] * scene.scale
    rows = [Row(tuple(scene.words[index:index + most]), font(FONT), size, TIGHT).within(scene.room) for index in range(0, len(scene.words), most)]
    gap = 12 * scene.scale
    top, left = scene.top(sum(row.tall + gap for row in rows) - gap), scene.centre - max(row.wide for row in rows) / 2
    if grey:
        yield Grey(scene.start, scene.end)
    for row in rows:
        for word, piece in row.pieces(left, top, scene.end, scene.color):
            if grey:
                yield slid(piece, 0, 55 * scene.scale, 110)
                continue
            wait = max(0, round((word.start - scene.start) * 1000))
            yield replace(piece, start=scene.start, tags=rf"\alpha&HAD&\t({wait},{wait + 110},\alpha&H00&)")
        top += row.tall + gap


def _mixed(color, part, light):
    """A colour of the card between its shade and its light. `part` is 0 in the shade, 1 in the light."""
    values = [int(color[at:at + 2], 16) for at in (1, 3, 5)]
    ends = ((188, 178, 184), (248, 245, 247)) if light else ([value * 0.72 for value in values], [min(255, value * 1.15 + 18) for value in values])
    return "#" + "".join(f"{round(low + (high - low) * part):02X}" for low, high in zip(*ends))


def _ground(scene, color, light, corners):
    """A plain colour, and the light of a window that slides over it."""
    left, top, right, bottom = scene.frame
    wide, tall, shift = right - left, bottom - top, 24 * (scene.end - scene.start)
    settings = dict(size=0, start=scene.start, end=scene.end, full=True)
    yield Piece("", 0, 0, color=_mixed(color, 0.27, light), tags=corners, shape=_shape([(0, 0), (1080, 0), (1080, 1920), (0, 1920)]), layer=1, **settings)
    turn, panes = math.radians(32), []
    for column in range(-2, 4):
        for line in range(-3, 5):
            x, y = (column - 0.5) * 312, (line - 0.5) * 392
            square = [(x + a, y + b) for a, b in ((0, 0), (260, 0), (260, 340), (0, 340))]
            panes.append([(left + wide / 2 + a * math.cos(turn) - b * math.sin(turn), top + tall / 2 + a * math.sin(turn) + b * math.cos(turn))
                          for a, b in square])
    away = 900  # Drawings never start before zero.
    seen = " ".join(_shape([(x + away, y + away) for x, y in pane]) for pane in panes
                    if any(left - 60 < x < right + 60 + shift and top - 60 < y < bottom + 60 + shift for x, y in pane))
    yield Piece("", -away - shift, -away - shift / 2, color=_mixed(color, 0.8, light), tags=r"\blur18" + corners, shape=seen, layer=2,
                move=(-away, -away, round((scene.end - scene.start) * 1000)), **settings)


def _shape(points):
    (x, y), *others = points
    return f"m {x:.0f} {y:.0f} l " + " ".join(f"{a:.0f} {b:.0f}" for a, b in others)


def _corners(scene):
    """Keep the card inside the picture, with its round corners."""
    if not scene.card:
        return ""
    left, top, right, bottom = map(round, scene.frame)
    r = 56
    return (rf"\clip(m {left + r} {top} l {right - r} {top} b {right} {top} {right} {top} {right} {top + r} l {right} {bottom - r} "
            rf"b {right} {bottom} {right} {bottom} {right - r} {bottom} l {left + r} {bottom} b {left} {bottom} {left} {bottom} {left} {bottom - r} "
            rf"l {left} {top + r} b {left} {top} {left} {top} {left + r} {top})")


def _card(scene):
    light, corners = scene.kind == "broll_light", _corners(scene)
    ground = scene.accent if scene.accent != ACCENT else GROUNDS[scene.kind]
    red = GROUNDS["broll_crimson"]
    yield from _ground(scene, ground, light and ground == GROUNDS[scene.kind], corners)
    left, top, right, bottom = scene.frame
    wide, tall, sign = right - left, bottom - top, scene.look.get("giant_punct")
    ink, room = red if light else scene.color, (0.06, 0.94)
    if sign:
        used, size = font(GIANT), tall * (0.74 if scene.card else 0.76)
        broad, (high, low) = used.width(sign, size), used.ink(sign, size)
        settings = dict(size=size, start=scene.start, end=scene.end, color=ink, font=used, halo=False, full=True, layer=3)
        if scene.look.get("punct_style") == "left_tilted":
            yield Piece(sign, left + wide * 0.08, top + tall * 0.55, tags=r"\frz28" + corners, **settings)
            room = (0.30, 0.94)
        else:
            yield Piece(sign, right - broad * 0.36, top - (low - high) * 0.05 - high, tags=corners, **settings)
            room = (0.06, 0.72)
    start = left + wide * room[0]
    rows = _rows(scene, wide * (room[1] - room[0]))
    gap = 14 * scene.scale
    height = sum(row.tall for row in rows) + gap * (len(rows) - 1)
    y = max(top + tall * 0.05, top + tall * 0.38 - height / 2)
    for number, row in enumerate(rows):
        before = max((word.end for word in rows[number - 1].words), default=0) if number else None
        if before is not None and _giant(row) and row.words[0].start - before >= 0.1:
            yield from _bar(start, y + row.tall / 2, max(before, row.words[0].start - 0.2), row.words[0].start, ink)
        for piece in _said(row, start, y, scene.end, scene, color=ink, halo=False):
            yield replace(piece, tags=piece.tags + corners, full=True)
        y += row.tall + gap
