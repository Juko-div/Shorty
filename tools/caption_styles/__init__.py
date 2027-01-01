"""What every animated style shares: words in groups, measured fonts, and the subtitle file.

A style is one file of this folder. Its first line describes it. It defines:
- FONT: font files of assets/fonts, by order of preference;
- COLOR and ACCENT: #RRGGBB;
- POSITION: usual height of the middle of the text, from 0 to 1. `position(words)` when it depends on them;
- AVOID: what the text never covers, "face" by default or "person". The whole block moves when needed;
- GROUP: changes to GROUPING, when needed;
- BACKGROUND: what is laid behind the words, "box" or "shadow", when the author does not say;
- plan(words): return the Groups of words itself, when they are not simply cut every few words;
- draw(scene): yield the Pieces of one group of words. `lines` places them in centred lines.
  Everything is placed around scene.centre, inside scene.room, at the height given by scene.top.
"""
import re
import struct
from dataclasses import dataclass, replace
from functools import lru_cache
from importlib import import_module
from itertools import groupby
from pathlib import Path

from PIL import ImageFont

from tools.caption_placement import Seen, clear
from tools.engine.errors import EngineError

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
        self.base = (up - down) / units / 2  # From the middle of the line down to the foot of the letters.
        # The subtitle engine knows a font with PostScript outlines by its PostScript name, the others by their full name.
        self.name = _name(data, tables[b"name"][0], 6 if data[:4] == b"OTTO" else 4)
        self._measure = ImageFont.truetype(str(self.path), 200)

    def width(self, text, size, spacing=0.0):
        return self._measure.getlength(text) * size / 200 + spacing * size * len(text)

    def ink(self, text, size, stretch=1.0):
        """Top and bottom of the drawn letters, from the middle of the line."""
        _, top, _, bottom = self._measure.getbbox(text, anchor="ls")
        return tuple((self.base + edge / 200) * size * stretch for edge in (top, bottom))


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
    look: dict = None            # What the plan of a style decided for this word.


@dataclass(frozen=True)
class Group:
    """Words shown together, as the plan of a style decides."""
    words: tuple
    start: float
    end: float
    kind: str = ""
    look: dict = None


@dataclass(frozen=True)
class Grey:
    """A moment when the picture loses its colours. A style yields it among its Pieces."""
    start: float
    end: float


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
    spacing: float = 0.0         # Added between the letters, in parts of the size. Negative is tighter.
    stretch: float = 1.0         # Height of the letters, when it is not the usual one.
    bold: int = 0                # Pixels added around the letters.
    inverted: bool = False       # The letters invert the picture under them.
    shape: str = None            # Draw this instead of a text, in pixels of the clip. `x` and `y` then move it.
    full: bool = False           # Part of a card that hides the whole picture.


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
    frame: tuple = None          # (left, top, right, bottom) of the picture, when it does not fill the clip.
    kind: str = ""               # Kind and look of the group, from the plan of the style.
    look: dict = None

    @property
    def card(self):
        """The picture is a card on a black clip."""
        return self.frame[3] - self.frame[1] < self.height

    def across(self, usual=100):
        """Most words on one line, for a style that usually writes `usual` of them."""
        return self.line or min(usual, self.limit or usual)

    def fitted(self, text, size):
        """The size, reduced when the text would leave the picture."""
        return min(size, size * self.room / max(1.0, self.font.width(text, size)))

    def top(self, height):
        """Where a block of this height starts, so that its middle is at the asked position and it stays inside."""
        margin = self.height * 0.04
        return max(self.frame[1] + margin, min(self.position * self.height - height / 2, self.frame[3] - margin - height))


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


def planned(style, words, rules, duration, areas):
    """Groups that the style composes itself, from all the words said in the same framing."""
    runs = [tuple(run) for _, run in groupby(words, key=lambda word: _area(areas, word.start))]
    found = [group for run in runs for group in style.plan(run) if group.words]
    parts = []
    for group in found:
        area, most = _area(areas, group.start), rules["asked"]
        most = most or (rules["in_window"] if area else len(group.words))
        cut = [group.words[index:index + most] for index in range(0, len(group.words), most)]
        for number, part in enumerate(cut):
            parts.append(replace(group, words=part, start=part[0].start if number else group.start,
                                 end=cut[number + 1][0].start if number + 1 < len(cut) else group.end))
    for number, group in enumerate(parts):
        following = parts[number + 1].start if number + 1 < len(parts) else duration
        limits = [edge for area in areas for edge in area[:2] if edge > group.words[-1].start]
        end = min(duration, following, group.end + rules["hold"], *limits)
        if group.start < end:
            yield replace(group, end=end)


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
    tags = re.sub(r"\\[13]c&H\w+&|\\blur\d+", "", piece.tags).replace(r"\alpha&H00&", r"\alpha&H58&")
    start = "" if r"\alpha" in tags else r"\alpha&H58&"
    return replace(piece, color="#000000", tags=rf"\blur{max(6, round(piece.size * 0.09))}{start}{tags}", layer=piece.layer - 1)


def _clock(seconds):
    """Seconds in the form of a subtitle file: H:MM:SS.cs."""
    seconds = max(0.0, seconds)
    return f"{int(seconds // 3600)}:{int(seconds % 3600 // 60):02d}:{seconds % 60:05.2f}"


def _line(piece, used):
    used = piece.font or used
    text = piece.text.replace("\\", "＼").replace("{", "｛").replace("}", "｝")
    place = rf"\pos({piece.x:.1f},{piece.y:.1f})"
    if piece.move:
        place = rf"\move({piece.move[0]:.1f},{piece.move[1]:.1f},{piece.x:.1f},{piece.y:.1f},0,{piece.move[2]})"
    if piece.shape:
        text, kind = piece.shape, r"\p1"
    elif piece.box:
        text, kind = _box(*piece.box), r"\p1"
    else:
        kind = rf"\fn{used.name}\fs{piece.size * used.ratio:.1f}"
    look = (rf"\fsp{piece.spacing * piece.size:.2f}" if piece.spacing else "") + (rf"\fscy{piece.stretch * 100:.0f}" if piece.stretch != 1 else "")
    look += rf"\bord{piece.bold}\3c{_color(piece.color)}" if piece.bold else ""
    tags = rf"\an{7 if piece.shape else 5}{place}{kind}\1c{_color(piece.color)}{look}{piece.tags}"
    return (f"Dialogue: {piece.layer},{_clock(piece.start)},{_clock(piece.end)},Animated,,0,0,0,,"
            f"{{{tags}}}{text}")


BACKGROUNDS = {"box": (0.34, 0.14, 0.24, r"\alpha&H59&"), "shadow": (0.55, 0.20, 0.60, r"\blur{blur}\alpha&H40&")}  # Sides, height, corners, look.


def _behind(kind, pieces, used):
    """What is laid behind the words of a group: around all of them, for as long as they show."""
    words = [piece for piece in pieces if isinstance(piece, Piece) and piece.text and piece.layer > 0 and not piece.inverted]
    if kind == "none" or not words:
        return []
    sides, high, corners, look = BACKGROUNDS[kind]
    size = max(piece.size for piece in words)
    half = [((piece.font or used).width(piece.text, piece.size) + piece.spacing * piece.size * len(piece.text)) / 2 for piece in words]
    left, right = min(piece.x - wide for piece, wide in zip(words, half)), max(piece.x + wide for piece, wide in zip(words, half))
    top, bottom = min(piece.y for piece in words) - size * (0.5 + high), max(piece.y for piece in words) + size * (0.5 + high)
    return [Piece("", (left + right) / 2, (top + bottom) / 2, size, min(piece.start for piece in words), max(piece.end for piece in words), "#000000",
                  look.replace("{blur}", str(round(size * 0.35))), layer=0, box=(right - left + 2 * sides * size, bottom - top, corners * size))]


def _steady(heights, groups, subject):
    """One height for the whole clip: the first that leaves the faces alone, or the one that covers the fewest of them."""
    def covering(height):
        return sum(any(group.start - 0.3 <= seen[0] <= group.end + 0.3 and seen[1] and seen[1][1] < height + 0.02 and height - 0.02 < seen[1][3]
                       for seen in subject or ()) for group in groups)

    return min(heights, key=lambda height: (covering(height) > 0.04 * len(groups) and covering(height), heights.index(height)))


def write(file, inverted, effect, words, size, duration, areas=(), subject=(), frame=None, busy=(), matrix="TV.709", joins=()):
    """Write the subtitle file of an animated style, and the `inverted` one for letters that invert the picture.

    `areas` are the windows of the clip: the text follows them. `subject` is what the picture shows, as
    (seconds of the clip, face, bands, light, edges): the text stays off it. `frame` is the place of the picture in the clip,
    `busy` what the title and the logo take, as (start, end, box), and `matrix` how the video writes its colours: without it, they come out wrong.
    `joins` are the moments when one piece of the source gives way to another: no text stays over them.
    Return the moments when the picture is grey.
    """
    style = import_module(f"{__name__}.{effect.style}")
    used, (width, height), strong = font(tuple(style.FONT)), size, set(effect.strong)
    words = [replace(word, strong=word.id in strong) for word in words]
    head = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 2", f"YCbCr Matrix: {matrix}",
             "ScaledBorderAndShadow: yes", "Kerning: yes", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic,"
             " Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL,"
             " MarginR, MarginV, Encoding",
             f"Style: Animated,{used.name},100,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
             "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    rules = {**GROUPING, **getattr(style, "GROUP", {})}
    rules["words"], rules["asked"] = effect.words or rules["words"], effect.words
    rules["in_window"] = effect.words or min(rules["words"], IN_WINDOW["words"])
    last, text, under, grey = None, [], [], []
    groups = planned(style, words, rules, duration, areas) if hasattr(style, "plan") else (
        Group(*group) for group in grouped(words, rules, duration, areas))
    groups = [replace(group, end=min([group.end, *(join for join in joins if join > group.start)])) for group in groups]
    steady = None if effect.position or not hasattr(style, "STEADY") else _steady(style.STEADY, groups, subject)
    for number, group in enumerate(groups):
        area = _area(areas, group.start)
        window, place = area and area[2], (0, 0, width, height) if area or not frame else frame
        room = (place[2] - place[0]) * (1 - 2 * SIDE)
        usual = steady or (style.position(group.words) if hasattr(style, "position") else style.POSITION)
        usual = (place[1] + usual * (place[3] - place[1])) / height
        seen = Seen(subject, group.start, group.end, width, height, busy)
        scene = Scene(group.words, group.start, group.end, width, height, effect.position or (window.captions if window else usual),
                      effect.size, effect.color or style.COLOR, effect.accent or style.ACCENT, used,
                      effect.line, IN_WINDOW["line"] if window else None, min(room, window.room) if window else room,
                      (place[0] + place[2]) / 2, number, seen.beside, place, group.kind, group.look)
        if effect.position or steady:
            pieces = list(style.draw(scene))
        else:
            pieces, last = clear(style, scene, seen, last)
        for piece in [*_behind(effect.background or getattr(style, "BACKGROUND", "none"), pieces, used), *pieces]:
            if isinstance(piece, Grey):
                grey.append((piece.start, piece.end))
            elif piece.start < piece.end:
                plain = piece.box or piece.shape or piece.inverted or not piece.halo
                (under if piece.inverted else text).extend(_line(item, used) for item in ([piece] if plain else [_halo(piece), piece]))
    file.write_text("\n".join(head + text) + "\n", encoding="utf-8")
    if under:
        inverted.write_text("\n".join(head + under) + "\n", encoding="utf-8")
    return grey
