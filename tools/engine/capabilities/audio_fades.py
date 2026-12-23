from . import capability
from ..settings import Number


@capability("audio.fades")
class Fades:
    """Very short fades at both ends, so that cuts do not click."""
    entry: Number(least=0.001, most=1, help="Seconds.") = 0.035
    exit: Number(least=0.001, most=1, help="Seconds.") = 0.06

    def compile(self, graph):
        graph.sound(f"{graph.audio}afade=t=in:st=0:d={self.entry:.3f},"
                    f"afade=t=out:st={max(0.0, graph.duration - self.exit):.3f}:d={self.exit:.3f}", "a_faded")
