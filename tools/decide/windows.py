"""What each picture of a window shows: the person who speaks, or both people when the window has several pictures."""
from tools import reframer
from tools.engine.capabilities import node
from tools.engine.windows import WINDOWS


def _size(window, width, height):
    _, _, wide, tall = window.panels[0]
    crop_h = height * window.zoom
    crop_w = crop_h * wide / tall
    if crop_w > width * 0.99:  # Nearly the whole width: keep all of it.
        crop_w, crop_h = width, width * tall / wide
    return int(crop_w) // 2 * 2, int(crop_h) // 2 * 2


def _speakers(source, start, end, width, height, several):
    """Shots as (start, end, centres). Two centres when two people are shown at the same time."""
    if several:
        half = int(height * 9 / 16) / 2
        found = reframer.analyze_hybrid_segments(source, start, end, width, height)
        if found:
            return [(item["st"], item["et"], (item["left_x"], item["right_x"]) if item["type"] == "duo"
                     else (item["crop_x"] + half,)) for item in found]
    side = min(width, height) / 2
    shots = reframer.detect_camera_cuts_and_crops(source, start, end, width, height, mode="speaker_square")
    if shots:
        return [(*shot[:2], (shot[2] + side,)) for shot in shots]
    single = reframer.detect_speaker_positions(source, start, end)[0]
    return [(0.0, end - start, (width / 2 if single is None else single,))]


def choose(name, source, start, end, width, height):
    window = WINDOWS[name]
    crop_w, crop_h = _size(window, width, height)
    speakers = [(0.0, end - start, (width / 2,))] if crop_w >= width - 2 else _speakers(
        source, start, end, width, height, len(window.panels) > 1)
    positions = []
    for index, look in enumerate(window.looks):
        xs, ys = [], []
        for begin, finish, centres in speakers:
            duo = len(centres) == 2
            left = centres[index % 2 if duo else 0] - crop_w * window.aim
            if index == 2 and not duo:  # The third picture shows the room, on the emptier side.
                left = 0 if centres[0] > width / 2 else width
            xs.append((begin, finish, int(max(0, min(width - crop_w, left)))))
            ys.append((begin, finish, int((height - crop_h) * (min(look, 0.12) if duo else look))))
        positions.append(tuple(shots if len({shot[2] for shot in shots}) > 1 else shots[0][2] for shots in (xs, ys)))
    return node("frame.window", shape=name, size=(crop_w, crop_h), positions=positions), name
