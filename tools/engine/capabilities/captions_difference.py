from typing import Optional

from . import capability
from .captions_ass import ass_filter, shown_except


@capability("captions.difference")
class DifferenceCaptions:
    """Invert the picture under the letters."""
    file: str
    size: tuple
    duration: float
    fonts: Optional[str] = None
    hidden: tuple = ()

    def compile(self, graph):
        under = graph.video
        letters, picture = graph.label("letters"), graph.label("picture")
        graph.add(f"color=c=black:s={self.size[0]}x{self.size[1]}:r=30:d={self.duration:.3f},"
                  f"{ass_filter(self.file, self.fonts)},format=gbrp{letters}")
        graph.add(f"{under}format=gbrp{picture}")
        graph.picture(f"{picture}{letters}blend=all_mode=difference{shown_except(self.hidden)}", "with_captions")
