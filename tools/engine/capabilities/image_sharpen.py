from . import capability


@capability("image.sharpen")
class Sharpen:
    amount: float = 0.8

    def compile(self, graph):
        graph.image(f"unsharp=5:5:{self.amount:.2f}:5:5:0.0")
