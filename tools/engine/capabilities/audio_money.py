from . import capability
from ..settings import File, Instant, Several
from ..sounds import mix_over, place


@capability("audio.money")
class Money:
    """Play a cash register over the voice each time an amount is said."""
    times: Several(Instant(), least=1)
    file: File("Another sound than the cash register.") = None

    def compile(self, graph):
        mix_over(graph, graph.audio, place(graph, [self.file] * len(self.times), self.times, 0.55), "a_money")
