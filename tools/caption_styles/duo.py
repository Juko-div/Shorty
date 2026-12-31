"""Deux mots à la fois sur une seule ligne, un mot long reste seul. Sans effet. Pour un écran partagé, où le texte doit cacher peu d'image."""
from . import Group, Piece, lines

FONT = ("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf")
COLOR, ACCENT = "#FFFFFF", "#FFFFFF"
POSITION = 0.54
STEADY = (0.54, 0.58, 0.62, 0.66)   # One height for the whole clip, asked for by the user: the first that leaves the faces alone.
GROUP = {"hold": 0.35}
SIZE = 92
BACKGROUND = "shadow"   # Chosen by the user on 31 December 2026, over a box.
TIGHT = -0.05   # Between the letters, chosen by the user on 30 December 2026, with a stronger shadow.
LONG = 7        # Letters of a word that stays alone.


def _letters(word):
    return sum(letter.isalnum() for letter in word.text)


def _together(one, two):
    return (max(_letters(one), _letters(two)) < LONG and one.segment == two.segment and two.start - one.end < 0.5
            and one.text[-1:] not in ".!?…")


def plan(words):
    """The fewest groups. A word left alone is rather a long one, and a number stays with the word before it."""
    best = [(0.0, ())]
    for end in range(1, len(words) + 1):
        word = words[end - 1]
        paid, parts = best[end - 1]
        split = end > 1 and word.text[:1].isdigit() and _together(words[end - 2], word) and len(parts[-1]) == 1
        ways = [(paid + 1 + max(0, LONG - _letters(word)) * 0.1 + split, (*parts, (word,)))]
        if end > 1 and _together(words[end - 2], word):
            paid, parts = best[end - 2]
            comma = words[end - 2].text[-1:] in ",;:"
            ways.append((paid + 1 + 0.5 * comma, (*parts, (words[end - 2], word))))
        best.append(min(ways, key=lambda way: way[0]))
    for part in best[-1][1]:
        yield Group(part, part[0].start, part[-1].end)


def draw(scene):
    for word, text, x, y, size, _ in lines(scene, SIZE * scene.scale, 2, space=0.2):
        yield Piece(text, x, y, size, scene.start, scene.end, "#000000", tags=r"\blur4\alpha&H48&", layer=0, spacing=TIGHT, bold=2, halo=False)
        yield Piece(text, x, y, size, scene.start, scene.end, scene.color, spacing=TIGHT)
