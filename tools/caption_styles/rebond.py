"""Phrase courte en capitales. Le mot prononcé grossit avec un léger rebond et change de couleur."""
from . import CREAM, Piece, lines

FONT = ("Montserrat-Black.ttf",)
COLOR, ACCENT = CREAM, "#FFD60A"
POSITION = 0.68
GROUP = {"words": 4, "letters": 22, "pause": 0.4, "hold": 0.3}


def draw(scene):
    for word, text, x, y, size, _ in lines(scene, scene.width * 0.088 * scene.scale, 2, lambda word: word.text.upper()):
        on, off = (round((time - scene.start) * 1000) for time in (word.start, max(word.end, word.start + 0.16)))
        accent, color = (f"&H{value[5:7]}{value[3:5]}{value[1:3]}&" for value in (scene.accent, scene.color))
        yield Piece(text, x, y, size, scene.start, scene.end, scene.color,
                    rf"\t({on},{on + 70},\fscx116\fscy116\1c{accent})\t({on + 70},{on + 150},\fscx107\fscy107)"
                    rf"\t({off},{off + 90},\fscx100\fscy100\1c{accent if word.strong else color})")
