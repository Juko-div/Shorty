"""Sounds and colour tables kept in files, and how colours are changed."""
import json
from difflib import get_close_matches
from functools import lru_cache
from pathlib import Path

from .errors import EngineError
from .settings import Text

AUDIO = Path(__file__).resolve().parents[2] / "assets" / "audio"


@lru_cache(maxsize=1)
def sounds():
    """Sounds by name. `hit` is the moment of the file that falls on the word, `level` its loudest part in dB."""
    return json.loads((AUDIO / "sounds.json").read_text(encoding="utf-8"))


def in_rgb(filters):
    """Change colours in RGB and come back with the same conversion, or every hue would move a little."""
    return f"scale=in_color_matrix=bt709,format=gbrp,{filters},scale=out_color_matrix=bt709,format=yuv420p"


class Sound(Text):
    """Name of a sound of the library."""
    name = "sound"

    def read(self, value):
        value = super().read(value)
        if value not in sounds():
            words = value.lower().replace(" ", "_")
            near = [name for name in sounds() if words in name or words in sounds()[name]["use"]]
            near += get_close_matches(words, sounds(), 5, 0.5)
            raise EngineError("unknown_sound", f"No sound is named « {value} ». List them with the command sounds",
                              sound=value, allowed=list(dict.fromkeys(near))[:10])
        return value


def check_lut(path):
    """Refuse a colour table that FFmpeg could not read, with a clear reason."""
    file = Path(path)
    if not file.is_file():
        raise EngineError("missing_file", f"Colour table not found: {path}", file=str(path))
    size, rows = None, 0
    try:
        for line in file.read_text(encoding="utf-8-sig").splitlines():
            words = line.split()
            if not words or words[0].startswith("#"):
                continue
            if words[0] == "LUT_3D_SIZE":
                size = int(words[1])
            elif words[0][0].isdigit() or words[0][0] in "-+.":
                if len([float(word) for word in words]) != 3:
                    raise ValueError("a line does not hold three numbers")
                rows += 1
        if size is None or not 2 <= size <= 128 or rows != size ** 3:
            raise ValueError(f"expected LUT_3D_SIZE and that number cubed of lines, got {size} and {rows}")
    except (ValueError, IndexError, OSError) as error:
        raise EngineError("unreadable_file", f"{file.name} is not a 3D .cube colour table: {error}", file=str(path)) from None
