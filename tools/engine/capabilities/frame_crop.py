from typing import Any

from . import capability
from ..crops import crop


@capability("frame.crop")
class Crop:
    """Fill `size` with a part of the source. `x` is a number, or shots when the frame moves.

    With `bars`, the result is centred in a black 1080x1920 picture.
    """
    width: int
    height: int
    x: Any
    y: int = 0
    size: tuple = (1080, 1920)
    bars: bool = False

    def compile(self, graph):
        width, height = self.size
        bars = f",pad=1080:1920:0:{(1920 - height) // 2}:color=black" if self.bars else ""
        graph.picture(f"{graph.source()}{crop(self.width, self.height, self.x, self.y)},"
                      f"scale={width}:{height}:flags=bicubic{bars}", "framed")
