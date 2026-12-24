"""What every animated style shares: words in groups, measured fonts, and the subtitle file.

A style is one file of this folder. Its first line describes it. It defines:
- FONT: font files of assets/fonts, by order of preference;
- COLOR and ACCENT: #RRGGBB;
- POSITION: usual height of the middle of the text, from 0 to 1. `position(words)` when it depends on them;
- AVOID: what the text never covers, "face" by default or "person". The whole block moves when needed;
- GROUP: changes to GROUPING, when needed;
- draw(scene): yield the Pieces of one group of words. `lines` places them in centred lines.
  Everything is placed around scene.centre, inside scene.room, at the height given by scene.top.
"""
import re
import struct
from dataclasses import dataclass, replace
from functools import lru_cache
from importlib import import_module
from pathlib import Path

from PIL import ImageFont

from tools.caption_placement import Seen, clear
from tools.engine.errors import EngineError
from tools.subtitles import format_ass_time

FONTS = Path(__file__).resolve().parents[2] / "assets" / "fonts"
GROUPING = {"words": 4, "letters": 24, "pause": 0.5, "hold": 0.4}
IN_WINDOW = {"words": 6, "line": 3}  # Shorter lines keep the text inside the shape.
SIDE = 0.07  # Part of the width kept free on each side.
CREAM, RED = "#EDDFD0", "#B32016"  # Measured on the reference clips. Pure white is too hard.


class Font:
    """A font file: its name for the subtitle engine, and the room that a text takes."""

    def __init__(self, files):
        self.path = next((FONTS / file for file in files if (FONTS / file).is_file()), None)
        if self.path is None:
            raise EngineError("missing_file", f"No font among {', '.join(files)}", file=files[0])
        data = self.path.read_bytes()
        tables = {data[at:at + 4]: struct.unpack(">II", data[at + 8:at + 16])
                  for at in range(12, 12 + 16 * struct.unpack(">H", data[4:6])[0], 16)}
        up, down = struct.unpack(">HH", data[tables[b"OS/2"][0] + 74:tables[b"OS/2"][0] + 78])
        units = struct.unpack(">H", data[tables[b"head"][0] + 18:tables[b"head"][0] + 20])[0]
        self.ratio = (up + down) / units  # A subtitle size counts the whole line, not the letters.
        # The subtitle engine knows a font with PostScript outlines by its PostScript name, the others by their full name.
        self.name = _name(data, tables[b"name"][0], 6 if data[:4] == b"OTTO" else 4)
        self._measure = ImageFont.truetype(str(self.path), 200)

    def width(self, text, size):
        return self._measure.getlength(text) * size / 200


def _name(data, table, wanted):
    count, texts = struct.unpack(">HH", data[table + 2:table + 6])
    found = {}
    for at in range(table + 6, table + 6 + 12 * count, 12):
        platform, _, _, kind, length, offset = struct.unpack(">6H", data[at:at + 12])
        if kind == wanted:
            text = data[table + texts + offset:table + texts + offset + length]
            found[platform] = text.decode("utf-16-be" if platform != 1 else "mac-roman")
    return found.get(3) or next(iter(found.values()))


@lru_cache(maxsize=16)
def font(files):
    return Font(files)


@dataclass(frozen=True)
class Word:
    id: str
    text: str
    start: float
    end: float
    strong: bool = False
    segment: object = None


@dataclass(frozen=True)
class Piece:
    """A text on the picture. `x` and `y` are its middle, `size` the size of its letters in pixels."""
    text: str
    x: float
    y: float
    size: float
    start: float
    end: float
    color: str
    tags: str = ""   # Subtitle tags, for the animation. Times are milliseconds from `start`.
    layer: int = 1
    font: Font = None            # Another font than that of the style.
    move: tuple = None           # (x, y, milliseconds): comes from there.
    box: tuple = None            # (width, height, radius): draw this rounded box instead of a text.
    halo: bool = True            # Soft shadow that keeps the text readable on a light picture.


@dataclass(frozen=True)
class Scene:
    """One group of words, with the choices of the author."""
    words: tuple
    start: float
    end: float
    width: int
    height: int
    position: float
    scale: float
    color: str
    accent: str
    font: Font
    line: int = None             # Most words on one line, chosen by the author.
    limit: int = None            # Most words on one line in a window. It only shortens the lines of a style.
    room: float = None           # Width that the text can take.
    centre: float = None         # Middle of that width, in pixels.
    number: int = 0              # Rank of the group in the clip, to vary the moves.
    beside: tuple = None         # (left, right, middle, chin): free width on each side of the head, and its heights.

    def across(self, usual=100):
        """Most words on one line, for a style that usually writes `usual` of them."""
        return self.line or min(usual, self.limit or usual)

    def fitted(self, text, size):
        """The size, reduced when the text would leave the picture."""
        return min(size, size * self.room / max(1.0, self.font.width(text, size)))

    def top(self, height):
        """Where a block of this height starts, so that its middle is at the asked position and it stays inside."""
        margin = self.height * 0.04
        return max(margin, min(self.position * self.height - height / 2, self.height - margin - height))


def grouped(words, rules, duration, areas=()):
    """Words said together. A group stays until the next one, or a little after its last word. It never crosses a new framing."""
    found = []
    for word in words:
        last = found[-1] if found else None
        full = last and not (word.strong and last[-1].strong) and (  # Strong words that follow each other stay together.
            len(last) >= (rules["in_window"] if _area(areas, word.start) else rules["words"]) or sum(len(item.text) + 1 for item in last) + len(word.text) > rules["letters"])
        if (last is None or full or word.segment != last[-1].segment or _area(areas, word.start) != _area(areas, last[-1].start) or word.start - last[-1].end > rules["pause"]
                or last[-1].text[-1:] in ".!?…"):
            found.append([])
        found[-1].append(word)
    for index, group in enumerate(found):
        following = found[index + 1][0].start if index + 1 < len(found) else duration
        limits = [edge for area in areas for edge in area[:2] if edge > group[-1].start]
        end = min(duration, following, group[-1].end + rules["hold"], *limits)
        if group[0].start < end:
            yield tuple(group), group[0].start, end


def _area(areas, time):
    """The last window shown at this moment, as (start, end, window)."""
    return next((area for area in reversed(areas) if area[0] <= time + 0.001 < area[1]), None)


def _color(value):
    return f"&H{value[5:7]}{value[3:5]}{value[1:3]}&".upper()


def lines(scene, size, most, text=lambda word: word.text, space=0.28):
    """Place words in centred lines of `most` words. Return (word, text, x, y, size), with the real width last."""
    most = scene.across(most)
    rows = [scene.words[index:index + most] for index in range(0, len(scene.words), most)]
    widest = max(scene.font.width(" ".join(map(text, row)), size) + size * space * len(row) * 0.3 for row in rows)
    size = min(size, size * scene.room / widest)
    top, placed = scene.top(len(rows) * size * 1.12), []
    for number, row in enumerate(rows):
        wide = [scene.font.width(text(word), size) for word in row]
        left = scene.centre - (sum(wide) + size * space * (len(row) - 1)) / 2
        for word, width in zip(row, wide):
            placed.append((word, text(word), left + width / 2, top + size * 1.12 * (number + 0.5), size, width))
            left += width + size * space
    return placed


def _box(width, height, radius):
    w, h, r = round(width), round(height), round(min(radius, height / 2, width / 2))
    return (rf"m {r} 0 l {w - r} 0 b {w} 0 {w} 0 {w} {r} l {w} {h - r} b {w} {h} {w} {h} {w - r} {h} l {r} {h} "
            rf"b 0 {h} 0 {h} 0 {h - r} l 0 {r} b 0 0 0 0 {r} 0")


def _halo(piece):
    """The same text in black, blurred, under it."""
    tags = re.sub(r"\\1c&H\w+&|\\blur\d+", "", piece.tags).replace(r"\alpha&H00&", r"\alpha&H58&")
    start = "" if r"\alpha" in tags else r"\alpha&H58&"
    return replace(piece, color="#000000", tags=rf"\blur{max(6, round(piece.size * 0.09))}{start}{tags}", layer=piece.layer - 1)


def _line(piece, used):
    used = piece.font or used
    text = piece.text.replace("\\", "＼").replace("{", "｛").replace("}", "｝")
    place = rf"\pos({piece.x:.1f},{piece.y:.1f})"
    if piece.move:
        place = rf"\move({piece.move[0]:.1f},{piece.move[1]:.1f},{piece.x:.1f},{piece.y:.1f},0,{piece.move[2]})"
    if piece.box:
        text, kind = _box(*piece.box), r"\p1"
    else:
        kind = rf"\fn{used.name}\fs{piece.size * used.ratio:.1f}"
    tags = rf"\an5{place}{kind}\1c{_color(piece.color)}{piece.tags}"
    return (f"Dialogue: {piece.layer},{format_ass_time(piece.start)},{format_ass_time(piece.end)},Animated,,0,0,0,,"
            f"{{{tags}}}{text}")


def write(file, effect, words, size, duration, areas=(), subject=()):
    """Write the subtitle file of an animated style. `areas` are the windows of the clip: the text follows them.

    `subject` is what the picture shows, as (seconds of the clip, face, bands): the text stays off it.
    """
    style = import_module(f"{__name__}.{effect.style}")
    used, (width, height), strong = font(tuple(style.FONT)), size, set(effect.strong)
    words = [replace(word, strong=word.id in strong) for word in words]
    text = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 2",
             "ScaledBorderAndShadow: yes", "Kerning: yes", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic,"
             " Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL,"
             " MarginR, MarginV, Encoding",
             f"Style: Animated,{used.name},100,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
             "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    rules = {**GROUPING, **getattr(style, "GROUP", {})}
    rules["words"] = effect.words or rules["words"]
    rules["in_window"] = effect.words or min(rules["words"], IN_WINDOW["words"])
    last = None
    for number, (group, start, end) in enumerate(grouped(words, rules, duration, areas)):
        area = _area(areas, group[0].start)
        window, room = area and area[2], width * (1 - 2 * SIDE)
        usual = style.position(group) if hasattr(style, "position") else style.POSITION
        seen = Seen(subject, start, end, width, height)
        scene = Scene(group, start, end, width, height, effect.position or (window.captions if window else usual),
                      effect.size, effect.color or style.COLOR, effect.accent or style.ACCENT, used,
                      effect.line, IN_WINDOW["line"] if window else None, min(room, window.room) if window else room,
                      width / 2, number, seen.beside)
        if effect.position:
            pieces = list(style.draw(scene))
        else:
            pieces, last = clear(style, scene, seen, last)
        for piece in pieces:
            if piece.start < piece.end:
                shown = [_halo(piece), piece] if piece.halo and not piece.box else [piece]
                text += [_line(item, used) for item in shown]
    file.write_text("\n".join(text) + "\n", encoding="utf-8")
