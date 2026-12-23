from . import capability
from ..errors import EngineError
from ..settings import Number, Prepared, Several

DURATION = 0.60


@capability("intro.flash")
class Flash:
    """Open on a white silhouette of the people on screen. Left out when none is recognised."""
    size: Several(Number(whole=True, least=2), 2, help="Width and height of the clip.") = (1080, 1920)
    mask: Prepared() = None  # Raw RGBA pictures.
    mask_size: Prepared() = None
    fps: Prepared() = None
    made_for: Prepared() = None  # Start of the clip that the mask was drawn on.

    def compile(self, graph):
        if not self.mask:
            raise EngineError("not_prepared", "The silhouette is not drawn: use tools.render")
        mask = graph.input("-f", "rawvideo", "-pixel_format", "rgba", "-video_size", "x".join(map(str, self.mask_size)),
                           "-framerate", self.fps, "-i", self.mask)
        under, white = graph.video, graph.label("white")
        graph.add(f"[{mask}:v]scale={self.size[0]}:{self.size[1]}:flags=bilinear,format=yuva420p{white}")
        graph.picture(f"{under}{white}overlay=eof_action=pass:repeatlast=0:enable='lt(t,{DURATION})'", "opened")
