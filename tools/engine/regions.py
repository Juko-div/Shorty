"""Which parts of the source a framing shows at a moment."""
from .crops import position_at


def shown(frame, time):
    """Parts of the source on screen: left edge, top edge, width and height. None when all of it shows, or when it is unknown.

    A height of None goes down to the bottom of the source.
    `time` counts like the framing: from the start of the clip once it is placed.
    """
    def at(size, x, y=0):
        return position_at(x, time), position_at(y, time), *size

    if frame.type == "frame.shots":
        shot = next((shot for shot in frame.shots if shot["start"] <= time < shot["end"]), None)
        if shot:
            return frame.shown(shot, time)
        return shown(frame.base, time) if frame.base else None
    if frame.type == "frame.crop":
        return [at((frame.width, frame.height), frame.x, frame.y)]
    if frame.type == "frame.solo_duo" and not any(start <= time <= end for start, end in frame.duo):
        return [at(frame.solo_size, frame.solo_x)]
    if frame.type in ("frame.split", "frame.solo_duo"):
        size = frame.size if frame.type == "frame.split" else frame.duo_size
        return [at(size, *frame.top), at(size, *frame.bottom)]
    if frame.type == "frame.card":
        return [at((frame.crop_size, frame.crop_size), frame.x, frame.y)]
    if frame.type == "frame.stream":
        return [(frame.action_x, 0, frame.action_width, None), tuple(frame.webcam)]
    return None
