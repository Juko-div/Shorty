from . import capability
from ..sounds import mix_over, place


@capability("audio.bleep")
class Bleep:
    """Mute the voice on each interval and play a sound instead. Without files, a 1000 Hz tone."""
    intervals: tuple
    duration: float
    files: tuple = ()

    def compile(self, graph):
        inside = "+".join(f"between(t,{start:.3f},{end:.3f})" for start, end in self.intervals)
        graph.sound(f"{graph.audio}volume=enable='{inside}':volume=0", "a_muted")
        voice = graph.audio
        if self.files:
            beeps = place(graph, self.files, [start for start, _ in self.intervals], 1.0)
        else:
            beeps = graph.label("a_beep")
            graph.add_sound(f"sine=frequency=1000:sample_rate=48000:duration={max(0.5, self.duration):.2f},"
                            f"volume='if({inside},6.40,0)':eval=frame{beeps}")
        mix_over(graph, voice, beeps, "a_bleeped")
