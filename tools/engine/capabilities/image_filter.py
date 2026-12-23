from . import capability
from ..settings import Text


@capability("image.filter")
class Filter:
    """FFmpeg filters written by the user, applied as they are."""
    text: Text("Such as « hue=s=0.7,eq=contrast=1.1 ».")

    def compile(self, graph):
        graph.image(self.text)
