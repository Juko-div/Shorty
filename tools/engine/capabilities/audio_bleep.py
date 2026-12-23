from dataclasses import replace

from . import capability
from ..settings import Choice, Prepared, Several, Span, WordId
from ..sounds import mix_over, place

PADDING, SHORTEST, SMALLEST_GAP = 0.08, 0.1, 0.15


def joined(intervals):
    """Join the intervals that nearly touch, so that the voice does not come back for an instant."""
    merged = []
    for start, end in sorted(intervals, key=lambda item: item[0]):
        if merged and start <= merged[-1][1] + SMALLEST_GAP:
            merged[-1] = merged[-1][0], max(merged[-1][1], end)
        else:
            merged.append((start, end))
    return merged


def padded(start, end, duration):
    """Cover the whole word, whose limits are only approximate."""
    return round(max(0.0, start - PADDING), 3), round(min(duration, end + PADDING), 3)


@capability("audio.bleep")
class Bleep:
    """Mute the voice on some words and play a sound instead, from 0.08 s before each word to 0.08 s after.

    Captions still show the word, see their setting `masked`.
    """
    words: Several(WordId()) = ()
    intervals: Several(Span(), help="Other moments to mute.") = ()
    sound: Choice("duck", "coin", "bell", "sine", help="sine is the usual 1000 Hz tone.") = "duck"
    files: Prepared() = ()

    def arrange(self, clock):
        muted = list(self.intervals)
        for name in self.words:
            word = clock.word(name)
            start = max(0.0, word["start"] - clock.start)
            end = max(start + SHORTEST, min(clock.end - clock.start, word["end"] - clock.start))
            muted.append(padded(round(start, 3), round(end, 3), clock.duration))
        muted = tuple(joined(item for item in muted if item[0] < item[1]))
        return replace(self, words=(), intervals=muted) if muted else None

    def compile(self, graph):
        inside = "+".join(f"between(t,{start:.3f},{end:.3f})" for start, end in self.intervals)
        graph.sound(f"{graph.audio}volume=enable='{inside}':volume=0", "a_muted")
        voice = graph.audio
        if self.files:
            beeps = place(graph, self.files, [start for start, _ in self.intervals], 1.0)
        else:
            beeps = graph.label("a_beep")
            graph.add_sound(f"sine=frequency=1000:sample_rate=48000:duration={max(0.5, graph.duration):.2f},"
                            f"volume='if({inside},6.40,0)':eval=frame{beeps}")
        mix_over(graph, voice, beeps, "a_bleeped")
