"""Phrase courte. Un fond de couleur glisse d'un mot à l'autre avec la voix."""
from . import CREAM, Piece, lines

FONT = ("Inter-Bold.ttf",)
COLOR, ACCENT = CREAM, "#7C3AED"
POSITION = 0.68
GROUP = {"words": 4, "letters": 24, "pause": 0.45, "hold": 0.3}
SLIDE = 90  # Milliseconds.


def draw(scene):
    placed, before = lines(scene, scene.width * 0.078 * scene.scale, 2, space=0.42), None
    for index, (word, text, x, y, size, wide) in enumerate(placed):
        until = placed[index + 1][0].start if index + 1 < len(placed) else scene.end
        box = (wide + size * 0.36, size * 1.12, size * 0.26)
        tags, move = r"\fscx70\fscy70\t(0,80,\fscx100\fscy100)", None
        if before:
            tags, move = rf"\fscx{100 * before[2] / box[0]:.0f}\t(0,{SLIDE},\fscx100)", (*before[:2], SLIDE)
        yield Piece("", x, y, size, word.start, until, scene.accent, tags, layer=0, move=move, box=box)
        yield Piece(text, x, y, size, scene.start, scene.end, scene.color, layer=2)
        before = (x, y, box[0])
