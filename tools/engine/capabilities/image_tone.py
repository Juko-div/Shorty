from . import capability
from ..errors import EngineError
from ..library import in_rgb
from ..settings import Number, Prepared


@capability("image.tone")
class Tone:
    """Calm a bright picture so that light text stands out: softer whites, slightly darker middle.

    Leave the settings out: Shorty measures the framed picture and chooses them. Put it after the table of colours.
    """
    darken: Number(0, 1, help="0 changes nothing, 0.2 is light, 0.4 is clearly darker. Black stays black.") = None
    lights: Number(0.4, 1, help="Level that pure white reaches. 1 changes nothing.") = None
    matrix: Prepared() = "bt709"

    def compile(self, graph):
        if self.darken is None or self.lights is None:
            raise EngineError("not_prepared", "The tone is not measured yet: use the commands of Shorty")
        points = " ".join(f"{x}/{self.at(x, self.darken, self.lights):.4f}" for x in (0, 0.15, 0.3, 0.45, 0.6, 0.75, 0.9, 1))
        graph.image(in_rgb(f"curves=interp=pchip:all='{points}'", self.matrix))

    @staticmethod
    def at(level, darken, lights):
        """What a level between 0 and 1 becomes."""
        return (level / (1 + (lights ** -4 - 1) * level ** 4) ** 0.25) ** (1 + darken)
