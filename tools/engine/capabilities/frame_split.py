from . import capability
from ..crops import crop
from ..settings import Moving, Number, Several

CROP = Several(Number(whole=True, least=2), 2, help="Width and height taken in the source for each person.")
POSITION = Several(Moving(), 2, help="Left edge, then top edge, in the source.")


def stack(graph, top_source, bottom_source, size, top, bottom, name):
    """Write two crops of the same size, one above the other."""
    streams = graph.label("top"), graph.label("bottom")
    for source, position, stream in zip((top_source, bottom_source), (top, bottom), streams):
        graph.add(f"{source}{crop(*size, *position)},scale=1080:960:flags=bicubic{stream}")
    graph.picture(f"{''.join(streams)}vstack=inputs=2", name)


@capability("frame.split")
class Split:
    """Two people, one above the other. Each has a position (x, y), whose values can be shots."""
    size: CROP
    top: POSITION
    bottom: POSITION

    def compile(self, graph):
        source = graph.source()
        stack(graph, source, source, self.size, self.top, self.bottom, "framed")
