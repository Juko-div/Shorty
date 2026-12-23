from dataclasses import replace

from . import capability
from ..settings import File, Number


@capability("audio.replace")
class Replace:
    """Play the sound of another file instead of the source, such as a mix that is already finished.

    Goes before the other « audio.* » effects.
    """
    file: File("Video or sound.")
    start: Number(help="Seconds of the file that match the start of the first cut. They follow the cut.") = 0

    def arrange(self, clock):
        return replace(self, start=round(self.start - clock.shift, 6)) if clock.shift else self

    def compile(self, graph):
        graph.add_sound(f"{graph.audio}anullsink")
        graph.sound(f"[{graph.input('-ss', f'{self.start:.3f}', '-i', self.file)}:a]anull", "a_replaced")
