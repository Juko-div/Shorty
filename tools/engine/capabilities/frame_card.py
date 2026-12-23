from typing import Any, Optional

from . import capability
from ..crops import crop
from ..graph import escaped


@capability("frame.card")
class Card:
    """A square of the source with rounded corners, on a black 1080x1920 picture. `mask` draws the corners."""
    mask: str
    crop_size: int
    x: Any = 0
    y: int = 0
    size: int = 1000
    top: int = 460
    fps: Optional[float] = None

    def compile(self, graph):
        square, corners, card, back = map(graph.label, ("square", "corners", "card", "back"))
        graph.add(f"{graph.source()}{crop(self.crop_size, self.crop_size, self.x, self.y)},"
                  f"scale={self.size}:{self.size}:flags=bicubic{square}")
        graph.add(f"movie='{escaped(self.mask)}'{corners}")
        graph.add(f"{square}{corners}alphamerge{card}")
        graph.add(f"color=c=black:s=1080x1920{f':r={self.fps}' if self.fps else ''}{back}")
        graph.picture(f"{back}{card}overlay={(1080 - self.size) // 2}:{self.top}", "framed")
