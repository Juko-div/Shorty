from . import capability


@capability("frame.blur")
class Blur:
    """Show the whole source over a blurred copy of itself, in 1080x1920."""

    def compile(self, graph):
        source, back, front = graph.source(), graph.label("back"), graph.label("front")
        graph.add(f"{source}scale=1080:1920:force_original_aspect_ratio=increase,"
                  f"crop=1080:1920,boxblur=25:5,colorchannelmixer=aa=0.7{back}")
        graph.add(f"{source}scale=1080:-2:flags=bicubic{front}")
        graph.picture(f"{back}{front}overlay=(W-w)/2:(H-h)/2", "framed")
