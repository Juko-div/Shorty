"""Simple et propre : deux mots à la fois, couleur crème, sans animation. Un mot fort est un peu plus grand."""
from . import CREAM, Piece, lines

FONT = ("NeueHaasDisplayBold.ttf", "Inter-Bold.ttf")
COLOR, ACCENT = CREAM, CREAM
POSITION = 0.52
GROUP = {"words": 2, "letters": 16, "pause": 0.35, "hold": 0.25}


def draw(scene):
    size = scene.width * scene.scale * (0.115 if any(word.strong for word in scene.words) else 0.08)
    for word, text, x, y, size, _ in lines(scene, size, 2, space=0.22):
        yield Piece(text, x, y, size, word.start, scene.end, scene.accent if word.strong else scene.color, rf"\fsp{-size * 0.025:.1f}")
