"""Les mots forts et les nombres tapent en géant, seuls à l'écran. Les autres mots passent petits au même endroit."""
from . import Piece

FONT = ("DrukWideBold.ttf", "Montserrat-Black.ttf")
COLOR, ACCENT = "#FFFFFF", "#FFFFFF"
POSITION = 0.5
GROUP = {"words": 6, "letters": 40, "pause": 0.5, "hold": 0.6}
HIT = (r"\fscx175\fscy175\blur14\alpha&H90&\t(0,90,0.5,\fscx96\fscy96\blur0\alpha&H00&)\t(90,170,\fscx100\fscy100)"
       r"\frz2\t(90,130,\frz-1.4)\t(130,180,\frz0)")


def draw(scene):
    for word, after in zip(scene.words, (*scene.words[1:], None)):
        until, text = after.start if after else scene.end, word.text.strip(",;:").upper()
        big = word.strong or any(map(str.isdigit, text))
        size = scene.fitted(text, scene.width * scene.scale * (0.26 if big else 0.062))
        yield Piece(text, scene.width / 2, scene.top(size) + size / 2, size, word.start, until,
                    scene.accent if big else scene.color, HIT if big else "")
