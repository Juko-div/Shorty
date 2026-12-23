from . import capability


@capability("frame.vertical")
class Vertical:
    """Keep a source that is already vertical. `ready` means that it already has the size of the clip."""
    ready: bool = False

    def compile(self, graph):
        graph.picture(graph.source() + ("null" if self.ready else "scale=1080:1920:flags=bicubic"), "framed")
