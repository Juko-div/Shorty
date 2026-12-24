"""Keep a group of words off the person. The style draws, and the whole block moves until it covers nothing it should not."""
from dataclasses import dataclass, replace

HEIGHTS = tuple(step / 100 for step in range(12, 84, 4))  # Above and below, the buttons of the applications.
COLUMNS = ((0.5, 1.0), (0.26, 0.4), (0.74, 0.4), (0.2, 0.28), (0.8, 0.28))  # Middle and width: all of it, then one side.
AROUND = 0.35        # Seconds looked at before and after the group.
ENOUGH = 0.03        # Part of the text that can touch the person without harm.
SMALLEST = 0.75      # A free place that makes the letters smaller than this is not worth it.
WHITE = 0.72         # Light of a square, from 0 to 1, above which light letters are hard to read.
FACE = 0.12          # Part of the face added around it, for the hair and the chin.


class Seen:
    """What stands in the picture during a group of words, in pixels."""

    def __init__(self, subject, start, end, width, height, busy=()):
        """`busy` are the places already taken in the clip, as (start, end, box): its title, its logo."""
        near = [item for item in subject if start - AROUND <= item[0] <= end + AROUND]
        near = near or sorted(subject, key=lambda item: abs(item[0] - start))[:1]
        faces = [item[1] for item in near if item[1]]
        self.face, self.person, self.beside = (), (), None
        lights = [item[3] for item in near if len(item) > 3]
        self.light = [[sum(int(light[row][column]) for light in lights) / len(lights) / 9 for column in range(len(lights[0][0]))]
                      for row in range(len(lights[0]))] if lights else ()
        self.size, self.busy = (width, height), tuple(box for begin, stop, box in busy if begin < end and start < stop)
        edges = [item[4] for item in near if len(item) > 4]
        self.edges = (min(edge[0] for edge in edges) * height, max(edge[1] for edge in edges) * height) if edges else ()
        if faces:
            left, top, right, bottom = (pick(face[side] for face in faces) for side, pick in enumerate((min, min, max, max)))
            wide, tall = (right - left) * FACE, (bottom - top) * FACE
            self.face = (((left - wide) * width, (top - 2 * tall) * height, (right + wide) * width, (bottom + tall) * height),)
        bands = [[item[2][index] for item in near if item[2] and item[2][index]] for index in range(max((len(item[2]) for item in near), default=0))]
        if any(bands):
            tall = height / len(bands)
            self.person = tuple((min(span[0] for span in band) * width, index * tall, max(span[1] for span in band) * width, (index + 1) * tall)
                                for index, band in enumerate(bands) if band)
        if self.face:
            head = self.face[0]
            level = [span for span in self.person if span[3] > top * height and span[1] < bottom * height - 1] or [head]
            self.beside = (min(head[0], *(span[0] for span in level)), width - max(head[2], *(span[2] for span in level)), (head[1] + head[3]) / 2, bottom * height)

    def avoided(self, what):
        return (*self.busy, *(self.person if what == "person" else ()), *self.face)

    def crossed(self, pieces, scene):
        """The text stands across the edge of a wide picture, half on it and half on the black."""
        taken = list(boxes(pieces, scene))
        if not taken:
            return False
        top, bottom = min(box[1] for box in taken), max(box[3] for box in taken)
        return any(top + 6 < edge < bottom - 6 for edge in self.edges if 0 < edge < self.size[1])

    def glare(self, pieces, scene):
        """Part of the letters that lies on a white background, where light letters fade."""
        if not self.light:
            return 0.0
        tall, wide, found = self.size[1] / len(self.light), self.size[0] / len(self.light[0]), []
        for left, top, right, bottom in boxes(pieces, scene):
            row = self.light[max(0, min(len(self.light) - 1, int((top + bottom) / 2 / tall)))]
            for part in (0.1, 0.5, 0.9):
                column = int((left + (right - left) * part) / wide)
                found.append(row[max(0, min(len(row) - 1, column))] > WHITE)
        return sum(found) / len(found) if found else 0.0


def texts(pieces):
    """Only the letters, without the drawings."""
    return [piece for piece in pieces if getattr(piece, "text", None) and not piece.shape and not piece.box]


def boxes(pieces, scene):
    """The room taken by each text."""
    for piece in texts(pieces):
        if piece.text:
            wide, tall = (piece.font or scene.font).width(piece.text, piece.size, piece.spacing), piece.size * 0.9 * piece.stretch
            yield piece.x - wide / 2, piece.y - tall / 2, piece.x + wide / 2, piece.y + tall / 2


def covered(pieces, scene, obstacles):
    """Part of the text that lies on the obstacles."""
    whole = hidden = 0.0
    for left, top, right, bottom in boxes(pieces, scene):
        whole += (right - left) * (bottom - top)
        hidden += max((max(0.0, min(right, item[2]) - max(left, item[0])) * max(0.0, min(bottom, item[3]) - max(top, item[1]))
                       for item in obstacles), default=0.0)
    return hidden / whole if whole else 0.0


@dataclass(frozen=True)
class Drawn:
    """A group of words drawn somewhere, and what is wrong with the place."""
    pieces: list
    place: tuple        # (height, middle), from 0 to 1.
    hidden: float       # Part of the text that lies on the person or on the title.
    glare: float        # Part of the text on a white background.
    crossed: bool       # The text stands across the edge of the picture.
    smaller: float      # What the letters lost to fit there.

    @property
    def right(self):
        return self.hidden <= ENOUGH and self.glare < 0.3 and not self.crossed and self.smaller <= 1 - SMALLEST


def _drawn(style, scene, seen, what, place, usual=None):
    pieces = list(style.draw(scene))
    sizes = [piece.size for piece in texts(pieces)]
    smaller = 1 - min(1.0, min(sizes, default=1) / min(usual), max(sizes, default=1) / max(usual)) if usual else 0.0
    return Drawn(pieces, place, covered(pieces, scene, seen.avoided(what)), seen.glare(pieces, scene), seen.crossed(pieces, scene), smaller)


def clear(style, scene, seen, last=None):
    """Draw where the text covers nothing. Return the pieces and their place, that the next group prefers to a new one."""
    usual = (scene.position, 0.5)
    for what in dict.fromkeys((getattr(style, "AVOID", "face"), "face")):  # A very close shot leaves no room around the person.
        first = _drawn(style, scene, seen, what, usual)
        if any(getattr(piece, "full", False) for piece in first.pieces):
            return first.pieces, last  # A full card hides the picture: there is nobody to avoid.
        if not last and first.right:
            return first.pieces, None
        found = _best(style, scene, seen, what, [piece.size for piece in texts(first.pieces)] or [1.0], last)
        if found.right:
            break
    return found.pieces, None if found.place == usual else found.place


def _best(style, scene, seen, what, sizes, last):
    """The cheapest place."""
    before, wander = last or (scene.position, 0.5), getattr(style, "WANDER", 0)
    left, top, right, bottom = scene.frame
    heights = [(top + height * (bottom - top)) / scene.height for height in HEIGHTS]

    def cost(found):
        height, middle = found.place
        wrong = 12 * max(0.0, found.hidden - ENOUGH) + 1.6 * found.smaller + 0.8 * found.glare + 0.8 * found.crossed
        moved = 0.7 * abs(height - before[0]) + 0.5 * abs(middle - before[1])
        if wander:  # What it costs to stay where the last group was.
            moved = wander * (last is not None and abs(height - before[0]) < 0.1 and abs(middle - before[1]) < 0.2)
        return wrong + 0.5 * abs(height - scene.position) + 0.2 * abs(middle - 0.5) + moved

    return min((_drawn(style, replace(scene, position=height, centre=left + (right - left) * middle, room=min(scene.room, (right - left) * part)),
                       seen, what, (height, middle), sizes)
                for middle, part in COLUMNS for height in sorted({scene.position, before[0], *heights})), key=cost)
