"""Kinetic : deux ou trois lignes décalées qui se remplissent au fil de la voix. Les petits mots vont par deux, un mot long reste seul. Le mot fort est écrit au pinceau, en rouge puis en orange."""
from dataclasses import replace

from . import Group, font
from ._composed import Row, slid

FONT, BRUSH = ("SF-Pro-Display-Bold.otf", "Helvetica-Bold.ttf"), ("Yellowtail-Regular.ttf",)
COLOR, ACCENT, ORANGE = "#FFFFFF", "#F20C1A", "#F57E12"
POSITION = 0.54
GROUP = {"hold": 0.7}
SIZE, WRITTEN = 96, 138     # Letters and brush, in pixels.
LEADING, CLIMB = 0.9, 1.0   # Between two feet of lines, in parts of SIZE. The second one is for a line with the brush.
STEP = 0.45                 # Least shift between the first line and the last one, in parts of SIZE.
SEEN = 0.25                 # A smaller shift between two lines looks like a mistake: they are aligned.
SMALL = 4                   # Letters of a small word.
WEAK = set("""a an the i i'm i've i'll you he she it it's we they me him her us them my your his its our their this that these those there
    to of in on at for from with by as and or but so if than then is are was were be been am do does did have has had can could will would not
    just because when what who how which like okay ok yeah yes oh uh um well about into onto over out up down off got get gets let let's
    going gonna gotta really actually very too also some any all more much here now then what's that's there's he's she's you're they're we're
    don't didn't doesn't can't won't isn't i'd you'd we'd something anything thing things guy guys dude man le la les un une des du de et ou mais donc si je tu il elle on nous vous ils elles ce cette ça c'est
    est sont a ai as ont à au aux en dans pour par sur avec que qui ne pas plus me te se mon ton son ma ta sa""".split())

MEANT = set("""think know believe feel realize understand remember decide choose focus
    lead leads become becomes create creates shape shapes drive drives""".split())  # They deserve the brush.
ORDERS = set("control master protect build create guard own discipline train audit".split())  # In brackets when they open a phrase.
OBJECTS = {"me", "him", "them", "us", "it"}  # Weak words that can end a phrase.


def plan(words):
    asked = any(word.strong for word in words)
    for number, part in enumerate(_best(words, 7, _phrase)):
        written = {word.id for word in part if word.strong} if asked else _written(part)
        opened = not asked and number >= 3 and len(part) > 1 and _bare(part[0]) in ORDERS
        color = "orange" if number % 2 and not asked else "red"
        found = [replace(word, look={"brush": word.id in written, "color": color if word.id in written else "white"}) for word in part]
        if opened:  # An order that opens the phrase: [Control]
            found = [replace(word, look={"brush": False, "color": "white"}) for word in found]
            found[0] = replace(found[0], text=f"[{_bare(part[0]).capitalize()}]", look={"brush": False, "color": "orange"})
        yield Group(tuple(found), part[0].start, part[-1].end)


def draw(scene):
    size, most = SIZE * scene.scale, scene.across()
    rows = []
    for line in _best(scene.words, min(3, most), _line):
        parts = [Row((word,), font(BRUSH), WRITTEN * scene.scale) if word.look["brush"] else Row((word,), scene.font, size, -0.05)
                 for word in line]
        rows.append((parts, sum(part.wide for part in parts) + 0.24 * size * (len(parts) - 1)))
    column = max(wide for _, wide in rows)
    if len(rows) > 1:
        column = max(column, min(wide for _, wide in rows) + STEP * size)
    shrink = min(1.0, scene.room / column)
    size, column = size * shrink, column * shrink
    rows = [([replace(part, size=part.size * shrink) for part in parts], wide * shrink) for parts, wide in rows]
    feet, inks = [], []
    for number, (parts, _) in enumerate(rows):
        brush = any(part.words[0].look["brush"] for row in rows[max(0, number - 1):number + 1] for part in row[0])
        feet.append(feet[-1] + size * (CLIMB if brush else LEADING) if number else 0.0)
        inks += [(feet[-1] + part.ink[0] - _foot(part), feet[-1] + part.ink[1] - _foot(part)) for part in parts]
    above = min(top for top, _ in inks)
    start = scene.top(max(bottom for _, bottom in inks) - above) - above
    chosen = {"red": scene.accent, "orange": ORANGE if scene.accent == ACCENT else scene.accent, "white": scene.color}
    edge = None
    for number, (parts, wide) in enumerate(rows):
        left = scene.centre - column / 2 + (column - wide) * (number / (len(rows) - 1) if len(rows) > 1 else 0.5)
        left = edge = edge if edge is not None and abs(left - edge) < SEEN * size else left
        for part in parts:
            look, top = part.words[0].look, start + feet[number] - _foot(part) + part.ink[0]
            for _, piece in part.pieces(left, top, scene.end, chosen[look["color"]], halo=not look["brush"], layer=3 if look["brush"] else 1):
                yield slid(replace(piece, tags=r"\fad(0,120)"), 0, 6, 100, "AA", 150)
            left += part.wide + 0.24 * size


def _foot(part):
    """From the middle of a line down to the foot of its letters."""
    return part.font.base * part.size


def _bare(word):
    return word.text.strip("><.,!?:;\"“”—-()[]…").replace("’", "'").lower()


def _letters(word):
    return sum(letter.isalnum() for letter in word.text)


def _written(words):
    """The word for the brush: one that carries the meaning, rather the last ones. Small talk has none."""
    def worth(item):
        rank, word = item
        bare = _bare(word)
        return _letters(word) + 3 * (rank == len(words) - 1) + 4 * (bare in MEANT)
    found = [item for item in enumerate(words) if _bare(item[1]) not in WEAK and _letters(item[1]) >= 3]
    return {max(found, key=worth)[1].id} if len(words) > 1 and found else set()


def _opens(word):
    """A capital letter on a small word: a new sentence, in a transcript without full stops."""
    return word.text[:1].isupper() and _bare(word) in WEAK and not _bare(word).startswith("i")


def _best(words, most, cost):
    """Cut the words in parts of at most `most` words, the cheapest way. `cost(part, previous, following, rank)`."""
    count, best = len(words), {(0, 0): (0.0, ())}  # (words placed, length of the last part): cost and parts.
    for end in range(1, count + 1):
        for size in range(1, min(most, end) + 1):
            part, following = words[end - size:end], words[end] if end < count else None
            ways = [(paid + cost(part, parts[-1] if parts else (), following, len(parts)), (*parts, part))
                    for (placed, _), (paid, parts) in best.items() if placed == end - size]
            best[end, size] = min(ways, key=lambda way: way[0])
    return min((way for (placed, _), way in best.items() if placed == count), key=lambda way: way[0], default=(0, ()))[1]


def _phrase(part, previous, following, rank):
    """What it costs to show these words together."""
    def pause(one, other):
        return 9 if other.segment != one.segment or other.start - one.end > 0.8 else (
            7 if one.text[-1:] in ".!?…" else 2.5 if one.text[-1:] in ",;:" or other.start - one.end >= 0.24 or _opens(other) else 0)
    letters, count = sum(map(_letters, part)), len(part)
    paid = {1: 5, 2: 2, 6: 0.6, 7: 2}.get(count, 0) + max(0, letters - 24) * 0.7
    paid += sum(pause(one, other) for one, other in zip(part, part[1:]))
    if count == 1 and part[0].end - part[0].start < 0.35:
        paid += 2                                      # Too short to be read alone.
    if following:
        paid += 0 if pause(part[-1], following) else 1.5 + 2 * (_bare(part[-1]) in WEAK - OBJECTS) + 3 * following.text[:1].isdigit()  # GTA 6
    return paid


def _line(part, previous, following, rank):
    """What it costs to write these words on one line."""
    apart = 2 * (following is not None and following.text[:1].isdigit())
    letters, brush = [_letters(word) for word in part], any(word.look["brush"] for word in part)
    small = [count <= SMALL for count in letters]
    if len(part) == 1:
        paid = 0 if brush or letters[0] > 6 else 0.6 if not small[0] else 1.2 if rank == 0 else 3
    elif len(part) == 2:
        paid = (0 if all(small) else 0.4 if any(small) else 1.2) + max(0, sum(letters) - 10) + (brush and not any(small))
    else:
        paid = (0.9 if all(small) and not brush else 3) + max(0, sum(letters) - 9)
    if previous and len(previous) == len(part):
        paid += 0.9 if len(part) > 1 or not small[0] else 2
    return paid + apart + (4 if len(part) > 2 and not previous and not following else 0) + (0, 0, 0, 1.5, 4, 4, 4)[min(rank, 6)]
