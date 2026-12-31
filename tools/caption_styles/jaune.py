"""Jaune beurre, contour noir et ombre en relief. Deux mots à la fois, un mot long reste seul, sans effet."""
from . import Piece
from .duo import POSITION, STEADY, plan

# Recréé d'après une capture donnée par l'utilisateur, couleur et test validés le 31 décembre 2026.
FONT = ("Helvetica-Bold.ttf",)
COLOR, ACCENT = "#FFE98A", "#FFE98A"   # Le jaune beurre des titres.
SIZE, TIGHT, OUTLINE = 95, -0.055, 4   # Pixels, part de la taille entre les lettres, pixels.
SHADOW, STEPS = (7.5, 9.0), 8          # Décalage en pixels, rempli par des copies pour faire un relief plein.


def draw(scene):
    text = " ".join(word.text for word in scene.words)
    size = SIZE * scene.scale
    wide = scene.font.width(text, size) + TIGHT * size * len(text)
    size *= min(1.0, scene.room / max(1.0, wide))
    grow = size / SIZE
    left = scene.centre - (scene.font.width(text, size) + TIGHT * size * len(text)) / 2
    y, before = scene.top(size * 1.12) + size * 0.56, ""
    for word in scene.words:  # Un texte par mot, à la place qu'il aurait dans la ligne écrite d'un bloc.
        x = left + scene.font.width(before, size) + TIGHT * size * len(before) + (scene.font.width(word.text, size) + TIGHT * size * len(word.text)) / 2
        before += word.text + " "
        for step in range(STEPS + 1):
            yield Piece(word.text, x + SHADOW[0] * grow * step / STEPS, y + SHADOW[1] * grow * step / STEPS, size,
                        scene.start, scene.end, "#000000", spacing=TIGHT, bold=round(OUTLINE * grow), halo=False)
        yield Piece(word.text, x, y, size, scene.start, scene.end, scene.color, spacing=TIGHT, halo=False, layer=2)
