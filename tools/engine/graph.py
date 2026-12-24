"""Inputs and stream labels of one FFmpeg filter graph."""

# Keep missing audio samples on the video timeline instead of collapsing PTS gaps.
SOURCE_AUDIO_FILTER = "aresample=async=1:first_pts=0"


def escaped(path):
    """Write a path inside a filter argument, between quotes."""
    return str(path).replace("\\", "/").replace(":", r"\:").replace("'", r"'\\\''")


class Graph:
    """Effects read the current stream, add their filters and name the stream they leave.

    Picture and sound are kept apart, so an effect never depends on where the other one stands.
    """

    def __init__(self, source, duration=None):
        self.duration = duration
        self.inputs = []
        self._input_count = 0
        self._labels = set()
        self._picture, self._sound = [], []
        self._simple = []
        self._video, self.audio = "[0:v]", "[0:a]"
        self.input("-i", source)

    def input(self, *arguments):
        """Add an input file with its options and return its number."""
        self.inputs.extend(str(item) for item in arguments)
        self._input_count += 1
        return self._input_count - 1

    def label(self, name):
        """Return a label that no other effect uses."""
        unique, number = name, 1
        while unique in self._labels:
            number += 1
            unique = f"{name}_{number}"
        self._labels.add(unique)
        return f"[{unique}]"

    @property
    def video(self):
        """Current picture stream, after the pending simple filters."""
        if self._simple:
            filters, self._simple = ",".join(self._simple), []
            self.picture(f"{self._video}{filters}", "graded")
        return self._video

    @video.setter
    def video(self, label):
        self._video = label

    def source(self):
        """Picture of the clip with a clock starting at zero, whatever the container says."""
        if self._video == "[0:v]":
            self.picture("[0:v]setpts=PTS-STARTPTS", "v_pts")
        return self.video

    def original(self):
        """Picture of the source before any framing, with the same clock."""
        result = self.label("original")
        self.add(f"[0:v]setpts=PTS-STARTPTS{result}")
        return result

    def add(self, filters):
        """Add picture filters that already name their streams."""
        self._picture.append(filters)

    def picture(self, filters, name):
        """Add filters whose result becomes the current picture."""
        self._video = self.label(name)
        self._picture.append(filters + self._video)

    def image(self, filters):
        """Change the current picture with simple filters. Neighbours share one chain."""
        self._simple.append(filters)

    def add_sound(self, filters):
        """Add sound filters that already name their streams."""
        self._sound.append(filters)

    def sound(self, filters, name):
        """Add filters whose result becomes the current sound."""
        self.audio = self.label(name)
        self._sound.append(filters + self.audio)

    @property
    def picture_text(self):
        self.video  # Write the pending filters.
        return ";".join(self._picture)

    @property
    def text(self):
        return ";".join(filter(None, [self.picture_text, *self._sound]))
