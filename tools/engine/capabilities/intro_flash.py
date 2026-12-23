from . import capability

DURATION = 0.60


@capability("intro.flash")
class Flash:
    """Open on a white silhouette. The mask is a raw RGBA file prepared before rendering."""
    mask: str
    mask_size: tuple
    fps: float
    size: tuple

    def compile(self, graph):
        mask = graph.input("-f", "rawvideo", "-pixel_format", "rgba", "-video_size", "x".join(map(str, self.mask_size)),
                           "-framerate", self.fps, "-i", self.mask)
        under, white = graph.video, graph.label("white")
        graph.add(f"[{mask}:v]scale={self.size[0]}:{self.size[1]}:flags=bilinear,format=yuva420p{white}")
        graph.picture(f"{under}{white}overlay=eof_action=pass:repeatlast=0:enable='lt(t,{DURATION})'", "opened")
