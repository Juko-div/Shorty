from . import capability
from ..settings import Choice, File, Instant, Number, Several


@capability("overlay.end_card")
class EndCard:
    """Show a picture until the end of the clip."""
    file: File()
    start: Instant('Usually {"from": "end", "offset": -3}.')
    position: Choice("bottom_center", "top_center", "center") = "bottom_center"
    width: Number(least=1) = 760
    margin_y: Number() = 230
    crop: Several(Number(0, 1), 2, help="Band of the file to keep: its top, then its height, as fractions.") = None

    def compile(self, graph):
        y = {"center": "(H-h)/2", "top_center": self.margin_y}.get(self.position, f"H-h-{self.margin_y}")
        crop = f"crop=iw:ih*{self.crop[1]}:0:ih*{self.crop[0]}," if self.crop else ""
        under, card = graph.video, graph.label("end_card")
        graph.add(f"[{graph.input('-loop', 1, '-i', self.file)}:v]{crop}scale={self.width}:-1{card}")
        graph.picture(f"{under}{card}overlay=(W-w)/2:{y}:enable='gte(t,{self.start:.2f})':shortest=1", "with_end_card")
