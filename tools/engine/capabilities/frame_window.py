from . import capability
from .frame_card import Corners
from ..crops import crop
from ..errors import EngineError
from ..graph import escaped
from ..settings import Choice, Moving, Number, Several
from ..windows import WINDOWS


@capability("frame.window")
class FrameWindow:
    """Show the source inside a shape, on a black 1080x1920 picture."""
    shape: Choice(*WINDOWS)
    size: Several(Number(whole=True, least=2), 2, help="Width and height taken in the source for each picture of the shape.")
    positions: Several(Several(Moving(), 2), least=1, help="For each picture: left edge, then top edge, in the source.")
    cover: Corners("Picture with the holes of the shape. Drawn when it is absent.") = None

    def compile(self, graph):
        panels = WINDOWS[self.shape].panels
        if len(self.positions) != len(panels):
            raise EngineError("invalid_setting", f"{self.shape} needs {len(panels)} positions", setting="positions")
        if not self.cover:
            raise EngineError("not_prepared", "The shape of the window is not drawn: use tools.render")
        shown = None
        for (left, top, width, height), position in zip(panels, self.positions):
            picture = f"{graph.source()}{crop(*self.size, *position)},scale={width}:{height}:flags=bicubic,setsar=1"
            result = graph.label("window")
            if shown is None:
                graph.add(f"{picture},pad=1080:1920:{left}:{top}:color=black{result}")
            else:
                panel = graph.label("panel")
                graph.add(f"{picture}{panel}")
                graph.add(f"{shown}{panel}overlay={left}:{top}{result}")
            shown = result
        cover = graph.label("cover")
        graph.add(f"movie='{escaped(self.cover)}'{cover}")
        graph.picture(f"{shown}{cover}overlay=0:0", "framed")
