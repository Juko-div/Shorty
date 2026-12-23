from . import capability

DURATION = 0.72


def pixel_filter():
    # Long first steps let the mosaic register, then accelerate towards detail.
    sizes = (96, 72, 52, 36, 24, 16, 10, 6, 4)
    edges = (0, 0.11, 0.21, 0.30, 0.39, 0.47, 0.54, 0.61, 0.67, DURATION)
    return ",".join(
        f"pixelize=w={size}:h={size}:enable='gte(t,{edges[i]:.2f})*lt(t,{edges[i + 1]:.2f})'"
        for i, size in enumerate(sizes)
    )


@capability("intro.pixel")
class Pixel:
    """Open on a mosaic that resolves into the picture."""

    def compile(self, graph):
        graph.picture(f"{graph.video}{pixel_filter()}", "opened")
