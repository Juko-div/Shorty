"""What every animated style shares: words in groups, measured fonts, and the subtitle file.

A style is one file of this folder. Its first line describes it. It defines:
- FONT: font files of assets/fonts, by order of preference;
- COLOR and ACCENT: #RRGGBB;
- POSITION: height of the middle of the text, from 0 to 1;
- GROUP: changes to GROUPING, when needed;
- draw(scene): yield the Pieces of one group of words.
"""
import struct
from dataclasses import dataclass, replace
from functools import lru_cache
from importlib import import_module
from pathlib import Path

from PIL import ImageFont

from tools.engine.errors import EngineError
from tools.subtitles import format_ass_time

FONTS = Path(__file__).resolve().parents[2] / "assets" / "fonts"
GROUPING = {"words": 4, "letters": 24, "pause": 0.5, "hold": 0.4}
SIDE = 0.07  # Part of the width kept free on each side.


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
    layer: int = 0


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

    @property
    def room(self):
        return self.width * (1 - 2 * SIDE)

    def fitted(self, text, size):
        """The size, reduced when the text would leave the picture."""
        return min(size, size * self.room / max(1.0, self.font.width(text, size)))

    def top(self, height):
        """Where a block of this height starts, so that its middle is at the asked position and it stays inside."""
        margin = self.height * 0.04
        return max(margin, min(self.position * self.height - height / 2, self.height - margin - height))


def grouped(words, rules, duration):
    """Words said together. A group stays until the next one, or a little after its last word."""
    found = []
    for word in words:
        last = found[-1] if found else None
        full = last and not (word.strong and last[-1].strong) and (  # Strong words that follow each other stay together.
            len(last) >= rules["words"] or sum(len(item.text) + 1 for item in last) + len(word.text) > rules["letters"])
        if (last is None or full or word.segment != last[-1].segment or word.start - last[-1].end > rules["pause"]
                or last[-1].text[-1:] in ".!?…"):
            found.append([])
        found[-1].append(word)
    for index, group in enumerate(found):
        following = found[index + 1][0].start if index + 1 < len(found) else duration
        end = min(duration, following, group[-1].end + rules["hold"])
        if group[0].start < end:
            yield tuple(group), group[0].start, end


def _color(value):
    return f"&H{value[5:7]}{value[3:5]}{value[1:3]}&".upper()


def _line(piece, used):
    text = piece.text.replace("\\", "＼").replace("{", "｛").replace("}", "｝")
    tags = rf"\an5\pos({piece.x:.1f},{piece.y:.1f})\fs{piece.size * used.ratio:.1f}\1c{_color(piece.color)}{piece.tags}"
    return (f"Dialogue: {piece.layer},{format_ass_time(piece.start)},{format_ass_time(piece.end)},Animated,,0,0,0,,"
            f"{{{tags}}}{text}")


def write(file, effect, words, size, duration):
    """Write the subtitle file of an animated style."""
    style = import_module(f"{__name__}.{effect.style}")
    used, (width, height), strong = font(tuple(style.FONT)), size, set(effect.strong)
    words = [replace(word, strong=word.id in strong) for word in words]
    lines = ["[Script Info]", "ScriptType: v4.00+", f"PlayResX: {width}", f"PlayResY: {height}", "WrapStyle: 2",
             "ScaledBorderAndShadow: yes", "Kerning: yes", "[V4+ Styles]",
             "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, Bold, Italic,"
             " Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, Outline, Shadow, Alignment, MarginL,"
             " MarginR, MarginV, Encoding",
             f"Style: Animated,{used.name},100,&H00FFFFFF,&H00FFFFFF,&H00000000,&H00000000,0,0,0,0,100,100,0,0,1,0,0,5,0,0,0,1",
             "[Events]", "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text"]
    for group, start, end in grouped(words, {**GROUPING, **getattr(style, "GROUP", {})}, duration):
        scene = Scene(group, start, end, width, height, effect.position or style.POSITION, effect.size,
                      effect.color or style.COLOR, effect.accent or style.ACCENT, used)
        lines += [_line(piece, used) for piece in style.draw(scene) if piece.start < piece.end]
    file.write_text("\n".join(lines) + "\n", encoding="utf-8")
