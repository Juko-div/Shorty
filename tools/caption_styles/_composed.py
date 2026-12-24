"""What Motion, Kinetic, Editorial and Spatial share: scenes composed by their planner, then rows of words measured on their ink."""
from dataclasses import dataclass, replace

from . import Font, Piece


def told(words):
    """The words in the form that the planners read."""
    return [{"word": word.text, "start": word.start, "end": word.end, "score": 1.0} for word in words]


class Followed:
    """Find the word of the montage behind each word of a planner, that changes its letters and sometimes its end."""

    def __init__(self, words):
        self._left = list(words)

    def __call__(self, item, **look):
        found = min(self._left, key=lambda word: abs(word.start - item["start"]))
        self._left.remove(found)
        return replace(found, text=item["text"], look=look)


@dataclass(frozen=True)
class Row:
    """Words on one line, in one font."""
    words: tuple
    font: Font
    size: float
    spacing: float = 0.0
    stretch: float = 1.0
    space: float = 0.25

    @property
    def text(self):
        return " ".join(word.text for word in self.words)

    @property
    def wide(self):
        return sum(self._widths) + self.space * self.size * (len(self.words) - 1)

    @property
    def _widths(self):
        return [self.font.width(word.text, self.size, self.spacing) for word in self.words]

    @property
    def ink(self):
        return self.font.ink(self.text, self.size, self.stretch)

    @property
    def tall(self):
        top, bottom = self.ink
        return bottom - top

    def within(self, room):
        """The same row, smaller when it is too wide."""
        return replace(self, size=self.size * min(1.0, room / max(1.0, self.wide)))

    def pieces(self, left, top, end, color, **more):
        """One piece for each word. `top` is where the ink starts. The pieces keep the word order."""
        y = top - self.ink[0]
        for word, width in zip(self.words, self._widths):
            yield word, Piece(word.text, left + width / 2, y, self.size, word.start, end, color, font=self.font,
                              spacing=self.spacing, stretch=self.stretch, **more)
            left += width + self.space * self.size


def slid(piece, dx, dy, time, start="99", fade=80):
    """Come from (dx, dy), a little transparent at first."""
    return replace(piece, move=(piece.x + dx, piece.y + dy, time), tags=rf"\alpha&H{start}&\t(0,{fade},\alpha&H00&)" + piece.tags)


def blinking(pattern, step):
    """Tags that switch a text on and off. `pattern` says if it shows, step after step, in milliseconds."""
    tags = rf"\alpha&H{'00' if pattern[0] else 'FF'}&"
    for index in range(1, len(pattern)):
        if pattern[index] != pattern[index - 1]:
            at = round(index * step)
            tags += rf"\t({at},{at + 1},\alpha&H{'00' if pattern[index] else 'FF'}&)"
    return tags
