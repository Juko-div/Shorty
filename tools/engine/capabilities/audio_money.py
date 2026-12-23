from . import capability
from ..sounds import mix_over, place


@capability("audio.money")
class Money:
    """Play a cash register over the voice each time an amount is said."""
    file: str
    times: tuple

    def compile(self, graph):
        mix_over(graph, graph.audio, place(graph, [self.file] * len(self.times), self.times, 0.55), "a_money")
