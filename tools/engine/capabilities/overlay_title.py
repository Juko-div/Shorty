from typing import Optional

from . import capability


@capability("overlay.title")
class Title:
    """Lay a transparent picture, as large as the clip, over the picture. Without an end it stays."""
    file: str
    end: Optional[float] = None

    def compile(self, graph):
        under, title = graph.video, graph.input("-loop", 1, "-i", self.file)
        when = f"enable='between(t,0,{self.end:.2f})':" if self.end else ""
        graph.picture(f"{under}[{title}:v]overlay=0:0:{when}shortest=1", "with_title")
