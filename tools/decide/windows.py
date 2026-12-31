"""What each picture of a window shows. Detectors run here, never during rendering."""
from dataclasses import replace

from tools import reframer
from tools.decide import framer
from tools.engine.capabilities import node, place
from tools.engine.errors import EngineError
from tools.engine.windows import WINDOWS

LONG_ENOUGH = 2.0  # Seconds that the detectors look at, even for a shorter moment.


def _size(window, width, height):
    wide, tall = _whole(window)[2:] if window.slices else window.panels[0][2:]
    crop_h = height * window.zoom
    crop_w = crop_h * wide / tall
    if crop_w > width * 0.99:  # Nearly the whole width: keep all of it.
        crop_w, crop_h = width, width * tall / wide
    return crop_w, crop_h


def _whole(window):
    """The box around every picture."""
    left, top = min(panel[0] for panel in window.panels), min(panel[1] for panel in window.panels)
    return (left, top, max(panel[0] + panel[2] for panel in window.panels) - left,
            max(panel[1] + panel[3] for panel in window.panels) - top)


def _speakers(source, start, end, width, height, several, ratio, former):
    """Shots as (start, end, people). A person is (centre, height of the face or None), then the centre at the end if it moves."""
    if several:
        half = int(height * 9 / 16) / 2
        found = reframer.analyze_hybrid_segments(source, start, end, width, height)
        if found:
            return [(item["st"], item["et"],
                     ((item["left_x"], item.get("left_y")), (item["right_x"], item.get("right_y"))) if item["type"] == "duo"
                     else ((item["crop_x"] + half, None),)) for item in found]
    if former:
        side = min(width, height) / 2
        shots = reframer.detect_camera_cuts_and_crops(source, start, end, width, height, mode="speaker_square")
        if shots:
            return [(*shot[:2], ((shot[2] + side, None),)) for shot in shots]
        single = reframer.detect_speaker_positions(source, start, end)[0]
        return [(0.0, end - start, ((width / 2 if single is None else single, None),))]
    found = []
    for shot in framer.choose(source, start, end, ratio=ratio, split=False) if width / height > 0.65 else ():
        track = shot.get("track") or [[shot["start"], shot.get("x", 0.5)]]
        steps = [(shot["start"], track[0][0], track[0][1], track[0][1]), *((a[0], b[0], a[1], b[1]) for a, b in zip(track, track[1:])),
                 (track[-1][0], shot["end"], track[-1][1], track[-1][1])]
        found += [(left, right, ((x * width, None, after * width),)) for left, right, x, after in steps if right > left]
    return found or [(0.0, end - start, ((width / 2, None),))]


def _framed(shape, source, start, end, width, height, shift=0.0, former=True):
    """Size and positions of each picture. `shift` places the times on the passage of the montage."""
    window = WINDOWS[shape]
    crop_w, crop_h = _size(window, width, height)
    several = len(window.panels) > 1 and not window.slices
    speakers = [(0.0, end - start, ((width / 2, None),))] if crop_w >= width - 2 else _speakers(
        source, start, end, width, height, several, crop_w / height, former)
    whole, positions = _whole(window), []
    size = (crop_w, crop_h) if not window.slices else tuple(
        crop_h * side / whole[3] for side in window.panels[0][2:])
    size = tuple(int(side) // 2 * 2 for side in size)
    for index, (panel, look) in enumerate(zip(window.panels, window.looks)):
        xs, ys = [], []
        for begin, finish, people in speakers:
            centre, face, *after = people[index % len(people)]
            left, target = (max(0, min(width - crop_w, x - crop_w * window.aim)) for x in (centre, after[0] if after else centre))
            top = (height - crop_h) * (look if len(people) == 1 else min(look, 0.12))
            if several and face is not None:  # The head stands in the middle of its picture.
                top = max(0, min(height - crop_h, face - crop_h / 2))
            if window.slices:
                aside, below = ((panel[axis] - whole[axis]) * crop_h / whole[3] for axis in (0, 1))
                left, target, top = left + aside, target + aside, top + below
            xs.append((round(begin + shift, 6), round(finish + shift, 6), int(left), *([int(target)] if int(target) != int(left) else [])))
            ys.append((round(begin + shift, 6), round(finish + shift, 6), int(top)))
        positions.append(tuple(shots if len({x for shot in shots for x in shot[2:]}) > 1 else shots[0][2] for shots in (xs, ys)))
    return {"size": size, "positions": positions}


def choose(shape, source, start, end, width, height, former=False):
    """A window for the whole clip. `former` as in « framing.automatic »."""
    return node("frame.window", shape=shape, **_framed(shape, source, start, end, width, height, former=former)), shape


def complete(montage):
    """Look at the source for the windows that an author added with only a shape and its moments."""
    if not any(item.type == "frame.window" and not item.positions for item in montage.nodes):
        return montage
    if montage.nodes[0].type == "frame.square":
        raise EngineError("invalid_setting", "A window needs a vertical clip, this one is square", effect="frame.window")
    from tools.ffmpeg import get_video_metadata

    meta, origin, nodes = get_video_metadata(montage.source), (montage.passage or (montage.start,))[0], []
    for item, placed in _with_places(montage):
        if item.type == "frame.window" and not item.positions:
            spans = placed.during if placed and placed.during else ((0.0, montage.duration),)
            start, end = (montage.start + value for value in (min(span[0] for span in spans), max(span[1] for span in spans)))
            start = max(0.0, start - max(0.0, LONG_ENOUGH - (end - start)) / 2)
            end = min(meta.get("duration") or end, max(end, start + LONG_ENOUGH))
            item = replace(item, **_frozen(item.shape, montage.source, start, end, meta["width"], meta["height"], start - origin))
        nodes.append(item)
    return replace(montage, nodes=tuple(nodes))


def _frozen(shape, *where):
    framed = node("frame.window", shape=shape, **_framed(shape, *where))
    return {"size": framed.size, "positions": framed.positions}


def _with_places(montage):
    return [(item, place(item, montage.clock)) for item in montage.nodes]
