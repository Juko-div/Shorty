from . import capability


@capability("image.exposure")
class Exposure:
    """Brighten or darken the picture, in photographic stops."""
    stops: float

    def compile(self, graph):
        graph.image(f"exposure={self.stops:.2f}")
