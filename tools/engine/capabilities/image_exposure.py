from . import capability
from ..settings import Number


@capability("image.exposure")
class Exposure:
    """Brighten or darken the picture, in photographic stops."""
    stops: Number(-3, 3, help="0.2 is light, 1 doubles the light.")

    def compile(self, graph):
        graph.image(f"exposure={self.stops:.2f}")
