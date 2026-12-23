from . import capability
from ..graph import escaped
from ..library import check_lut, in_rgb
from ..settings import File, Number, Prepared


@capability("image.lut")
class Lut:
    """Apply the colours of a 3D table in a .cube file."""
    file: File("A .cube file.")
    strength: Number(0, 1, help="1 applies it fully, 0.5 mixes it by half with the picture.") = 1
    matrix: Prepared() = "bt709"

    def compile(self, graph):
        check_lut(self.file)
        table = f"lut3d=file='{escaped(self.file)}'"
        if self.strength == 1:
            graph.image(in_rgb(table, self.matrix))
            return
        under, before, copy, coloured = graph.video, *map(graph.label, ("before", "to_colour", "coloured"))
        graph.add(f"{under}scale=in_color_matrix={self.matrix},format=gbrp,split{before}{copy}")
        graph.add(f"{copy}{table}{coloured}")
        graph.picture(f"{coloured}{before}blend=all_mode=normal:all_opacity={self.strength:.3f},"
                      f"scale=out_color_matrix={self.matrix},format=yuv420p", "mixed")
