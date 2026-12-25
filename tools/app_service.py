"""Answer the desktop application: one JSON request per line, one JSON answer per line. It stays open between requests.

Every answer comes from the code of Shorty. A style added to tools/caption_styles appears here without any change.
"""
import json
import re
import sys
import tempfile
from functools import lru_cache
from pathlib import Path

from tools import caption_styles as drawing
from tools.engine import caption_styles
from tools.engine.capabilities import node
from tools.engine.errors import EngineError

PACE, SPOKEN = 0.34, 0.3  # Seconds from one word to the next, and seconds to say one, in a preview.
SIZE = (1080, 1920)
LONGEST = 200  # Letters of a sentence to preview.


@lru_cache(maxsize=1)
def _files():
    """Name of each font for the subtitle engine, and its file."""
    found = {}
    for path in sorted(drawing.FONTS.iterdir()):
        if path.suffix.lower() in (".ttf", ".otf"):
            found.setdefault(drawing.font((path.name,)).name, path.name)
    return found


def styles():
    """The animated caption styles, in the words of their files."""
    return [{"name": name, "description": caption_styles.description(name)} for name in caption_styles.names()]


def captions(style, text, strong=()):
    """The real subtitle file of a style for a sentence, with the fonts that it needs."""
    if style not in caption_styles.names():
        raise EngineError("invalid_setting", f"No animated caption style is named « {style} »", setting="style")
    said = str(text)[:LONGEST].split()
    words = [drawing.Word(f"w{rank}", word, rank * PACE, rank * PACE + SPOKEN) for rank, word in enumerate(said)]
    duration = len(words) * PACE + 1.0
    effect = node("captions.animated", style=style, strong=tuple(f"w{rank}" for rank in strong if rank in range(len(words))))
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "preview.ass"
        drawing.write(file, effect, words, SIZE, duration)
        content = file.read_text(encoding="utf-8")
    names = dict.fromkeys(re.findall(r"\\fn([^\\}]+)", content))
    return {"ass": content, "duration": duration, "fonts": [_files()[name] for name in names if name in _files()]}


REQUESTS = {"styles": styles, "captions": captions}


def answer(line):
    try:
        request = json.loads(line)
        return {"resultat": REQUESTS[request.pop("demande")](**request)}
    except Exception as error:  # The application shows the reason, and the service stays open.
        return {"erreur": f"{type(error).__name__} : {error}"}


def main():
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        print(json.dumps(answer(line), ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
