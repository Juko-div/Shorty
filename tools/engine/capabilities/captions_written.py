from dataclasses import replace

from . import capability
from .captions_ass import HIDDEN
from ..errors import EngineError
from ..settings import WORD, Choice, Fields, Flag, Instant, PassageTime, Prepared, Several, Text

LAYOUT = Text("Layout of the clip, which sets the height of the text: full, blur, square, smart, card or crop_card_title.")
SPECIAL = Fields({"start": PassageTime(), "end": PassageTime(), "frame": Choice("panels", "typography")})


@capability("captions.written")
class WrittenCaptions:
    """Caption the words of the montage, a few at a time. They follow the cut."""
    template: Text("Name of a caption template.") = "simple"
    layout: LAYOUT = "full"
    masked: Flag("Hide swear words behind stars.") = False
    hidden: HIDDEN = ()
    special: Several(SPECIAL, help="Shots of « frame.shots » that show larger captions.") = ()
    corrected: Several(WORD, help="Words to write instead of those of the montage, in the same form.") = None
    until: Instant("Last moment when a word is captioned. By default the end of the clip.") = None
    files: Prepared() = ()

    def arrange(self, clock):
        if not clock.moved:
            return self
        inside = [{**shot, "start": max(0.0, shot["start"]), "end": min(clock.duration, shot["end"])}
                  for shot in self.special]
        return replace(self, special=tuple(shot for shot in inside if shot["start"] < shot["end"]))

    def compile(self, graph):
        raise EngineError("not_prepared", "Written captions need files: use tools.render")
