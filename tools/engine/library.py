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
    found = {}
    for name in ("sounds.json", "sounds.local.json"):  # The second one lists the sounds that only this computer has.
        if (AUDIO / name).is_file():
            found.update(json.loads((AUDIO / name).read_text(encoding="utf-8")))
    return found


def in_rgb(filters, matrix):
    """Change colours in RGB and come back with the matrix of the source, or every hue would move a little."""
    return f"scale=in_color_matrix={matrix},format=gbrp,{filters},scale=out_color_matrix={matrix},format=yuv420p"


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
        content = file.read_bytes()
        if file.suffix.lower() != ".cube" or content.startswith(b"\xef\xbb\xbf"):
            raise ValueError("expected a file named .cube, saved without a byte order mark")
        for line in content.decode("latin-1").splitlines():
            words = line.split()
            if not words or words[0].startswith("#"):
                continue
            if line.startswith("LUT_3D_SIZE"):
                size = int(words[1])
            elif words[0][0].isdigit() or words[0][0] in "-+.":
                if len([float(word) for word in words]) != 3:
                    raise ValueError("a line does not hold three numbers")
                rows += 1
        if size is None or not 2 <= size <= 128 or rows != size ** 3:
            raise ValueError(f"expected LUT_3D_SIZE and that number cubed of lines, got {size} and {rows}")
    except (ValueError, IndexError, OSError) as error:
        raise EngineError("unreadable_file", f"{file.name} is not a 3D .cube colour table: {error}", file=str(path)) from None
