"""Mots ordinaires petits et seuls au centre. Une phrase qui contient un mot fort se compose en marches en haut, du flou au net."""
from itertools import groupby

from . import CREAM, Piece

FONT = ("gropfy.otf", "InstrumentSerif-Regular.ttf")
COLOR, ACCENT = CREAM, CREAM
POSITION, AVOID = 0.2, "person"
GROUP = {"words": 8, "letters": 42, "pause": 0.6, "hold": 0.5}
CENTRE = 0.55                     # Height of the ordinary words. They pass on the chest, never on the face.
SMALL, LARGE = 0.08, 0.2          # Parts of the width.
TALLEST = 0.6                     # Part of the height that a composition can take.
STEP, SPACE = 0.84, 0.26          # Parts of the size: height of a row, space between two words.
ARRIVE = r"\blur24\alpha&HFF&\t(0,200,0.6,\blur0\alpha&H00&)"


def position(words):
    return POSITION if any(word.strong for word in words) else CENTRE


def draw(scene):
    if any(word.strong for word in scene.words):
        yield from _steps(scene)
        return
    for word, after in zip(scene.words, (*scene.words[1:], None)):
        size = scene.fitted(word.text, scene.width * SMALL * scene.scale)
        yield Piece(word.text, scene.centre, scene.top(size) + size / 2, size, word.start,
                    after.start if after else scene.end, scene.color)


def _steps(scene):
    """One row for the strong words that follow each other, one for the ordinary words between them."""
    rows, lines = [], []
    for strong, words in groupby(scene.words, key=lambda word: word.strong):
        words = list(words)
        most = scene.across(len(words))
        lines += [(strong, words[index:index + most]) for index in range(0, len(words), most)]
    asked = STEP * scene.width * scene.scale * sum(LARGE if strong else SMALL for strong, _ in lines)
    scale = scene.scale * min(1.0, scene.height * TALLEST / asked)
    for strong, words in lines:
        size = scene.fitted(" ".join(word.text for word in words), scene.width * scale * (LARGE if strong else SMALL))
        wide = [scene.font.width(word.text, size) for word in words]
        rows.append((words, size, wide, sum(wide) + size * SPACE * (len(words) - 1)))
    block = max(row[3] for row in rows)
    block = max(block, min(scene.room, block * 1.25)) if len(rows) > 1 else block  # Room for the steps.
    top = scene.top(sum(row[1] for row in rows) * STEP)
    for index, (words, size, wide, length) in enumerate(rows):
        left = scene.centre - block / 2 + (block - length) * (index / (len(rows) - 1) if len(rows) > 1 else 0.5)
        for word, width in zip(words, wide):
            yield Piece(word.text, left + width / 2, top + size * STEP / 2, size, word.start, scene.end,
                        scene.accent if word.strong else scene.color, ARRIVE)
            left += width + size * SPACE
        top += size * STEP
