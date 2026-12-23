from pathlib import Path
from typing import Any, Optional

from . import capability
from ..crops import moving

STILLS = (".png", ".jpg", ".jpeg", ".webp")


@capability("frame.shots")
class Shots:
    """Shots chosen one by one, each with a start, an end and a composition.

    Compositions: wide, focus, split, panels, typography and broll. With a `base` framing, the shots
    are laid over it. Without one they follow each other and cover the whole clip.
    """
    shots: tuple
    source_size: tuple
    size: tuple
    fps: float
    base: Optional[Any] = None
    title_space: int = 0

    def compile(self, graph):
        filmed = [index for index, shot in enumerate(self.shots) if shot["frame"] != "broll"]
        branches = [graph.label("shot_source") for _ in filmed]
        source, under = graph.source(), None
        if self.base:
            if branches:
                graph.video = graph.label("base_source")
                graph.add(f"{source}split={len(branches) + 1}{graph.video}{''.join(branches)}")
            self.base.compile(graph)
            under = graph.video
        elif len(branches) > 1:
            graph.add(f"{source}split={len(branches)}{''.join(branches)}")
        else:
            branches = [source]
        sources, results = dict(zip(filmed, branches)), []
        for index, shot in enumerate(self.shots):
            start, end, branch = shot["start"], shot["end"], sources.get(index)
            if not self.base:
                trimmed = graph.label("trimmed")
                graph.add(f"{branch}trim=start={start:.6f}:end={end:.6f}{trimmed}")
                branch = trimmed
            result = graph.label("shot")
            composed = getattr(self, "_" + shot["frame"])(graph, shot, branch)
            clock = "" if self.base else ",format=yuv420p,setpts=PTS-STARTPTS"
            graph.add(f"{composed},setsar=1{clock}{result}")
            results.append(result)
            if self.base:
                graph.picture(f"{under}{result}overlay=eof_action=pass:"
                              f"enable='gte(t,{start:.6f})*lt(t,{end:.6f})'", "with_shot")
                under = graph.video
        if not self.base:
            graph.picture(f"{''.join(results)}concat=n={len(results)}:v=1:a=0", "framed")

    def _wide(self, graph, shot, source):
        return source + self._fit(self.size[1])

    def _fit(self, height):
        width = self.size[0]
        return (f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")

    def _typography(self, graph, shot, source):
        return f"{source}scale={self.size[0]}:{self.size[1]},drawbox=color=0x191922:t=fill"

    def _focus(self, graph, shot, source):
        return source + self._around(shot["x"], self.size[1], shot.get("track", ()), shot["end"])

    def _split(self, graph, shot, source):
        half = self.size[1] // 2
        return self._stacked(graph, source, self._around(shot["x"], half), self._around(shot["second_x"], half))

    def _stacked(self, graph, source, top, bottom):
        first, second, above, below = map(graph.label, ("first", "second", "above", "below"))
        graph.add(f"{source}split{first}{second}")
        graph.add(f"{first}{top}{above}")
        graph.add(f"{second}{bottom}{below}")
        return f"{above}{below}vstack"

    def _around(self, center, height, track=(), end=0):
        """Fill the width with the part of the source centred on a position between 0 and 1."""
        width, (source_w, source_h) = self.size[0], self.source_size
        crop_w = int(min(source_w, source_h * width / height)) // 2 * 2
        crop_h = int(min(source_h, source_w * height / width)) // 2 * 2

        def left(x):
            return int(max(0, min(source_w - crop_w, source_w * x - crop_w / 2))) // 2 * 2

        x = left(center)
        if track:
            first, last = track[0], track[-1]
            x = moving([(0, first[0], left(first[1])),
                        *((a[0], b[0], left(a[1]), left(b[1])) for a, b in zip(track, track[1:])),
                        (last[0], max(end, last[0]), left(last[1]))])
        return f"crop={crop_w}:{crop_h}:x='{x}':y=(ih-oh)/2,scale={width}:{height}"

    def _panels(self, graph, shot, source):
        """The person above, and what stands on the other side of the seam below."""
        (width, height), source_w = self.size, self.source_size[0]
        seam = int(source_w * shot["seam"]) // 2 * 2
        panel_h = (height - (140 if height > width else 100)) // 2
        halves = (0, seam), (seam, source_w - seam)
        (person_x, person_w), (graphic_x, graphic_w) = halves if shot["x"] < shot["seam"] else halves[::-1]
        face = source_w * shot["x"] - person_x
        crop_w = max(int(person_w * 0.75), int(2 * min(face, person_w - face)))
        crop_w = min(person_w, crop_w // 2 * 2)
        crop_x = int(max(0, min(person_w - crop_w, face - crop_w / 2))) // 2 * 2
        return self._stacked(
            graph, source,
            f"crop={crop_w}:ih:{person_x + crop_x}:0,{self._fit(panel_h - self.title_space)},"
            f"pad={width}:{height - panel_h}:0:{self.title_space}",
            f"crop={graphic_w}:ih:{graphic_x}:0,{self._fit(panel_h)}")

    def _broll(self, graph, shot, source):
        (width, height), start, length = self.size, shot["start"], shot["end"] - shot["start"]
        still = Path(shot["media"]).suffix.lower() in STILLS
        media = graph.input(*(("-loop", 1, "-framerate", self.fps) if still else ("-stream_loop", -1)), "-i", shot["media"])
        wider, x = width, "(iw-ow)/2"
        if shot["motion"] != "none":
            wider, done = int(width * 1.12) // 2 * 2, f"min(1,t/{length:.6f})"
            x = f"(iw-ow)*({done if shot['motion'] == 'pan_right' else f'1-{done}'})"
        return (f"[{media}:v]fps={self.fps},setpts=PTS-STARTPTS,"
                f"scale={wider}:{height}:force_original_aspect_ratio=increase:force_divisible_by=2,"
                f"crop={width}:{height}:x='{x}':y=(ih-oh)/2,trim=duration={length:.6f},setpts=PTS+{start:.6f}/TB")
