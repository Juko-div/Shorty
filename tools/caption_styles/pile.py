"""Kinetic réécrit : les mots s'empilent à côté de la personne, alignés à gauche, du flou au net. Le mot fort est écrit à la main, en rouge."""
from . import CREAM, RED, Piece, font

FONT, HAND = ("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf"), ("Yellowtail-Regular.ttf",)
COLOR, ACCENT = CREAM, RED
POSITION, AVOID = 0.2, "person"
GROUP = {"words": 7, "letters": 34, "pause": 0.5, "hold": 0.4}
SMALL, LARGE, WRITTEN = 0.065, 0.115, 0.17        # Parts of the width: the first line leads in, the others grow.
ARRIVE = r"\blur14\alpha&H90&\t(0,150,0.6,\blur0\alpha&H00&)"


def draw(scene):
    rows = []
    for word in scene.words:  # The strong word has its own line.
        full = rows and (word.strong or rows[-1][-1].strong or len(rows[-1]) == scene.across(3)
                         or sum(len(item.text) + 1 for item in rows[-1]) + len(word.text) > 13)
        if not rows or full:
            rows.append([])
        rows[-1].append(word)
    base, sizes = scene.width * scene.scale, []
    for number, row in enumerate(rows):
        used, part = (font(HAND), WRITTEN) if row[0].strong else (scene.font, SMALL if number == 0 and len(rows) > 1 else LARGE)
        text = " ".join(word.text for word in row)
        size = min(base * part, base * part * scene.room / max(1, used.width(text, base * part)))
        sizes.append((used, size, used.width(text, size), size * (0.72 if row[0].strong else 0.98)))
    height = sum(item[3] for item in sizes)
    shrink = min(1.0, scene.height * 0.6 / height)
    block, top = max(item[2] for item in sizes) * shrink, scene.top(height * shrink)
    for row, (used, size, _, tall) in zip(rows, sizes):
        size, tall, left = size * shrink, tall * shrink, scene.centre - block / 2
        for word in row:
            width = used.width(word.text, size)
            yield Piece(word.text, left + width / 2, top + tall / 2, size, word.start, scene.end,
                        scene.accent if word.strong else scene.color, ARRIVE, font=used, layer=3 if word.strong else 1)
            left += width + used.width(" ", size)
        top += tall
