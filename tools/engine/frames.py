"""Bound the byte payload of recently reused RGBA overlays per active render."""
from collections import OrderedDict


class FrameCache:
    def __init__(self, budget=32 * 1024 * 1024):
        self.budget = budget
        self._frames = OrderedDict()
        self.size = 0

    def get(self, key):
        frame = self._frames.get(key)
        if frame is not None:
            self._frames.move_to_end(key)
        return frame

    def put(self, key, frame):
        self.size -= len(self._frames.pop(key, b""))
        if len(frame) > self.budget:
            return
        while self.size + len(frame) > self.budget:
            _, removed = self._frames.popitem(last=False)
            self.size -= len(removed)
        self._frames[key] = frame
        self.size += len(frame)
