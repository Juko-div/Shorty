from . import capability
from ..settings import Choice, File, Number


@capability("overlay.logo")
class Logo:
    """Keep a logo in a corner."""
    file: File()
    position: Choice("top_left", "top_right", "bottom_left", "bottom_right") = "bottom_left"
    width: Number(least=1) = 200
    margin_x: Number() = 40
    margin_y: Number() = 260

    def compile(self, graph):
        x = f"W-w-{self.margin_x}" if self.position in ("top_right", "bottom_right") else self.margin_x
        y = self.margin_y if self.position in ("top_left", "top_right") else f"H-h-{self.margin_y}"
        under, logo = graph.video, graph.label("logo")
        graph.add(f"[{graph.input('-loop', 1, '-i', self.file)}:v]scale={self.width}:-1{logo}")
        graph.picture(f"{under}{logo}overlay={x}:{y}:shortest=1", "with_logo")
