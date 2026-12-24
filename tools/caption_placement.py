"""Keep a group of words off the person. The style draws, and the whole block moves until it covers nothing it should not."""
from dataclasses import replace

HEIGHTS = tuple(step / 100 for step in range(12, 84, 4))  # Above and below, the buttons of the applications.
COLUMNS = ((0.5, 1.0), (0.26, 0.4), (0.74, 0.4), (0.2, 0.28), (0.8, 0.28))  # Middle and width: all of it, then one side.
AROUND = 0.35        # Seconds looked at before and after the group.
ENOUGH = 0.03        # Part of the text that can touch the person without harm.
FACE = 0.12          # Part of the face added around it, for the hair and the chin.


class Seen:
    """What stands in the picture during a group of words, in pixels."""

    def __init__(self, subject, start, end, width, height):
        near = [item for item in subject if start - AROUND <= item[0] <= end + AROUND]
        near = near or sorted(subject, key=lambda item: abs(item[0] - start))[:1]
        faces = [item[1] for item in near if item[1]]
        self.face, self.person, self.beside = (), (), None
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
        return (*self.person, *self.face) if what == "person" else self.face


def boxes(pieces, scene):
    """The room taken by each text."""
    for piece in pieces:
        if not piece.box:
            wide, tall = (piece.font or scene.font).width(piece.text, piece.size), piece.size * 0.9
            yield piece.x - wide / 2, piece.y - tall / 2, piece.x + wide / 2, piece.y + tall / 2


def covered(pieces, scene, obstacles):
    """Part of the text that lies on the obstacles."""
    if any(piece.box and piece.box[0] >= scene.width for piece in pieces):
        return 0.0  # A full card hides the picture: there is nobody to avoid.
    whole = hidden = 0.0
    for left, top, right, bottom in boxes(pieces, scene):
        whole += (right - left) * (bottom - top)
        hidden += max((max(0.0, min(right, item[2]) - max(left, item[0])) * max(0.0, min(bottom, item[3]) - max(top, item[1]))
                       for item in obstacles), default=0.0)
    return hidden / whole if whole else 0.0


def clear(style, scene, seen, last=None):
    """Draw where the text covers nothing. Return the pieces and their place, that the next group prefers to a new one."""
    first, found = list(style.draw(scene)), None
    for what in dict.fromkeys((getattr(style, "AVOID", "face"), "face")):  # A very close shot leaves no room around the person.
        obstacles = seen.avoided(what)
        if not last and covered(first, scene, obstacles) <= ENOUGH:
            return first, None
        found = _best(style, scene, obstacles, _letters(first), last)
        if found[0] <= ENOUGH:
            break
    return found[1], None if found[2] == (scene.position, 0.5) else found[2]


def _letters(pieces):
    return max((piece.size for piece in pieces if not piece.box), default=1.0)


def _best(style, scene, obstacles, usual, last):
    best, before = None, last or (scene.position, 0.5)
    for middle, part in COLUMNS:
        for height in sorted({scene.position, before[0], *HEIGHTS}):
            moved = replace(scene, position=height, centre=scene.width * middle, room=min(scene.room, scene.width * part))
            pieces = list(style.draw(moved))
            hidden, smaller = covered(pieces, moved, obstacles), 1 - min(1.0, _letters(pieces) / usual)
            cost = (12 * max(0.0, hidden - ENOUGH) + 1.6 * smaller + 0.5 * abs(height - scene.position) + 0.2 * abs(middle - 0.5)
                    + 0.7 * abs(height - before[0]) + 0.5 * abs(middle - before[1]))
            if best is None or cost < best[3]:
                best = hidden, pieces, (height, middle), cost
    return best
