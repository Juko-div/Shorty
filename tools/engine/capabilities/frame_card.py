from . import capability
from ..crops import crop
from ..errors import EngineError
from ..graph import escaped
from ..settings import File, Moving, Number


class Corners(File):
    def files(self, value):
        return ()  # The renderer draws it again when it is absent.


@capability("frame.card")
class Card:
    """A square of the source with rounded corners, on a black 1080x1920 picture."""
    crop_size: Number(whole=True, least=2, help="Side of the square, in pixels of the source.")
    mask: Corners("Greyscale picture of the corners, 1000x1000. Drawn when it is absent.") = None
    x: Moving("Left edge of the square in the source.") = 0
    y: Moving("Top edge of the square in the source.") = 0
    size: Number(whole=True, least=2, most=1080) = 1000
    top: Number(whole=True, least=0, help="Height of the card in the clip. 520 leaves room for a title.") = 460
    fps: Number(least=1) = None

    def compile(self, graph):
        if not self.mask:
            raise EngineError("not_prepared", "The corners of the card are not drawn: use tools.render")
        square, corners, card, back = map(graph.label, ("square", "corners", "card", "back"))
        graph.add(f"{graph.source()}{crop(self.crop_size, self.crop_size, self.x, self.y)},"
                  f"scale={self.size}:{self.size}:flags=bicubic{square}")
        graph.add(f"movie='{escaped(self.mask)}'{corners}")
        graph.add(f"{square}{corners}alphamerge{card}")
        graph.add(f"color=c=black:s=1080x1920{f':r={self.fps}' if self.fps else ''}{back}")
        graph.picture(f"{back}{card}overlay={(1080 - self.size) // 2}:{self.top}", "framed")
