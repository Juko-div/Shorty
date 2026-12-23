from . import capability
from .captions_ass import HIDDEN, ass_filter, shown_except
from ..settings import File, Number, Several


@capability("captions.difference")
class DifferenceCaptions:
    """Invert the picture under the letters."""
    file: File("ASS file, timed from the start of the clip. It does not follow the cut.")
    size: Several(Number(whole=True, least=2), 2, help="Width and height of the clip.") = (1080, 1920)
    fonts: File("Folder of the fonts.") = None
    hidden: HIDDEN = ()

    def compile(self, graph):
        under = graph.video
        letters, picture = graph.label("letters"), graph.label("picture")
        graph.add(f"color=c=black:s={self.size[0]}x{self.size[1]}:r=30:d={graph.duration:.3f},"
                  f"{ass_filter(self.file, self.fonts)},format=gbrp{letters}")
        graph.add(f"{under}format=gbrp{picture}")
        graph.picture(f"{picture}{letters}blend=all_mode=difference{shown_except(self.hidden)}", "with_captions")
