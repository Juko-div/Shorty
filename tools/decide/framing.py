"""Which part of the source is shown. Detectors run here, never during rendering."""
from typing import NamedTuple

from tools.decide import framer, windows
from tools.edit_plan import CARD_MODES, CARD_TITLE_MODES
from tools.engine.capabilities import node
from tools.engine.windows import WINDOWS
from tools.window_covers import rounded_card

TALL = 0.65  # Width divided by height: a source at most this wide is already a clip.
BARS_MODES = {"square_black", "square_blackbars"}
SQUARE_MODES = {"square", "1:1", "square_blur"} | BARS_MODES


# Decided without looking at the source: these stay right wherever the cut goes.
FIXED = {"native_vertical_passthrough", "stream_split", "split_forced", "blur_background", "1:1_black_bars",
         "1:1_blur_background"}


FLASH = 0.3  # Seconds. Under it, a shot at the end of a clip looks like a mistake.


class Format(NamedTuple):
    """What the framer needs to know of a mode: the shape where people stand, and the picture given to « frame.shots »."""
    ratio: float
    size: tuple = (1080, 1920)
    shape: str = "full"


SQUARE, CARD = Format(1, shape="1:1"), Format(1, size=(1000, 1000))
OTHERS = {"split", "stream_split", "blur", "fit"} | SQUARE_MODES | set(WINDOWS)


def format_of(mode):
    """Format of a mode where Shorty chooses who is shown, or None."""
    mode = mode.lower()
    if mode in OTHERS:
        return None
    return Format(9 / 16) if mode == "full" else CARD if mode in CARD_MODES else SQUARE


class Camera:
    """Looks at the source for a clip: the shots that Shorty chooses, for all of it or for one passage.

    `duo_mode` parts the picture between two people when it is split or smart. Nothing else does.
    """

    def __init__(self, source, size, mode, duo_mode="speaker"):
        self.source, self.size = source, tuple(size)
        self.format = format_of(mode) or Format(9 / 16)
        self.split = duo_mode in ("split", "smart") and self.format.ratio < 1
        self.whole = self.format.ratio < 1 and size[0] / size[1] <= TALL  # Already a tall picture, for a tall clip.

    def choose(self, start, end):
        """Shots from `start`, in seconds of the source. Their times count from there, and they stop exactly at `end`."""
        length = end - start
        if self.whole:
            return [{"start": 0.0, "end": length, "frame": "wide"}]
        shots = [shot for shot in framer.choose(self.source, start, end, ratio=self.format.ratio, split=self.split) if shot["start"] < length]
        shots[-1]["end"] = length
        if self.format.shape != "full":
            shots = [{**shot, "shape": self.format.shape} if shot["frame"] == "focus" else shot for shot in shots]
        return shots


def steady(shots):
    """Shots of a whole clip without the flash of another camera at its ends: words, and not cuts, decide where a clip stops.

    The sound stays whole. The picture of the shot beside stands still for that moment.
    """
    shots = [dict(shot) for shot in shots]
    if len(shots) > 1 and shots[0]["end"] - shots[0]["start"] < FLASH:
        flash = shots.pop(0)
        shots[0].update(start=flash["start"], picture_start=flash["end"])
    if len(shots) > 1 and shots[-1]["end"] - shots[-1]["start"] < FLASH:
        flash = shots.pop()
        shots[-1].update(end=flash["end"], picture_end=flash["start"])
    return shots


def automatic(source, start, end, width, height, *, mode, fps=None, duo_mode="speaker", square_bg="blur"):
    """Effects that frame a clip, and the name of what was decided."""
    mode = mode.lower()
    if mode in WINDOWS:
        frame, strategy = windows.choose(mode, source, start, end, width, height)
        return [frame], strategy
    if width / max(1, height) <= TALL and mode in ("smart", "1:1", "full", "passthrough", "native"):
        return [node("frame.vertical", ready=(width, height) == (1080, 1920))], "native_vertical_passthrough"
    if mode == "stream_split":
        return [_stream(width, height)], "stream_split"
    if mode == "split":
        return [_two_people(width, height, width * 0.28, width * 0.72)], "split_forced"
    if mode in ("blur", "fit"):
        return [node("frame.blur")], "blur_background"
    if mode in SQUARE_MODES:
        bars = mode in BARS_MODES or square_bg in ("black", "blackbars")
        return [node("frame.square", bars=bars)], "1:1_black_bars" if bars else "1:1_blur_background"
    found = Camera(source, (width, height), mode, duo_mode)
    frame = node("frame.shots", shots=steady(found.choose(start, end)), source_size=(width, height), size=found.format.size, fps=fps or 30)
    return [frame, *([card(1000, 0, 0, mode, fps)] if found.format is CARD else [])], "people"


def _centered(size, center, limit):
    """Left edge of a crop around a position, kept inside the source."""
    return max(0, min(limit - size, int(center - size / 2.0)))


def _duo_size(width, height):
    """Close crop of one person, for half of the clip."""
    crop_h = min(height, int(height * 0.70))
    crop_w = int(crop_h * (1080.0 / 960.0))
    crop_w -= crop_w % 2
    if crop_w > width:
        crop_w, crop_h = width, int(width * (960.0 / 1080.0))
        crop_h -= crop_h % 2
    return crop_w, crop_h


def _stream(width, height):
    from tools.layout_specs import get_format_spec

    # Normalized webcam bounds for the top-left overlay in the source.
    inset = get_format_spec("stream_split")["source_webcam"]
    x, y = int(width * inset["x"] / 2) * 2, int(height * inset["y"] / 2) * 2
    w, h = max(2, int(width * inset["width"] / 2) * 2), max(2, int(height * inset["height"] / 2) * 2)
    # Center the action, shifting right only when the webcam overlaps it.
    action_w = min(width - x - w, int(height * 1080 / 1280)) // 2 * 2
    if action_w < 2:
        raise ValueError("Source trop petite pour stream_split.")
    action_x = max(x + w, (width - action_w) // 2) // 2 * 2
    return node("frame.stream", action_width=action_w, action_x=action_x, webcam=(x, y, w, h))


def _two_people(width, height, left, right):
    crop_w, crop_h = _duo_size(width, height)
    y = int(max(0, min(height - crop_h, height * 0.10)))
    return node("frame.split", size=(crop_w, crop_h), top=(_centered(crop_w, left, width), y),
                bottom=(_centered(crop_w, right, width), y))


def card(crop_size, x, y, mode, fps=None):
    """The top is lower when a title needs the room."""
    return node("frame.card", mask=str(rounded_card()),
                crop_size=crop_size, x=x, y=y, top=520 if mode.lower() in CARD_TITLE_MODES else 460, fps=fps)


def planned(edit_plan, source, start, end, width, height, fps, *, mode, has_title, **options):
    """Shots written by the director. The ones left on « auto » use the framing chosen by the detectors."""
    shots = [item for item in edit_plan["intervals"] if item["frame"] != "auto"]
    campaign, rate = bool(edit_plan.get("montage_version")), fps or 30
    in_card = campaign and mode in CARD_MODES
    size = (1000, 1000) if in_card else (1080, 1920)
    strategy, base = "director_edit_plan", node("frame.fit", size=size)
    if len(shots) < len(edit_plan["intervals"]):
        found, strategy = automatic(source, start, end, width, height, mode=mode, fps=rate, **options)
        base = base if in_card else found[0]
    elif campaign and all(item["frame"] != "broll" for item in shots):
        base = None  # The shots cover the clip and can simply follow each other.
    nodes = [base]
    if shots:
        nodes = [node("frame.shots", shots=shots, source_size=(width, height), size=size, fps=rate, base=base,
                      title_space=370 if has_title and not in_card else 0)]
    if in_card:
        nodes.append(card(1000, 0, 0, mode, rate))
    return nodes, strategy
