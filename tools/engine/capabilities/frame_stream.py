from . import capability
from ..settings import Number, Several


@capability("frame.stream")
class Stream:
    """Game or screen above, webcam below. `webcam` is x, y, width, height in the source."""
    action_width: Number(whole=True, least=2, help="Width taken in the source for the upper part.")
    action_x: Number(whole=True, least=0, help="Its left edge.")
    webcam: Several(Number(whole=True, least=0), 4)

    def compile(self, graph):
        x, y, width, height = self.webcam
        action, camera, top, bottom = map(graph.label, ("action", "camera", "top", "bottom"))
        graph.add(f"{graph.source()}split=2{action}{camera}")
        for source, area, target, stream in (
            (action, f"{self.action_width}:ih:{self.action_x}:0", "1080:1280", top),
            (camera, f"{width}:{height}:{x}:{y}", "1080:640", bottom),
        ):
            graph.add(f"{source}crop={area},scale={target}:force_original_aspect_ratio=increase,"
                      f"crop={target},setsar=1{stream}")
        graph.picture(f"{top}{bottom}vstack=inputs=2", "framed")
