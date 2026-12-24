from . import capability
from .frame_card import Corners
from ..crops import crop
from ..errors import EngineError
from ..graph import escaped
from ..settings import Choice, Moving, Number, Several, Span
from ..windows import WINDOWS


@capability("frame.window")
class FrameWindow:
    """Show the source inside a shape, on a black 1080x1920 picture. For the whole clip, or for a few moments only.

    With `during`, the framing of the clip comes back after each moment. A clip can hold several windows.
    """
    shape: Choice(*WINDOWS)
    during: Several(Span(), help="When it shows, such as [[{\"word\": \"w12\"}, {\"word\": \"w20\"}]]. The whole clip when it is absent.") = ()
    size: Several(Number(whole=True, least=2), 2, help="Width and height taken in the source for each picture. "
                  "Leave it out: Shorty follows the people.") = None
    positions: Several(Several(Moving(), 2), least=1, help="For each picture: left edge, then top edge, in the source. "
                       "Leave it out: Shorty follows the people.") = None
    cover: Corners("Picture with the holes of the shape. Drawn when it is absent.") = None

    def check(self):
        if (self.size is None) != (self.positions is None):
            raise ValueError("size and positions go together")
        if self.positions and len(self.positions) != len(WINDOWS[self.shape].panels):
            raise ValueError(f"{self.shape} needs {len(WINDOWS[self.shape].panels)} positions")

    def compile(self, graph):
        if not self.cover or not self.positions:
            raise EngineError("not_prepared", "The window is not drawn or not framed yet: use the commands of Shorty")
        if not self.during:
            graph.picture(self._drawn(graph, graph.source()), "framed")
            return
        for start, end in self.during:
            under, moment, shown = graph.source(), graph.label("moment"), graph.label("moment_window")
            graph.add(f"{graph.original()}trim=start={start:.6f}:end={end:.6f}{moment}")
            graph.add(self._drawn(graph, moment) + shown)
            graph.picture(f"{under}{shown}overlay=eof_action=pass:enable='gte(t,{start:.6f})*lt(t,{end:.6f})'", "framed")

    def _drawn(self, graph, source):
        """Put each picture at its place on black, then the cover above. Return the last filter."""
        panels, shown = WINDOWS[self.shape].panels, None
        sources = [source] if len(panels) == 1 else [graph.label("branch") for _ in panels]
        if len(panels) > 1:
            graph.add(f"{source}split={len(panels)}{''.join(sources)}")
        for (left, top, width, height), position, branch in zip(panels, self.positions, sources):
            picture = f"{branch}{crop(*self.size, *position)},scale={width}:{height}:flags=bicubic,setsar=1"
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
        return f"{shown}{cover}overlay=0:0"
