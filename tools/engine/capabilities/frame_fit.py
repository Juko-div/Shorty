from . import capability
from ..settings import Number, Several


@capability("frame.fit")
class Fit:
    """Show the whole source inside `size`, with black bars."""
    size: Several(Number(whole=True, least=2), 2, help="Width and height, in pixels.") = (1080, 1920)

    def compile(self, graph):
        width, height = self.size
        graph.picture(f"{graph.source()}scale={width}:{height}:force_original_aspect_ratio=decrease:"
                      f"force_divisible_by=2,pad={width}:{height}:(ow-iw)/2:(oh-ih)/2,setsar=1", "framed")
