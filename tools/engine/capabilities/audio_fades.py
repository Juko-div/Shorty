from . import capability


@capability("audio.fades")
class Fades:
    """Very short fades at both ends, so that cuts do not click."""
    entry: float
    exit: float
    duration: float

    def compile(self, graph):
        graph.sound(f"{graph.audio}afade=t=in:st=0:d={self.entry:.3f},"
                    f"afade=t=out:st={max(0.0, self.duration - self.exit):.3f}:d={self.exit:.3f}", "a_faded")
