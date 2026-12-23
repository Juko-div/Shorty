from . import capability


@capability("image.filter")
class Filter:
    """FFmpeg filters written by the user, applied as they are."""
    text: str

    def compile(self, graph):
        graph.image(self.text)
