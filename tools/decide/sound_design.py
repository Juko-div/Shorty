"""Place sounds as an editor does, when a plan asks « "sfx": "auto" ». The result is ordinary « audio.sfx » effects.

What the reference clips do, and what is followed here:
- the opening catches attention: a glitch on the first picture, then a riser whose peak falls on the first event;
- clicks fall on the words of the opening sentence as they appear, then they stop;
- each change of shot has its sound, never the same twice in a row: pop, camera flash, pop, shutter;
- one deep hit under a strong word, rarely;
- the clicks come back later, once, for a strong sentence.
"""
from tools.caption_styles import GROUPING, Word, grouped
from tools.decide.words import nearest, said
from tools.engine.capabilities import node, place
from tools.engine.library import sounds
from tools.engine.settings import Moving

# The first sound that is installed is used. Those of « local » are not in the repository.
GLITCH = ("local/glitch_hit", "glitch")
RISER = ("local/riser_short",)
CLICK = ("local/mouse_click", "kenney/click_001")
SHOTS = (("local/pop_lid", "kenney/pluck_001"), ("local/camera_flash", "single_lens_reflex_shutter"),
         ("local/pop_bubble", "kenney/pluck_001"), ("local/shutter", "single_lens_reflex_shutter"))
HIT = ("local/boom_low",)
VOLUMES = {"glitch": 0, "riser": -3, "click": -2, "shot": 1, "hit": -2}  # Decibels, on sounds of equal loudness.
OPENING, CLICKS = 3.0, 9          # Seconds and number of clicks of the opening.
CLOSE = 0.12                      # Seconds between two clicks.
APART = 0.45                      # Seconds between two changes of shot that are both heard.
JUMP = 150                        # Pixels of the source: a new person, and not a small correction of the framing.
AGAIN = 7.0                       # Seconds without clicks before they come back.
RARE = 6.0                        # Seconds between two deep hits.


def cuts(montage):
    """Changes of camera in the source."""
    from tools.reframer import detect_camera_cuts_ffmpeg

    return detect_camera_cuts_ffmpeg(montage.source, montage.start, montage.end)[1:-1]


def shots(montage, cuts=()):
    """When the picture changes, in seconds of the clip: windows, new framings, and `cuts` found in the source."""
    found = set(cuts)
    for item in montage.nodes:
        placed = place(item, montage.clock) if item.type.startswith("frame.") else None
        if placed is None:
            continue
        if item.type == "frame.window":
            found |= {time for span in placed.during or () for time in span}
            continue  # The people followed inside a window do not change its shot.
        if item.type == "frame.shots":
            found |= {shot["start"] for shot in getattr(placed, "shots", ())}
        for key, kind in placed.kinds.items():
            steps = getattr(placed, key) if isinstance(kind, Moving) else None
            if isinstance(steps, tuple):
                found |= {after[0] for before, after in zip(steps, steps[1:]) if abs(after[2] - before[2]) >= JUMP}
    kept = []
    for time in sorted(found):
        if 0.3 < time < montage.duration - 0.3 and (not kept or time - kept[-1] >= APART):
            kept.append(round(time, 3))
    return kept


def design(words, strong, changes, start, duration):
    """Choose the sounds of a clip. `strong` are the ids of the words that stand out, `changes` the changes of shot."""
    known = sounds()
    heard = [Word(word["id"], word["text"], round(word["start"] - start, 3), round(word["end"] - start, 3), word["id"] in strong,
                  word.get("segment")) for word in said(words, start, start + duration) if word["start"] >= start]
    placed, clicked = [], []

    def play(names, role, time, word=None):
        name = next((name for name in names if name in known), None)
        if name:
            placed.append((name, VOLUMES[role], {"word": word} if word else nearest(words, start, start + duration, round(time, 3)), time))

    def click(group):
        for word in group:
            free = all(abs(word.start - time) > CLOSE for time in (*clicked, *changes))
            if free and word.start > CLOSE:
                clicked.append(word.start)
                play(CLICK, "click", word.start, word.id)

    play(GLITCH, "glitch", 0.0)
    events = [time for time in (*changes, *(word.start for word in heard if word.strong)) if time > 0.8]
    if events and min(events) <= 6.0:
        play(RISER, "riser", min(events))
    click([word for word in heard if word.start <= OPENING][:CLICKS])
    for number, time in enumerate(changes):
        play(SHOTS[number % len(SHOTS)], "shot", time)
    hits = []
    for word in heard:
        if (word.strong and word.start > OPENING and all(abs(word.start - time) > RARE for time in hits)
                and all(abs(word.start - time) > APART for time in changes)):
            hits.append(word.start)
            play(HIT, "hit", word.start, word.id)
    for group, begin, end in grouped(heard, {**GROUPING, "words": 8, "letters": 60, "in_window": 8}, duration):
        if (any(word.strong for word in group) and begin - max(clicked, default=0.0) >= AGAIN and len(group) >= 3
                and not any(begin <= time < end for time in changes)):
            click(group)
            break
    return _effects(placed)


def _effects(placed):
    found = {}
    for name, volume, moment, time in sorted(placed, key=lambda item: item[3]):
        found.setdefault((name, volume), []).append((moment, time))
    for (name, _), moments in found.items():
        print(f"[Shorty] Son {name} à {', '.join(f'{time:.2f}' for _, time in moments)} s.")
    return [node("audio.sfx", sound=name, times=[moment for moment, _ in moments], volume=volume) for (name, volume), moments in found.items()]
