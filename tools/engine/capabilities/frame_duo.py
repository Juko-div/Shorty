import re

from . import capability
from ..settings import Number, Several, Text

AREA = Several(Number(least=0, whole=True), 4, help="Part of the source: left edge, top edge, width and height.")


@capability("frame.duo")
class Duo:
    """Two parts of the source that an author chose, one above the other, with a coloured band between them.

    « frame.split » is simpler when both people need the same size and no band.
    """
    top: AREA
    bottom: AREA
    gap: Number(least=0, most=1916, whole=True, help="Height of the band, a multiple of 4.") = 0
    source_size: Several(Number(whole=True, least=2), 2, help="Width and height of the source, to check the areas.") = None
    background: Text("Colour of the band, such as 201721.") = "000000"

    def check(self):
        if self.gap % 4:
            raise ValueError("the gap must be a multiple of 4")
        if not re.fullmatch("[0-9A-Fa-f]{6}", self.background):
            raise ValueError("the background is six hexadecimal digits")
        if any(value % 2 for value in (*self.top, *self.bottom)) or 0 in (*self.top[2:], *self.bottom[2:]):
            raise ValueError("the areas need even numbers and a size")

        if self.source_size:
            for x, y, width, height in (self.top, self.bottom):
                if x + width > self.source_size[0] or y + height > self.source_size[1]:
                    raise ValueError(f"an area leaves the source, which is {self.source_size[0]}x{self.source_size[1]}")

    def compile(self, graph):
        height, source = (1920 - self.gap) // 2, graph.source()
        first, second, above, below = map(graph.label, ("first", "second", "above", "below"))
        graph.add(f"{source}split=2{first}{second}")
        for (x, y, width, high), stream, result, band in (
                (self.top, first, above, f",pad=1080:{height + self.gap}:0:0:color=0x{self.background}"), (self.bottom, second, below, "")):
            graph.add(f"{stream}crop={width}:{high}:{x}:{y},scale=1080:{height}:flags=bicubic,setsar=1{band}{result}")
        graph.picture(f"{above}{below}vstack", "framed")
