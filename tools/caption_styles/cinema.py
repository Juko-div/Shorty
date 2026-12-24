"""Phrase calme en lettres fines, chaque mot apparaît lentement dans un flou. Les mots forts sont en italique."""
from . import CREAM, Piece, font

FONT, ITALIC = ("InstrumentSerif-Regular.ttf",), ("InstrumentSerif-Italic.ttf",)
COLOR, ACCENT = CREAM, "#F4D9A6"
POSITION, AVOID = 0.72, "person"
GROUP = {"words": 7, "letters": 34, "pause": 0.7, "hold": 0.9}
ARRIVE = r"\blur16\alpha&HFF&\t(0,450,0.7,\blur0\alpha&H00&)"


def draw(scene):
    rows, fonts = [], {False: scene.font, True: font(ITALIC)}
    size, space = scene.width * 0.105 * scene.scale, 0.24
    for word in scene.words:
        wide = fonts[word.strong].width(word.text, size)
        if not rows or len(rows[-1]) == scene.across() or sum(item[1] for item in rows[-1]) + wide + size * space * len(rows[-1]) > scene.room * 0.86:
            rows.append([])
        rows[-1].append((word, wide))
    longest = max(sum(item[1] for item in row) + size * space * (len(row) - 1) for row in rows)
    ratio = min(1.0, scene.room / longest, scene.height * 0.7 / (len(rows) * size * 1.02))
    size, top = size * ratio, scene.top(len(rows) * size * ratio * 1.02)
    for number, row in enumerate(rows):
        left = scene.centre - (sum(item[1] for item in row) * ratio + size * space * (len(row) - 1)) / 2
        for word, wide in row:
            yield Piece(word.text, left + wide * ratio / 2, top + size * 1.02 * (number + 0.5), size, word.start, scene.end,
                        scene.accent if word.strong else scene.color, ARRIVE, font=fonts[word.strong])
            left += wide * ratio + size * space
