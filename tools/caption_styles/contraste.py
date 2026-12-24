"""Editorial réécrit : texte droit et gras, puis le mot fort en grand dans une police dessinée, avec une glissade."""
from . import CREAM, RED, Piece, font

FONT, DRAWN = ("Roboto-Bold.ttf",), ("RelationshipOfMelodrame.ttf",)
COLOR, ACCENT = CREAM, RED
POSITION, AVOID = 0.6, "person"
GROUP = {"words": 5, "letters": 26, "pause": 0.45, "hold": 0.45}
SLIDE = r"\alpha&HFF&\t(0,160,\alpha&H00&)"


def draw(scene):
    rows = []
    for word in scene.words:
        if not rows or word.strong != rows[-1][-1].strong or (not word.strong and len(rows[-1]) == scene.across(3)):
            rows.append([])
        rows[-1].append(word)
    placed = []
    for row in rows:
        used, part = (font(DRAWN), 0.25) if row[0].strong else (scene.font, 0.085)
        text, size = " ".join(word.text for word in row), scene.width * scene.scale * part
        size = min(size, size * scene.room / max(1, used.width(text, size)))
        placed.append((row, used, size, used.width(text, size), size * (0.82 if row[0].strong else 1.0)))
    shrink = min(1.0, scene.height * 0.7 / sum(item[4] for item in placed))
    top = scene.top(sum(item[4] for item in placed) * shrink)
    for row, used, size, wide, tall in placed:
        size, wide, tall = size * shrink, wide * shrink, tall * shrink
        left = scene.centre - wide / 2
        for word in row:
            width = used.width(word.text, size)
            x, y = left + width / 2, top + tall / 2
            yield Piece(word.text, x, y, size, word.start, scene.end, scene.accent if word.strong else scene.color, SLIDE,
                        font=used, move=(x - scene.width * 0.05, y, 160))
            left += width + used.width(" ", size)
        top += tall
