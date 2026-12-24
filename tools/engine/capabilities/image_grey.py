from . import capability
from ..settings import Several, Span


@capability("image.grey")
class Grey:
    """Take the colours away for a few moments, with a little more contrast."""
    during: Several(Span(), least=1, help="When it shows, such as [[{\"word\": \"w12\"}, {\"word\": \"w14\"}]].")

    def compile(self, graph):
        inside = "+".join(f"gte(t,{start:.3f})*lt(t,{end:.3f})" for start, end in self.during)
        graph.image(f"hue=s=0:enable='{inside}',lutyuv=y='clip((val-128)*1.28+128,16,235)':enable='{inside}'")
