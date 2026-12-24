"""Animated caption styles. One Python file per style in tools/caption_styles: adding a file there is enough."""
import ast
from pathlib import Path

from .errors import EngineError
from .settings import Text

FOLDER = Path(__file__).resolve().parents[1] / "caption_styles"


def names():
    return sorted(path.stem for path in FOLDER.glob("*.py") if not path.stem.startswith("_"))


def description(name):
    """First line of the file, read without running it."""
    return (ast.get_docstring(ast.parse((FOLDER / f"{name}.py").read_text(encoding="utf-8"))) or name).splitlines()[0]


class CaptionStyle(Text):
    """Name of an animated caption style."""
    name = "caption_style"

    def read(self, value):
        value = super().read(value)
        if value not in names():
            raise EngineError("invalid_setting", f"No animated caption style is named « {value} »", setting="style",
                              allowed=names())
        return value

    def describe(self):
        return {**super().describe(), "choices": {name: description(name) for name in names()}}
