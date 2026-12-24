"""Kinetic réécrit : les mots s'empilent en lignes décalées. Le mot fort est écrit à la main, en couleur."""
from . import Piece, font

FONT, HAND = ("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf"), ("Yellowtail-Regular.ttf",)
COLOR, ACCENT = "#FFFFFF", "#F57E12"
POSITION = 0.62
GROUP = {"words": 7, "letters": 34, "pause": 0.5, "hold": 0.4}
SHIFTS = (0.0, 0.22, 0.08, 0.3)  # Where a line starts, in parts of the free width.
RISE = r"\alpha&HFF&\t(0,110,\alpha&H00&)"


def draw(scene):
    rows = []
    for word in scene.words:  # The strong word has its own line.
        full = rows and (word.strong or rows[-1][-1].strong or len(rows[-1]) == scene.across(3)
                         or sum(len(item.text) + 1 for item in rows[-1]) + len(word.text) > 13)
        if not rows or full:
            rows.append([])
        rows[-1].append(word)
    base, sizes = scene.width * scene.scale, []
    for row in rows:
        used, strong = (font(HAND), 0.18) if row[0].strong else (scene.font, 0.092)
        text = " ".join(word.text for word in row)
        size = min(base * strong, base * strong * scene.room / max(1, used.width(text, base * strong)))
        sizes.append((used, size, used.width(text, size), size * (0.8 if row[0].strong else 0.98)))
    height = sum(item[3] for item in sizes)
    shrink = min(1.0, scene.height * 0.7 / height)
    block, top = max(item[2] for item in sizes) * shrink, scene.top(height * shrink)
    block = min(scene.room, block * 1.2)
    for number, (row, (used, size, wide, tall)) in enumerate(zip(rows, sizes)):
        size, wide, tall = size * shrink, wide * shrink, tall * shrink
        left, y = (scene.width - block) / 2 + (block - wide) * SHIFTS[number % len(SHIFTS)] / 0.3 * 0.9, top + tall / 2
        for word in row:
            width = used.width(word.text, size)
            x = left + width / 2
            yield Piece(word.text, x, y, size, word.start, scene.end, scene.accent if word.strong else scene.color, RISE,
                        font=used, move=(x, y + size * 0.22, 110))
            left += width + used.width(" ", size)
        top += tall
