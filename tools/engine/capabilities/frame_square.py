from . import capability
from ..settings import Flag


@capability("frame.square")
class Square:
    """Show the whole source in 1080x1080, over a dark blurred copy or between black bars."""
    bars: Flag("Black bars.") = False

    def compile(self, graph):
        source = graph.source()
        if self.bars:
            graph.picture(f"{source}scale=1080:-2:flags=bicubic,pad=1080:1080:0:(1080-ih)/2:color=black", "framed")
            return
        first, second, back, front = map(graph.label, ("first", "second", "back", "front"))
        graph.add(f"{source}split=2{first}{second}")
        graph.add(f"{first}scale=1080:1080:force_original_aspect_ratio=increase,crop=1080:1080,"
                  f"boxblur=35:5,eq=brightness=-0.35:contrast=0.85{back}")
        graph.add(f"{second}scale=1080:-2:flags=bicubic{front}")
        graph.picture(f"{back}{front}overlay=0:(1080-h)/2", "framed")
