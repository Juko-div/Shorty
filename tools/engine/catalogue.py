"""What an author can write in a montage, read from the code of the effects."""
from .capabilities import describe, known
from .errors import CODES
from .montage import FIELDS, MANDATORY
from .settings import WORD, Kind

TIMES = {
    "instant": "A moment of the clip. Either a number of seconds from its start, or "
               '{"word": "w12", "edge": "start" or "end", "offset": seconds}, which follows a word of the montage, or '
               '{"from": "start" or "end", "offset": seconds}, which follows an end of the clip. `edge` and `offset` '
               "are optional.",
    "span": "Two instants, [start, end].",
    "word": "The id of a word of the montage. When the cut leaves this word out, what follows it disappears.",
    "passage_time": "Seconds from the start of the first cut. Used for what is seen in the source: it slides with the cut.",
    "passage_span": "Two passage times, [start, end].",
    "length": "Pixels, or a simple calculation in a string, such as \"W/10\".",
    "position": "Pixels of the source, or a list of shots. [start, end, position] holds one position, "
                "[start, end, from, to] slides. Starts and ends are passage times.",
}
EXAMPLE = {
    "source": "input/interview.mp4", "start": 12.0, "duration": 6.0,
    "nodes": [
        {"type": "frame.blur"},
        {"type": "image.exposure", "stops": 0.2},
        {"type": "captions.written", "template": "simple", "layout": "blur"},
        {"type": "audio.bleep", "words": ["w1"], "sound": "sine"},
        {"type": "audio.loudness"},
        {"type": "audio.fades"},
    ],
    "words": [{"id": "w0", "text": "Holy", "start": 12.3, "end": 12.6}, {"id": "w1", "text": "shit!", "start": 12.6, "end": 13.0}],
    "language": "en",
}


def catalogue():
    """Everything needed to write a montage without reading the code."""
    fields = {}
    for name, kind in FIELDS.items():
        fields[name] = {**Kind.describe(kind), **({"required": True} if name in MANDATORY else {})}
    fields["words"]["items"] = WORD.describe()
    return {"montage": fields, "times": TIMES, "effects": [describe(effect) for _, effect in sorted(known().items())],
            "errors": CODES, "example": EXAMPLE}
