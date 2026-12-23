from . import capability
from ..settings import File, Instant


@capability("overlay.title")
class Title:
    """Lay a transparent PNG, as large as the clip, over the picture."""
    file: File()
    end: Instant("When it disappears. Without it, the title stays.") = None

    def arrange(self, clock):
        return None if self.end == 0 else self

    def compile(self, graph):
        under, title = graph.video, graph.input("-loop", 1, "-i", self.file)
        when = f"enable='between(t,0,{self.end:.2f})':" if self.end is not None else ""
        graph.picture(f"{under}[{title}:v]overlay=0:0:{when}shortest=1", "with_title")
