from . import capability


@capability("overlay.logo")
class Logo:
    """Keep a logo in a corner: top_left, top_right, bottom_left or bottom_right."""
    file: str
    position: str = "bottom_left"
    width: int = 200
    margin_x: int = 40
    margin_y: int = 260

    def compile(self, graph):
        x = f"W-w-{self.margin_x}" if self.position in ("top_right", "bottom_right") else self.margin_x
        y = self.margin_y if self.position in ("top_left", "top_right") else f"H-h-{self.margin_y}"
        under, logo = graph.video, graph.label("logo")
        graph.add(f"[{graph.input('-loop', 1, '-i', self.file)}:v]scale={self.width}:-1{logo}")
        graph.picture(f"{under}{logo}overlay={x}:{y}:shortest=1", "with_logo")
