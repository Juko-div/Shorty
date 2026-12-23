from typing import Optional

from . import capability


@capability("overlay.end_card")
class EndCard:
    """Show a card until the end of the clip: bottom_center, top_center or center.

    `crop` keeps a horizontal band of the file: its top, then its height, as fractions.
    """
    file: str
    start: float
    position: str = "bottom_center"
    width: int = 760
    margin_y: int = 230
    crop: Optional[tuple] = None

    def compile(self, graph):
        y = {"center": "(H-h)/2", "top_center": self.margin_y}.get(self.position, f"H-h-{self.margin_y}")
        crop = f"crop=iw:ih*{self.crop[1]}:0:ih*{self.crop[0]}," if self.crop else ""
        under, card = graph.video, graph.label("end_card")
        graph.add(f"[{graph.input('-loop', 1, '-i', self.file)}:v]{crop}scale={self.width}:-1{card}")
        graph.picture(f"{under}{card}overlay=(W-w)/2:{y}:enable='gte(t,{self.start:.2f})':shortest=1", "with_end_card")
