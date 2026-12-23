from . import capability
from ..settings import Number


@capability("image.sharpen")
class Sharpen:
    """Sharpen the picture. A negative amount softens it."""
    amount: Number(-2, 5) = 0.8

    def compile(self, graph):
        graph.image(f"unsharp=5:5:{self.amount:.2f}:5:5:0.0")
