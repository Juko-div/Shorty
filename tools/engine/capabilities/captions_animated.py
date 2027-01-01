import re

from . import capability
from .captions_ass import HIDDEN, LAYOUT
from ..caption_styles import CaptionStyle
from ..errors import EngineError
from ..settings import Choice, Flag, Number, Prepared, Several, Text, WordId


class Colour(Text):
    name = "color"

    def read(self, value):
        if not re.fullmatch(r"#[0-9a-fA-F]{6}", super().read(value)):
            raise ValueError("expected a colour such as #FFCC00")
        return value


class Seen(Prepared):
    """What was seen at some moments of the source."""

    def place(self, value, clock):
        if not clock.parts:
            return value
        timed = [(clock.passage(source), seen) for source, *seen in value]
        return tuple((part.slide(time), *seen) for part in clock.parts for time, seen in timed if part.left <= time < part.right)


@capability("captions.animated")
class AnimatedCaptions:
    """Animated captions, a few words at a time. They come from the words of the montage and follow the cut."""
    style: CaptionStyle("Name of a style.")
    layout: LAYOUT = "full"
    position: Number(0.05, 0.95, help="Height of the middle of the text: 0 is the top, 1 the bottom. Leave it out: Shorty keeps the text off the person or the face.") = None
    size: Number(0.4, 2.0, help="1 is the size of the style. The text always stays inside the picture.") = 1.0
    line: Number(1, 8, whole=True, help="Most words on one line. By default that of the style, never more than 3 in a window.") = None
    words: Number(1, 12, whole=True, help="Most words shown together. By default that of the style, never more than 6 in a window.") = None
    color: Colour("Colour of the text. By default that of the style.") = None
    accent: Colour("Colour of the words that stand out. By default that of the style.") = None
    background: Choice("none", "box", "shadow", help="What is laid behind the words: a dark box with round corners, or a wide soft shadow. By default that of the style.") = None
    strong: Several(WordId(), help="Words that stand out. By default the style decides.") = ()
    masked: Flag("Hide swear words behind stars.") = False
    hidden: HIDDEN = ()
    subject: Seen("Where the person stands, in seconds of the source.") = ()
    framed: Prepared("The framing seen when `subject` was measured.") = None

    def arrange(self, clock):  # A cut that removes every strong word keeps the captions.
        return self

    def compile(self, graph):
        raise EngineError("not_prepared", "Animated captions need a file: use tools.render")
