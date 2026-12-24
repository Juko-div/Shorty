"""Windows of the clip: black everywhere, and the source inside one or several shapes. One entry is one format."""
from dataclasses import dataclass


@dataclass(frozen=True)
class Window:
    help: str
    panels: tuple               # (left, top, width, height) of each picture, in the 1080x1920 clip. All the same size.
    captions: float             # Height of the middle of animated captions, from 0 to 1.
    outline: str = "rounded"    # How the shape is drawn, in tools/window_covers.py.
    zoom: float = 1.0           # Part of the height of the source that is shown.
    looks: tuple = (0.15,)      # For each panel, where it looks in the height left over: 0 is the top, 1 the bottom.
    room: int = 930             # Width that captions can take, in pixels.
    slices: bool = False        # The pictures are parts of a single one, cut by the gaps.
    aim: float = 0.5            # Where the person stands in the width of the picture.


def _centred(ratio, width=930):
    height = round(width / ratio / 2) * 2
    return ((1080 - width) // 2, (1920 - height) // 2, width, height),


THREE = ((75, 152, 930, 525), (75, 697, 930, 525), (75, 1242, 930, 525))
WINDOWS = {
    "window_3x4": Window("Tall 3:4 window.", _centred(3 / 4), 0.74),
    "window_1x1": Window("Square window.", _centred(1), 0.8),
    "window_4x3": Window("4:3 window, like an old television.", _centred(4 / 3), 0.76),
    "window_16x9": Window("16:9 window. A usual video stays whole.", _centred(16 / 9), 0.72),
    "window_cinema": Window("Wide 2.39:1 cinema window.", _centred(2.39), 0.69, looks=(0.1,)),
    "window_ultrawide": Window("Very thin 5120x1080 strip, from edge to edge.", _centred(5120 / 1080, 1080), 0.65, "plain",
                               looks=(0.12,)),
    "window_stack2": Window("Two pictures, one above the other.", ((75, 250, 930, 698), (75, 972, 930, 698)), 0.5,
                            zoom=0.55, looks=(0.0, 1.0)),
    "window_stack3": Window("Three heads, one above the other: a person, the one who answers, then the first again. "
                            "The same head three times when only one person is visible.", THREE, 0.637,
                            zoom=0.5, looks=(0.0, 0.0, 0.0)),
    "window_slices": Window("One single picture cut in three.", THREE, 0.637, slices=True, looks=(0.0, 0.0, 0.0)),
    "window_side": Window("Two pictures side by side.", ((75, 560, 455, 800), (550, 560, 455, 800)), 0.79,
                          zoom=0.58, looks=(0.0, 1.0)),
    "window_circle": Window("Round window with soft edges, like a fisheye lens.", ((50, 470, 980, 980),), 0.82, "circle"),
    "window_film": Window("Instant photo on its white paper.", ((138, 291, 804, 1072),), 0.64, "film", room=720),
    "window_keyhole": Window("Seen through a keyhole.", ((180, 400, 720, 1120),), 0.85, "keyhole"),
    "window_arch": Window("Seen through a small arched hole at floor level.", ((100, 490, 880, 930),), 0.81, "arch"),
    "window_binoculars": Window("Seen through binoculars.", ((70, 670, 940, 580),), 0.72, "binoculars", zoom=0.85, aim=0.72),
}
