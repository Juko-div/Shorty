from . import capability
from .captions_written import LAYOUT
from ..errors import EngineError
from ..settings import File, Flag, Instant, Number, Several, Text


@capability("overlay.title")
class Title:
    """Write a title at the top of the clip, or lay a transparent PNG as large as the clip.

    Give `text` or `file`, not both. The other settings only change a written title.
    """
    text: Text("Words of the title.") = None
    layout: LAYOUT = "full"
    guest: Text("Name of the guest, shown in a badge.") = None
    keywords: Several(Text(), help="Words of the title to colour.") = None
    font: File("Another font file.") = None
    file: File("PNG to lay instead of a written title.") = None
    top: Number(0, 0.9, help="Height where it starts, for a tall clip: 0 is the top. Without it, Shorty keeps it off the faces.") = None
    end: Instant("When it disappears. Without it, the title stays.") = None
    alone: Flag("The captions wait until the title is gone. It needs an end.") = False

    def check(self):
        if bool(self.text) == bool(self.file):
            raise ValueError("give `text` or `file`, one of them")

    def arrange(self, clock):
        return None if self.end == 0 else self

    def compile(self, graph):
        if not self.file:
            raise EngineError("not_prepared", "The title is not drawn: use tools.render")
        under, title = graph.video, graph.input("-loop", 1, "-i", self.file)
        when = f"enable='between(t,0,{self.end:.2f})':" if self.end is not None else ""
        graph.picture(f"{under}[{title}:v]overlay=0:0:{when}shortest=1", "with_title")
