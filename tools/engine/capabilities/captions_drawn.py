from collections.abc import Mapping
from dataclasses import replace

from . import capability, freeze
from .captions_ass import HIDDEN
from .captions_written import LAYOUT
from ..errors import EngineError
from ..settings import Choice, Flag, Kind, Number, Prepared

STYLES = ("spatial", "editorial", "editorial_hybrid", "editorial_cinema", "kinetic", "kinetic_stack", "belmar_stack",
          "motion", "motion_broll", "broll", "typo_broll")
SHORTEST = 0.02


class Scenes(Kind):
    """Checks the frame of a plan. Each style then checks what its scenes hold."""
    name = "plan"

    def read(self, value):
        scenes = value.get("scenes") if isinstance(value, Mapping) else None
        if not isinstance(scenes, tuple) or not scenes or not all(isinstance(scene, Mapping) for scene in scenes):
            raise ValueError('expected {"scenes": [...]} with at least one scene')
        for scene in scenes:
            for key in ("start", "end"):
                if key not in scene:
                    raise ValueError(f"a scene has no « {key} »")
            _timed(scene)
        return value


def _timed(value):
    """Refuse a time that is not a number, wherever it is in a scene."""
    for key, item in value.items() if isinstance(value, Mapping) else enumerate(value):
        if key in ("start", "end"):
            Number().read(item)
        elif isinstance(item, (Mapping, tuple)):
            _timed(item)


@capability("captions.drawn")
class DrawnCaptions:
    """Captions drawn picture by picture, laid over the clip in a second encoding. Goes in `captions`, not in `nodes`."""
    style: Choice(*STYLES)
    layout: LAYOUT = "full"
    plan: Scenes("Scenes written by an author, timed from the start of the passage. Without it, they come from the words.") = None
    masked: Flag("Hide swear words behind stars, when there is no plan.") = False
    hidden: HIDDEN = ()
    words: Prepared() = ()

    def arrange(self, clock):
        if self.plan is None or not clock.moved:
            return self
        scenes = tuple(filter(None, (cut(scene, clock) for scene in self.plan["scenes"])))
        return replace(self, plan=freeze({**self.plan, "scenes": scenes})) if scenes else None

    def compile(self, graph):
        raise EngineError("not_prepared", "Drawn captions need a second encoding: use Montage.captions")


def cut(item, clock):
    """Copy of a scene, a line or a word on the clip. None when nothing of it is left."""
    result = dict(item)
    if "start" in item and "end" in item:
        result["start"], result["end"] = max(0.0, clock.slide(item["start"])), min(clock.duration, clock.slide(item["end"]))
        if result["end"] - result["start"] < SHORTEST:
            return None
    for key, value in item.items():
        if isinstance(value, Mapping):
            part = cut(value, clock)
            if part is None and key == "hero":  # The scene is built around this word.
                return None
            result[key] = part or {}
        elif isinstance(value, tuple) and value and all(isinstance(part, Mapping) for part in value):
            result[key] = tuple(filter(None, (cut(part, clock) for part in value)))
            if not result[key] and key in ("words", "lines"):
                return None
    return result
