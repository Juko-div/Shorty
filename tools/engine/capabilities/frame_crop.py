from . import capability
from ..crops import crop
from ..settings import Flag, Moving, Number, Several


@capability("frame.crop")
class Crop:
    """Fill `size` with a part of the source. `x` is a number, or shots when the frame moves.

    With `bars`, the result is centred in a black 1080x1920 picture.
    """
    width: Number(whole=True, least=2, help="Width taken in the source.")
    height: Number(whole=True, least=2, help="Height taken in the source.")
    x: Moving("Left edge in the source.")
    y: Moving("Top edge in the source.") = 0
    size: Several(Number(whole=True, least=2), 2, help="Width and height of the result.") = (1080, 1920)
    bars: Flag() = False

    def compile(self, graph):
        width, height = self.size
        bars = f",pad=1080:1920:{(1080 - width) // 2}:{(1920 - height) // 2}:color=black" if self.bars else ""
        graph.picture(f"{graph.source()}{crop(self.width, self.height, self.x, self.y)},"
                      f"scale={width}:{height}:flags=bicubic{bars}", "framed")
