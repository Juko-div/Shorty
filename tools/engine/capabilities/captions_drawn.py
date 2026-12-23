from collections.abc import Mapping

from . import capability


@capability("captions.drawn")
class DrawnCaptions:
    """Captions drawn picture by picture by a style: editorial, spatial, kinetic or motion.

    They are laid over an encoded clip, in a second encoding. See Montage.captions.
    """
    style: str
    layout: str
    plan: Mapping
    words: tuple = ()
    hidden: tuple = ()

    def compile(self, graph):
        raise ValueError("Drawn captions need a second encoding: use Montage.captions")
