from . import capability
from .frame_split import CROP, POSITION, stack
from ..crops import crop
from ..settings import Moving, Number, PassageSpan, Several


@capability("frame.solo_duo")
class SoloDuo:
    """Follow one person, and show two people one above the other during the `duo` intervals."""
    solo_size: Several(Number(whole=True, least=2), 2, help="Width and height taken in the source for one person.")
    solo_x: Moving("Left edge in the source.")
    duo: Several(PassageSpan())
    duo_size: CROP
    top: POSITION
    bottom: POSITION

    def compile(self, graph):
        branches = [graph.label(name) for name in ("for_solo", "for_top", "for_bottom")]
        graph.add(f"{graph.source()}split=3{''.join(branches)}")
        solo = graph.label("solo")
        graph.add(f"{branches[0]}{crop(*self.solo_size, self.solo_x)},scale=1080:1920:flags=bicubic{solo}")
        stack(graph, *branches[1:], self.duo_size, self.top, self.bottom, "duo")
        when = "+".join(f"between(t,{start:.3f},{end:.3f})" for start, end in self.duo)
        graph.picture(f"{solo}{graph.video}overlay=0:0:enable='{when}'", "framed")
