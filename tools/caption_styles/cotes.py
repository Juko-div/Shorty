"""Spatial réécrit : les mots se rangent de chaque côté de la tête, à hauteur des yeux. Les mots forts sont en italique."""
from . import CREAM, Piece, font, lines

FONT, ITALIC = ("InstrumentSerif-Regular.ttf",), ("InstrumentSerif-Italic.ttf",)
COLOR, ACCENT = CREAM, CREAM
POSITION, AVOID = 0.2, "person"
GROUP = {"words": 6, "letters": 34, "pause": 0.55, "hold": 0.6}
NARROW = 0.17                # Part of the width under which a side is too thin for words.
MARGIN = 0.03
ARRIVE = r"\blur8\alpha&HFF&\t(0,140,\blur0\alpha&H00&)"


def draw(scene):
    size, sides = scene.width * 0.075 * scene.scale, scene.beside
    if not sides or min(sides[:2]) < scene.width * NARROW:
        for word, text, x, y, size, _ in lines(scene, scene.width * 0.1 * scene.scale, 3, space=0.24):
            yield _piece(scene, word, text, x, y, size)
        return
    half = (len(scene.words) + 1) // 2
    for words, right in ((scene.words[:half], False), (scene.words[half:], True)):
        if not words:
            continue
        free = sides[1 if right else 0] - 2 * MARGIN * scene.width
        rows = []
        for word in words:
            text = " ".join(item.text for item in (*rows[-1], word)) if rows else ""
            if not rows or len(rows[-1]) == scene.across(3) or _used(scene, word).width(text, size) > free:
                rows.append([])
            rows[-1].append(word)
        longest = max(sum(_used(scene, word).width(word.text, size) for word in row) + size * 0.24 * (len(row) - 1) for row in rows)
        fitted = size * min(1.0, free / longest)
        top = max(scene.height * 0.05, min(sides[2] - len(rows) * fitted / 2, sides[3] - len(rows) * fitted))  # Above the shoulders.
        for number, row in enumerate(rows):
            wide = [_used(scene, word).width(word.text, fitted) for word in row]
            length = sum(wide) + fitted * 0.24 * (len(row) - 1)
            edge = sides[0] - MARGIN * scene.width - length if not right else scene.width - sides[1] + MARGIN * scene.width
            for word, width in zip(row, wide):
                yield _piece(scene, word, word.text, edge + width / 2, top + fitted * (number + 0.5), fitted)
                edge += width + fitted * 0.24


def _used(scene, word):
    return font(ITALIC) if word.strong else scene.font


def _piece(scene, word, text, x, y, size):
    return Piece(text, x, y, size, word.start, scene.end, scene.accent if word.strong else scene.color, ARRIVE, font=_used(scene, word))
