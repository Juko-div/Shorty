from . import capability
from ..library import in_rgb
from ..settings import Choice, Number, Prepared

NEUTRAL = {"contrast": 1, "saturation": 1, "warmth": 0, "teal_orange": 0}
LOOKS = {
    "natural": {"contrast": 1.06, "saturation": 1.08},
    "warm": {"contrast": 1.05, "saturation": 1.10, "warmth": 0.5},
    "cinema": {"contrast": 1.15, "saturation": 0.90, "teal_orange": 0.6},
}


@capability("image.color")
class Color:
    """Give a clip its colours, with a ready look, with settings, or with a look and some changes.

    Black bars stay black, and white stays white.
    """
    look: Choice(*LOOKS, help="Ready settings. " + "; ".join(
        f"{name}: " + ", ".join(f"{key} {value}" for key, value in values.items()) for name, values in LOOKS.items()) + ".") = None
    contrast: Number(0.5, 1.8, help="1 changes nothing.") = None
    saturation: Number(0, 2, help="1 changes nothing, 0 is black and white.") = None
    warmth: Number(-1, 1, help="0 changes nothing. Positive is golden, negative is blue.") = None
    teal_orange: Number(0, 1, help="0 changes nothing. Cools the shadows and warms the lights.") = None
    matrix: Prepared() = "bt709"

    def compile(self, graph):
        values = {**NEUTRAL, **LOOKS.get(self.look, {}),
                  **{key: getattr(self, key) for key in NEUTRAL if getattr(self, key) is not None}}
        if values["contrast"] != 1 or values["warmth"] or values["teal_orange"]:
            curves = (f"{name}='{self._curve(side, values)}'" for name, side in (("r", 1), ("g", 0), ("b", -1)))
            graph.image(in_rgb("curves=interp=pchip:" + ":".join(curves), self.matrix))
        if values["saturation"] != 1:
            graph.image(f"hue=s={values['saturation']:.3f}")  # « eq » moves every colour towards green.

    @staticmethod
    def _curve(side, values):
        """Points of one colour. `side` is 1 for red, -1 for blue."""
        points = ["0/0"]
        for x, lights in ((0.25, -1), (0.5, 0), (0.75, 1)):
            y = 0.5 + (x - 0.5) * values["contrast"]
            y += side * (0.24 * values["warmth"] * x * (1 - x) + 0.07 * values["teal_orange"] * lights)
            points.append(f"{x}/{min(0.98, max(0.02, y)):.4f}")
        return " ".join([*points, "1/1"])
