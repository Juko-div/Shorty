"""Inputs and stream labels of one FFmpeg filter graph."""
from math import floor

# Keep missing audio samples on the video timeline instead of collapsing PTS gaps.
SOURCE_AUDIO_FILTER = "aresample=async=1:first_pts=0"
JOIN = 0.012  # Seconds of fade on each side of a join, so that it does not click.


def escaped(path):
    """Write a path inside a filter argument, between quotes."""
    return str(path).replace("\\", "/").replace(":", r"\:").replace("'", r"'\\\''")


class Graph:
    """Effects read the current stream, add their filters and name the stream they leave.

    Picture and sound are kept apart, so an effect never depends on where the other one stands.
    """

    def __init__(self, source, duration=None, pieces=()):
        """With `pieces`, the source is read at several places, in seconds, and put end to end before any effect."""
        self.duration, self.pieces = duration, pieces
        self.inputs = []
        self._input_count = 0
        self._labels = set()
        self._picture, self._sound = [], []
        self._simple = []
        self._video, self.audio, self._copies = "[0:v]", "[0:a]", []
        for start, end in pieces:
            self.input("-ss", f"{floor(start * 1000 + 0.01) / 1000:.3f}", "-t", f"{end - start:.3f}", "-i", source)  # Never after its first picture.
        if pieces:
            self._video = self.label("joined")
            self._join_sound()
        else:
            self.input("-i", source)

    def _join_sound(self):
        for index, (start, end) in enumerate(self.pieces):
            length, fades = end - start, []
            if index:
                fades.append(f",afade=t=in:st=0:d={JOIN}")
            if index + 1 < len(self.pieces):
                fades.append(f",afade=t=out:st={length - JOIN:.3f}:d={JOIN}")
            self._sound.append(f"[{index}:a]{SOURCE_AUDIO_FILTER},apad,atrim=duration={length:.6f},asetpts=PTS-STARTPTS{''.join(fades)}[sound_{index}]")
        self.audio = self.label("joined_sound")
        self._sound.append("".join(f"[sound_{index}]" for index in range(len(self.pieces))) + f"concat=n={len(self.pieces)}:v=0:a=1{self.audio}")

    def _join_picture(self):
        """Written last: only then is it known how many effects read the source as it was."""
        names = [f"[piece_{index}]" for index in range(len(self.pieces))]
        outputs = ["[joined]", *self._copies]
        # FFmpeg can read one picture too many at the end of a piece: what follows would be late on the sound.
        ends = [f",trim=end={end - start - 0.002:.6f}" for start, end in self.pieces[:-1]] + [""]
        return [*(f"[{index}:v]setpts=PTS-STARTPTS{end}{name}" for index, (name, end) in enumerate(zip(names, ends))),
                f"{''.join(names)}concat=n={len(names)}:v=1:a=0" + ("[joined]" if len(outputs) == 1 else f",split={len(outputs)}{''.join(outputs)}")]

    def before(self, start, seconds):
        """Options that go before the inputs, to read only the clip. Pieces carry their own."""
        return [] if self.pieces else ["-ss", f"{start:.3f}", "-t", seconds if isinstance(seconds, str) else f"{seconds:.3f}"]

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
        if self.pieces:
            self._copies.append(result)
            return result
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
        return ";".join([*(self._join_picture() if self.pieces else ()), *self._picture])

    @property
    def text(self):
        return ";".join(filter(None, [self.picture_text, *self._sound]))
