"""Motion réécrit : une petite amorce, puis le mot fort en capitales géantes qui glisse. Une phrase entièrement forte passe sur une carte pleine."""
from itertools import groupby

from . import CREAM, RED, Piece, font

FONT, LEAD = ("NeueHaasDisplayBlack.ttf", "SF-Pro-Display-Black.otf"), ("NeueHaasDisplayBold.ttf", "SF-Pro-Display-Bold.otf")
COLOR, ACCENT = CREAM, RED
POSITION = 0.56
GROUP = {"words": 6, "letters": 32, "pause": 0.5, "hold": 0.45}
SMALL, LARGE, CARD = 0.07, 0.2, 0.24    # Parts of the width.
ARRIVALS = ((0, 0.6), (0.6, 0), (-0.6, 0))   # Where the strong word comes from, in parts of its size. Never from the line above.
FLICKER = r"\alpha&H00&\t(30,31,\alpha&HD0&)\t(65,66,\alpha&H00&)\t(95,96,\alpha&H90&)\t(125,126,\alpha&H00&)"


def draw(scene):
    if len(scene.words) > 1 and all(word.strong for word in scene.words):
        yield from _card(scene)
        return
    rows = []
    for strong, words in groupby(scene.words, key=lambda word: word.strong):
        words = list(words)
        most = scene.across(1 if strong else 4)
        for part in (words[index:index + most] for index in range(0, len(words), most)):
            used, share = (scene.font, LARGE) if strong else (font(LEAD), SMALL)
            size, text = scene.width * scene.scale * share, " ".join(_text(word) for word in part)
            rows.append((part, used, min(size, size * scene.room / max(1, used.width(text, size)))))
    shrink = min(1.0, scene.height * 0.6 / sum(size for _, _, size in rows))
    top = scene.top(sum(size for _, _, size in rows) * shrink * 0.94)
    for words, used, size in rows:
        size *= shrink
        left = scene.centre - used.width(" ".join(map(_text, words)), size) / 2
        for word in words:
            width = used.width(_text(word), size)
            x, y = left + width / 2, top + size * 0.47
            side, down = ARRIVALS[scene.number % len(ARRIVALS)]
            yield Piece(_text(word), x, y, size, word.start, scene.end, scene.accent if word.strong else scene.color,
                        FLICKER if word.strong else "", font=used,
                        move=(x + side * size, y + down * size, 140) if word.strong else None)
            left += width + used.width(" ", size)
        top += size * 0.94


def _text(word):
    return word.text.strip(",;:").upper() if word.strong else word.text


def _card(scene):
    """The words one by one, on a colour that fills the picture. The two colours swap from one card to the next."""
    ground, ink = (scene.accent, scene.color) if scene.number % 2 else (scene.color, scene.accent)
    yield Piece("", scene.width / 2, scene.height / 2, 0, scene.start, scene.end, ground, layer=3, box=(scene.width, scene.height, 0))
    for word, after in zip(scene.words, (*scene.words[1:], None)):
        size = scene.width * scene.scale * CARD
        size = min(size, size * scene.width * 0.84 / max(1, scene.font.width(_text(word), size)))
        yield Piece(_text(word), scene.width / 2, scene.height / 2, size, word.start, after.start if after else scene.end, ink,
                    r"\fscx112\fscy112\t(0,90,0.5,\fscx100\fscy100)", layer=5, halo=False)
