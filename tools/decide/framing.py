"""Which part of the source is shown. Detectors run here, never during rendering."""
from typing import NamedTuple

from tools import reframer
from tools.decide import framer
from tools.edit_plan import CARD_MODES, CARD_TITLE_MODES
from tools.engine.capabilities import node
from tools.engine.windows import WINDOWS
from tools.decide import windows

BARS_MODES = {"square_black", "square_blackbars"}
SQUARE_MODES = {"square", "1:1", "square_blur"} | BARS_MODES


# Decided without looking at the source: these stay right wherever the cut goes.
FIXED = {"native_vertical_passthrough", "stream_split", "split_forced", "blur_background", "1:1_black_bars",
         "1:1_blur_background"}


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
    """Looks at the source for a clip: the shots that Shorty chooses, for all of it or for one passage."""

    def __init__(self, source, size, mode):
        self.source, self.size = source, tuple(size)
        self.format = format_of(mode) or Format(9 / 16)

    def choose(self, start, end):
        """Shots from `start`, in seconds of the source. Their times count from there."""
        if self.size[0] / self.size[1] <= 0.65:  # Already tall: shown whole.
            return [{"start": 0.0, "end": end - start, "frame": "wide"}]
        shots = framer.choose(self.source, start, end, ratio=self.format.ratio)
        if self.format.shape != "full":
            shots = [{**shot, "shape": self.format.shape} if shot["frame"] == "focus" else shot for shot in shots]
        return shots

    def frame(self, start, end, fps=None):
        """The framing of a whole clip. Its shots follow each other and stop exactly with it."""
        shots = [shot for shot in self.choose(start, end) if shot["start"] < end - start]
        shots[-1]["end"] = end - start
        return node("frame.shots", shots=shots, source_size=self.size, size=self.format.size, fps=fps or 30)


def automatic(source, start, end, width, height, *, mode, fps=None, former=False, **options):
    """Effects that frame a clip, and the name of what was decided. `former`: as it was before, for campaigns.

    The new framing never splits. Asking for « duo_mode » split gives the former one, which does.
    """
    if former or mode.lower() == "full" and options.get("duo_mode") in ("split", "smart") or format_of(mode) is None or width / max(1, height) <= 0.65:
        frame, strategy = choose(source, start, end, width, height, mode=mode, former=former, **options)
        return [frame], strategy
    frame = Camera(source, (width, height), mode).frame(start, end, fps)
    return [frame, *([card(1000, 0, 0, mode, fps)] if format_of(mode) is CARD else [])], "people"


def _centered(size, center, limit):
    """Left edge of a crop around a position, kept inside the source."""
    return max(0, min(limit - size, int(center - size / 2.0)))


def _moves(shots):
    return len(shots) > 1 or (len(shots) == 1 and len(shots[0]) >= 4 and int(shots[0][2]) != int(shots[0][3]))


def _vertical_width(height):
    width = int(height * (9.0 / 16.0))
    return width - width % 2


def _duo_size(width, height):
    """Close crop of one person, for half of the clip."""
    crop_h = min(height, int(height * 0.70))
    crop_w = int(crop_h * (1080.0 / 960.0))
    crop_w -= crop_w % 2
    if crop_w > width:
        crop_w, crop_h = width, int(width * (960.0 / 1080.0))
        crop_h -= crop_h % 2
    return crop_w, crop_h


def choose(source, start, end, width, height, *, mode, is_podcast=False, duo_mode="split", square_bg="blur", former=False):
    """Look at the source when the mode needs it. Return the framing and the name of what was decided."""
    mode = mode.lower()
    if mode in WINDOWS:
        return windows.choose(mode, source, start, end, width, height, former)
    if width / max(1, height) <= 0.65 and mode in ("smart", "1:1", "full", "passthrough", "native"):
        return node("frame.vertical", ready=(width, height) == (1080, 1920)), "native_vertical_passthrough"
    if mode == "stream_split":
        return _stream(width, height), "stream_split"
    if mode == "split":
        return _two_people(width, height, width * 0.28, width * 0.72), "split_forced"
    if mode == "full":
        return _full(source, start, end, width, height, duo_mode)
    if mode in CARD_MODES:
        return _card(source, start, end, width, height, mode)
    if mode in ("blur", "fit"):
        return node("frame.blur"), "blur_background"
    if mode in SQUARE_MODES:
        bars = mode in BARS_MODES or square_bg in ("black", "blackbars")
        return node("frame.square", bars=bars), "1:1_black_bars" if bars else "1:1_blur_background"
    return _square_with_bars(source, start, end, width, height, is_podcast)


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


def _full(source, start, end, width, height, duo_mode):
    crop_w = _vertical_width(height)
    if duo_mode in ("split", "smart"):
        segments = reframer.analyze_hybrid_segments(source, start, end, width, height)
        if segments:
            return _solo_and_duo(segments, width, height)
    shots = reframer.detect_camera_cuts_and_crops(source, start, end, width, height, mode="full")
    if shots:
        return _solo(shots, crop_w, height)
    single, _, _ = reframer.detect_speaker_positions(source, start, end)
    x = _centered(crop_w, single if single is not None else width / 2.0, width)
    return node("frame.crop", width=crop_w, height=height, x=x), "full_9_16"


def _solo(shots, crop_w, height):
    moves = _moves(shots)
    return (node("frame.crop", width=crop_w, height=height, x=shots if moves else shots[0][2]),
            "full_9_16_multishot" if moves else "full_9_16_face_centered")


def _solo_and_duo(segments, width, height):
    """Follow one person at a time, and split the screen while two people talk."""
    solo_w, (crop_w, crop_h) = _vertical_width(height), _duo_size(width, height)
    solo = [(item["st"], item["et"], item["crop_x"]) for item in segments]
    duo = [item for item in segments if item["type"] == "duo"]
    if not duo:
        return _solo(solo, solo_w, height)

    def position(side):
        """Keep each face at a third of its half."""
        xs, ys = [], []
        for item in duo:
            face_y = item.get(f"{side}_y")
            top = height * 0.10 if face_y is None else face_y - crop_h * 0.36
            xs.append((item["st"], item["et"], int(max(0, min(width - crop_w, item[f"{side}_x"] - crop_w / 2)))))
            ys.append((item["st"], item["et"], int(max(0, min(height - crop_h, top)))))
        return (xs, ys) if len(duo) > 1 else (xs[0][2], ys[0][2])

    if len(duo) == len(segments):
        return (node("frame.split", size=(crop_w, crop_h), top=position("left"), bottom=position("right")),
                "split_adaptive")
    return node("frame.solo_duo", solo_size=(solo_w, height), solo_x=solo, duo=[(i["st"], i["et"]) for i in duo],
                duo_size=(crop_w, crop_h), top=position("left"), bottom=position("right")), "hybrid_solo_duo_split"


def card(crop_size, x, y, mode, fps=None):
    """The top is lower when a title needs the room."""
    return node("frame.card", mask=str(reframer.generate_rounded_corners_mask(1000, 1000, radius=56).resolve()),
                crop_size=crop_size, x=x, y=y, top=520 if mode.lower() in CARD_TITLE_MODES else 460, fps=fps)


def _card(source, start, end, width, height, mode):
    size = min(width, height)
    middle = max(0, int((height - size) / 2.0))
    # Podcasts also need per-shot tracking, never a clip-wide average.
    shots = reframer.detect_camera_cuts_and_crops(source, start, end, width, height, mode="speaker_square")
    if shots and _moves(shots):
        return card(size, shots, 0, mode), "rounded_card_dynamic_multishot"
    if shots:
        x = _centered(size, shots[0][2] + size / 2.0, width)
        return card(size, x, middle, mode), "rounded_card_face_centered"
    single, _, _ = reframer.detect_speaker_positions(source, start, end)
    x = _centered(size, single if single is not None else width / 2.0, width)
    return card(size, x, middle, mode), "rounded_card_centered"


def _square_with_bars(source, start, end, width, height, is_podcast):
    size = min(width, height)

    def square(x, y):
        return node("frame.crop", width=size, height=size, x=x, y=y, size=(1080, 1080), bars=True)

    if not is_podcast:
        shots = reframer.detect_camera_cuts_and_crops(source, start, end, width, height)
        if shots:
            moves = _moves(shots)
            return (square(shots if moves else shots[0][2], 0),
                    "1:1_dynamic_multishot" if moves else "1:1_face_centered")
    single, left, right = reframer.detect_speaker_positions(source, start, end)
    center, strategy = single or width / 2.0, "1:1_single_speaker" if single else "1:1_center"
    if left and right:
        middle = (left + right) / 2.0
        if right - left <= size * 0.82:
            center, strategy = middle, "1:1_both_speakers"
        elif is_podcast:
            return _two_people(width, height, left, right), "split_podcast"
        else:
            center, strategy = single or middle, "1:1_single_speaker"
    return square(_centered(size, center, width), max(0, int((height - size) / 2.0))), strategy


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
