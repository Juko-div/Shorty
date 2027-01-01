import math
from dataclasses import replace
from pathlib import Path

from . import Effect, capability
from .frame_duo import AREA
from ..crops import moving, position_at
from ..settings import Choice, File, Filmed, Kind, Number, PassageTime, Several

STILLS = (".png", ".jpg", ".jpeg", ".webp")
NEEDS = {"wide": (), "typography": (), "focus": ("x",), "split": ("x", "second_x"), "panels": ("x", "seam"),
         "areas": ("top", "bottom"), "broll": ("media",)}
SHAPES = {"full": None, "4:5": 5 / 4, "1:1": 1, "4:3": 3 / 4, "16:9": 9 / 16}  # Height of the picture for a width of 1.
FLASH = 0.05  # Seconds: a shot left shorter by a cut joins the one beside it.
CLOSEST = 4  # Largest zoom: the picture of a 1080p source is already very soft.


class Track(Kind):
    """Positions of a face: [time in the passage, centre between 0 and 1]."""
    name = "track"

    def read(self, value):
        points = Several(Several(Number(), 2)).read(value)  # A time is negative when the clip was lengthened before it.
        if any(x < 0 for _, x in points):
            raise ValueError("expected a centre between 0 and 1")
        return points

    def place(self, value, clock):
        return tuple((clock.slide(time), x) for time, x in value)


SHOT = Filmed(
    {"start": PassageTime(), "end": PassageTime(), "frame": Choice(*NEEDS)},
    {"x": Number(0, 1, help="Centre of the person, for focus, split and panels."),
     "y": Number(0, 1, help="Centre from top to bottom, for focus. It only matters with a zoom."),
     "zoom": Number(1, CLOSEST, help="For focus: 1 takes the whole height of the source, 2 half of it."),
     "shape": Choice(*SHAPES, help="For focus: shape of the picture, on black when it is not « full »."),
     "second_x": Number(0, 1, help="Centre of the second person, for split."),
     "seam": Number(0.2, 0.8, help="Limit between the person and the graphic, for panels."),
     "top": AREA,
     "bottom": AREA,
     "track": Track("Moves of the person, for focus: [time, centre] points in order."),
     "media": File("Picture or video, for broll."),
     "motion": Choice("none", "pan_left", "pan_right", help="For broll."),
     "picture_start": PassageTime(help="First picture taken. Before it, that picture stands still while the sound goes on."),
     "picture_end": PassageTime(help="Where the pictures taken stop. After it, the last one stands still.")})


def _without_flashes(shots, joins):
    """Give a shot of one picture to its neighbour of the same piece."""
    kept = []
    for index, shot in enumerate(shots):
        if kept and kept[-1]["end"] - kept[-1]["start"] < FLASH and kept[-1]["end"] not in joins:
            shot = {**shot, "start": kept.pop()["start"]}
        elif kept and shot["end"] - shot["start"] < FLASH and shot["start"] not in joins and (index + 1 == len(shots) or shot["end"] in joins):
            kept[-1] = {**kept[-1], "end": shot["end"]}
            continue
        kept.append(shot)
    return kept


@capability("frame.shots")
class Shots:
    """Shots chosen one by one, each with a start, an end and a composition.

    wide shows the whole source, focus one person, split two people, panels a person and a graphic, areas two
    parts of the source chosen by the author, broll another media, typography a plain background for captions.
    The correction « reframe » changes one passage of them, whatever the framing of the clip.
    With a `base` framing, the shots are laid over it. Without one they follow each other and cover the whole passage.
    """
    shots: Several(SHOT, least=1)
    source_size: Several(Number(whole=True, least=2), 2, help="Width and height of the source.")
    size: Several(Number(whole=True, least=2), 2, help="Width and height of the clip.") = (1080, 1920)
    fps: Number(least=1, help="Rate of the source.") = 30
    base: Effect("A « frame.* » effect.") = None
    title_space: Number(whole=True, least=0, help="Height kept for a title above panels.") = 0

    def check(self):
        for shot in self.shots:
            missing = [name for name in NEEDS[shot["frame"]] if name not in shot]
            if missing:
                raise ValueError(f"a {shot['frame']} shot needs {', '.join(missing)}")
            if shot["frame"] == "broll" and not self.base:
                raise ValueError("a broll shot needs a base framing")
            for name in NEEDS["areas"] if shot["frame"] == "areas" else ():
                x, y, width, height = shot[name]
                if min(width, height) < 2 or x + width > self.source_size[0] or y + height > self.source_size[1]:
                    raise ValueError(f"the {name} area is empty or leaves the source, which is {self.source_size[0]}x{self.source_size[1]}")

    def arrange(self, clock):
        if not clock.moved:
            return self
        shots = [shot for shot in self.shots if shot["start"] < clock.duration and shot["end"] > 0]
        if not self.base:  # The shots are cut from the source, so they stop with the clip.
            shots = [{**shot, "start": max(0.0, shot["start"]), "end": min(clock.duration, shot["end"])} for shot in shots]
            if clock.parts:
                shots = _without_flashes(sorted(shots, key=lambda shot: shot["start"]), [part.slide(part.left) for part in clock.parts[1:]])
        return replace(self, shots=tuple(shots)) if shots else self.base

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
                trimmed, (first, last, still) = graph.label("trimmed"), self._taken_between(shot)
                graph.add(f"{branch}trim=start={first:.6f}:end={last:.6f}{trimmed}")
                branch = trimmed
            result = graph.label("shot")
            composed = getattr(self, "_" + shot["frame"])(graph, shot, branch)
            clock = "" if self.base else f",format=yuv420p,setpts=PTS-STARTPTS{still}"
            graph.add(f"{composed},setsar=1{clock}{result}")
            results.append(result)
            if self.base:
                graph.picture(f"{under}{result}overlay=eof_action=pass:"
                              f"enable='gte(t,{start:.6f})*lt(t,{end:.6f})'", "with_shot")
                under = graph.video
        if not self.base:
            graph.picture(f"{''.join(results)}concat=n={len(results)}:v=1:a=0", "framed")

    def _taken_between(self, shot):
        """Pictures taken for a shot, and what keeps the first and the last one still until the shot is full."""
        start, end = shot["start"], shot["end"]
        first, last = max(start, shot.get("picture_start", start)), min(end, shot.get("picture_end", end))
        if last - first < 2 / self.fps:
            return start, end, ""

        def pictures(left, right):
            return math.ceil(right * self.fps - 1e-6) - math.ceil(left * self.fps - 1e-6)

        before, after = pictures(start, first), pictures(last, end)
        return first, last, f",tpad=start={before}:start_mode=clone:stop={after}:stop_mode=clone" if before or after else ""

    def _wide(self, graph, shot, source):
        return source + self._fit(self.size[1])

    def _fit(self, height):
        width = self.size[0]
        return (f"scale={width}:{height}:force_original_aspect_ratio=decrease:force_divisible_by=2,"
                f"pad={width}:{height}:(ow-iw)/2:(oh-ih)/2")

    def _typography(self, graph, shot, source):
        return f"{source}scale={self.size[0]}:{self.size[1]},drawbox=color=0x191922:t=fill"

    def _focus(self, graph, shot, source):
        width, height = self.size
        tall = self._tall(shot)
        bars = f",pad={width}:{height}:0:{(height - tall) // 2}" if tall < height else ""
        return source + self._around(shot["x"], tall, shot.get("track", ()), shot["end"], shot.get("zoom", 1), shot.get("y")) + bars

    def _tall(self, shot):
        """Height of the picture of a « focus » in the clip."""
        shape = SHAPES[shot.get("shape", "full")]
        return self.size[1] if shape is None else min(self.size[1], int(self.size[0] * shape) // 2 * 2)

    def _split(self, graph, shot, source):
        half = self.size[1] // 2
        return self._stacked(graph, source, self._around(shot["x"], half), self._around(shot["second_x"], half))

    def _stacked(self, graph, source, top, bottom):
        first, second, above, below = map(graph.label, ("first", "second", "above", "below"))
        graph.add(f"{source}split{first}{second}")
        graph.add(f"{first}{top}{above}")
        graph.add(f"{second}{bottom}{below}")
        return f"{above}{below}vstack"

    def _areas(self, graph, shot, source):
        """Each area fills its half. What does not fit is cut on the sides, so that nothing is stretched."""
        width, half = self.size[0], self.size[1] // 2

        def filled(area):
            x, y, crop_w, crop_h = self._filled(area)
            return f"crop={crop_w}:{crop_h}:{x}:{y},scale={width}:{half}"

        return self._stacked(graph, source, filled(shot["top"]), filled(shot["bottom"]))

    def _filled(self, area):
        """What is kept of an area: left edge, top edge, width and height in the source."""
        width, half = self.size[0], self.size[1] // 2
        x, y, wide, high = area
        crop_w = max(2, int(min(wide, high * width / half)) // 2 * 2)
        crop_h = max(2, int(min(high, wide * half / width)) // 2 * 2)
        return x + (wide - crop_w) // 2, y + (high - crop_h) // 2, crop_w, crop_h

    def _taken(self, height, zoom=1):
        """Width and height taken in the source to fill the width of the clip."""
        width, (source_w, source_h) = self.size[0], self.source_size
        return (int(min(source_w, source_h * width / height) / zoom) // 2 * 2,
                int(min(source_h, source_w * height / width) / zoom) // 2 * 2)

    def shown(self, shot, time):
        """Parts of the source that a shot shows at a moment: left edge, top edge, width and height. None for all of it."""
        (source_w, source_h), kind = self.source_size, shot["frame"]
        if kind == "areas":
            return [self._filled(shot[name]) for name in NEEDS["areas"]]

        def around(center, height, zoom=1, middle=None):
            crop_w, crop_h = self._taken(height, zoom)
            top = (source_h - crop_h) / 2 if middle is None else max(0, min(source_h - crop_h, source_h * middle - crop_h / 2))
            return max(0, min(source_w - crop_w, source_w * center - crop_w / 2)), top, crop_w, crop_h

        if kind == "split":
            return [around(shot[name], self.size[1] // 2) for name in ("x", "second_x")]
        if kind == "focus":
            track = shot.get("track") or ((0, shot["x"]),)
            steps = tuple((a[0], b[0], a[1], b[1]) for a, b in zip(track, track[1:]))
            center = position_at(steps, max(time, track[0][0])) if steps else track[0][1]
            return [around(center, self._tall(shot), shot.get("zoom", 1), shot.get("y"))]
        return None

    def _around(self, center, height, track=(), end=0, zoom=1, middle=None):
        """Fill the width with the part of the source centred on a position between 0 and 1."""
        width, (source_w, source_h) = self.size[0], self.source_size
        crop_w, crop_h = self._taken(height, zoom)

        def left(x):
            return int(max(0, min(source_w - crop_w, source_w * x - crop_w / 2))) // 2 * 2

        top = "(ih-oh)/2" if middle is None else int(max(0, min(source_h - crop_h, source_h * middle - crop_h / 2))) // 2 * 2
        x = left(center)
        if track:
            first, last = track[0], track[-1]
            x = moving([(0, first[0], left(first[1])),
                        *((a[0], b[0], left(a[1]), left(b[1])) for a, b in zip(track, track[1:])),
                        (last[0], max(end, last[0]), left(last[1]))])
        return f"crop={crop_w}:{crop_h}:x='{x}':y={top},scale={width}:{height}"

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
        if shot.get("motion", "none") != "none":
            wider, done = int(width * 1.12) // 2 * 2, f"min(1,t/{length:.6f})"
            x = f"(iw-ow)*({done if shot['motion'] == 'pan_right' else f'1-{done}'})"
        return (f"[{media}:v]fps={self.fps},setpts=PTS-STARTPTS,"
                f"scale={wider}:{height}:force_original_aspect_ratio=increase:force_divisible_by=2,"
                f"crop={width}:{height}:x='{x}':y=(ih-oh)/2,trim=duration={length:.6f},setpts=PTS+{start:.6f}/TB")
