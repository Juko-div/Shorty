"""Un seul mot à la fois, grand et en minuscules, qui inverse les couleurs de l'image sous ses lettres."""
from . import Piece

# Demandé par l'utilisateur le 31 décembre 2026 : l'ancien modèle « difference », réécrit avec SF Pro.
FONT = ("SF-Pro-Display-Bold.otf",)
COLOR, ACCENT = "#FFFFFF", "#FFFFFF"   # Le blanc inverse complètement.
POSITION = 0.6
GROUP = {"words": 1, "hold": 0.3}
SIZE, TIGHT = 165, -0.03


def draw(scene):
    for word in scene.words:
        text = word.text.lower().strip(",;:…\"«»()") or word.text
        size = SIZE * scene.scale
        size *= min(1.0, scene.room / max(1.0, scene.font.width(text, size)))
        yield Piece(text, scene.centre, scene.top(size * 1.12) + size * 0.56, size, scene.start, scene.end, scene.color,
                    spacing=TIGHT, inverted=True)
