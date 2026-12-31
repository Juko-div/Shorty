"""Small changes to a montage. Everything is checked here, before any rendering."""
from collections.abc import Mapping
from dataclasses import dataclass, fields, replace
from numbers import Real

from .capabilities import freeze, moments_of, node, place, read, thaw, words_of
from .errors import EngineError
from .montage import Montage
from .reframing import reframe
from .settings import Prepared, finite, shown

# Fields of each correction. A star marks those that can be left out.
ACTIONS = {
    "set-title": ({"text": "New title."}, "Change the words of the title."),
    "set-word": ({"word": "Id of a word, such as w12.", "text": "Its new text."},
                 "Correct a word in the captions. Its time does not change."),
    "set-effect": ({"effect": "Name given by show.", "settings": "Object with the settings to change. null gives the default back."},
                   "Change settings of an effect. The others stay."),
    "add-effect": ({"effect": "Object with a type and its settings, as listed by the effects catalogue."},
                   "Add an effect at its usual place in the order."),
    "reframe": ({"shot*": "Number of a shot, as on the board of the clip. In place of start and end.",
                 "start*": "Seconds of the clip, or {\"word\": \"w12\"}. The start of the clip when absent.",
                 "end*": "Seconds of the clip, or a word. The end of the clip when absent.",
                 "frame*": "focus (one person), split (two people), areas (two parts of the source), wide (everything), or auto "
                           "(what Shorty would choose). Absent: the framing already there, moved or closed in.",
                 "x*": "Centre in the source, from 0 (left) to 1 (right). See it with preview.",
                 "second_x*": "Centre of the second person, for split.",
                 "move*": "Slide the frame that is there: 0.1 goes right by a tenth of the source, -0.1 left.",
                 "zoom*": "1 to 4. 1 takes the whole height of the source.", "y*": "Centre from top (0) to bottom (1), with a zoom.",
                 "shape*": "full, 4:5, 1:1, 4:3 or 16:9: shape of the picture during the passage.",
                 "top*": "For areas: [left, top, width, height] in pixels of the source.", "bottom*": "For areas, like top."},
                "Change the framing of one passage. The rest of the clip does not change."),
    "remove-effect": ({"effect": "Name given by show."}, "Remove an effect."),
    "move-cut": ({"start*": "Seconds in the source.", "end*": "Seconds in the source."},
                 "Move the start, the end or both. Captions, sounds and framing follow."),
}
ORDER = ("frame.", "image.", "intro.", "overlay.", "captions.", "audio.replace", "audio.bleep", "audio.money", "audio.loudness",
         "audio.fades", "audio.accents")
NEAR = 0.15  # Seconds between a word and its copy in a caption plan.


@dataclass(frozen=True)
class Corrected:
    montage: Montage
    moments: tuple   # When the changes show, in seconds of the clip.
    lost: tuple      # What followed a word that the cut leaves out.
    warnings: tuple


def named(montage):
    """Effects of a clip by name. The second of a kind is « type#2 »."""
    found = {}
    for item in (*montage.nodes, *([montage.captions] if montage.captions else [])):
        name, number = item.type, 1
        while name in found:
            number += 1
            name = f"{item.type}#{number}"
        found[name] = item
    return found


def settings_of(effect):
    """Settings of an effect that an author can change, without those left to their default."""
    return {field.name: thaw(getattr(effect, field.name)) for field in fields(effect)
            if not isinstance(effect.kinds[field.name], Prepared) and getattr(effect, field.name) != field.default}


def add(nodes, new):
    """Put an effect at its usual place, after those of its rank."""
    index = max(number for number, item in enumerate(nodes, 1) if _rank(item) <= _rank(new))
    return *nodes[:index], new, *nodes[index:]


def correct(montage, edits, widen=None, camera=None):
    """Apply corrections in order. `widen(montage, start, end)` analyses what a longer cut adds, `camera` looks at the source."""
    if not isinstance(edits, (list, tuple)) or not edits:
        raise EngineError("invalid_edit", "Expected a list with at least one correction", allowed=list(ACTIONS))
    work = _Work(montage, widen, camera)
    for number, edit in enumerate(edits, 1):
        try:
            work.apply(edit)
        except EngineError as error:
            error.details.setdefault("edit", number)
            raise
    result = work.montage
    if montage.to_json() == result.to_json():
        raise EngineError("invalid_edit", "These corrections change nothing")
    return Corrected(result, work.moments(), tuple(work.lost), tuple(work.warnings))


class _Work:
    def __init__(self, montage, widen, camera):
        self.montage, self.widen, self.camera = montage, widen, camera
        self.touched, self.lost, self.warnings = [], [], []

    def apply(self, edit):
        name = edit.get("action") if isinstance(edit, Mapping) else edit
        if not isinstance(edit, Mapping) or not isinstance(name, str) or name not in ACTIONS:
            raise EngineError("unknown_action", f"Unknown correction: {shown(name)}", allowed=list(ACTIONS))
        action = edit["action"]
        optional = {name.rstrip("*"): name.endswith("*") for name in ACTIONS[action][0]}
        given = {key: value for key, value in edit.items() if key != "action"}
        wrong = [f"unknown field « {key} »" for key in given if key not in optional]
        wrong += [f"« {key} » is missing" for key, free in optional.items() if not free and key not in given]
        if wrong:
            raise EngineError("invalid_edit", f"{action}: {'; '.join(wrong)}", allowed=list(optional))
        getattr(self, "_" + action.replace("-", "_"))(**given)

    def _set_title(self, text):
        names = [name for name, item in named(self.montage).items() if item.type == "overlay.title"]
        if not names:
            raise EngineError("no_effect", "This clip has no title. Add one with add-effect and overlay.title",
                              allowed=list(named(self.montage)))
        self._set_effect(names[0], {"text": text, "file": None})

    def _set_word(self, word, text):
        if not isinstance(text, str) or not text.strip():
            raise EngineError("invalid_edit", "set-word: « text » cannot be empty", word=word)
        if set(text) & set("{}\\"):  # They are commands in a subtitle file.
            raise EngineError("invalid_edit", "set-word: « text » cannot hold {, } or \\", word=word)
        montage, text = self.montage, " ".join(text.split())
        old = next((item for item in montage.words if item["id"] == word), None)
        if old is None:
            raise EngineError("unknown_word", f"Unknown word: {shown(word)}. The words and their ids are listed by show", word=word)
        captions, drawn = montage.captions, False
        if captions and captions.plan:
            start = (montage.passage or (montage.start,))[0]
            plan, drawn = _reworded(captions.plan, old, text, start)
            if not drawn:
                raise EngineError("invalid_edit", f"« {old['text']} » is not in the scenes of captions.drawn. Change its "
                                  "setting « plan » with set-effect", word=word)
            captions = node(captions.type, **{**_all(captions), "plan": plan})

        def corrected(words):
            return tuple({**item, "text": text} if item["id"] == word else item for item in words)

        nodes = tuple(replace(item, corrected=freeze(corrected(item.corrected)))
                      if item.type == "captions.written" and item.corrected else item for item in montage.nodes)
        self.montage = replace(montage, words=corrected(montage.words), nodes=nodes, captions=captions)
        if not captions and not any(item.type in ("captions.written", "captions.animated") for item in nodes):
            self.warnings.append("This clip has no captions: the corrected word is not shown.")
        for name, item in named(self.montage).items():
            if item.type == "audio.bleep" and word in words_of(item):
                self.warnings.append(f"« {text} » is still muted by {name}. Change its setting « words » to hear it.")
        self.touched.append(("word", word))

    def _set_effect(self, effect, settings):
        old = self._find(effect)
        if not isinstance(settings, Mapping) or not settings:
            raise EngineError("invalid_edit", "set-effect: « settings » must be an object", effect=effect)
        values = {**_all(old), **settings}
        self._put(old, node(old.type, **{key: value for key, value in values.items()
                                         if value is not None or key not in old.kinds}))

    def _add_effect(self, effect):
        new, montage = read(effect), self.montage
        if new.type.startswith("frame.") and not getattr(new, "during", ()):
            raise EngineError("invalid_edit", "The framing cannot be added. Change it with set-effect, or add a frame.window "
                              "with « during » for a moment only", effect=new.type)
        if new.type == "captions.drawn":
            if montage.captions:
                raise EngineError("invalid_edit", "This clip already has drawn captions", effect=new.type)
            self.montage = replace(montage, captions=new)
        else:
            self.montage = replace(montage, nodes=add(montage.nodes, new))
        self.touched.append(("effect", new))

    def _reframe(self, **edit):
        old = self.montage.nodes[0]
        frame, passage, notes = reframe(self.montage, edit, self.camera)
        self.montage = replace(self.montage, nodes=(frame, *self.montage.nodes[1:]))
        self.touched = [entry for entry in self.touched if entry[1] is not old]
        self.touched.append(("passage", passage))
        self.warnings += notes

    def _remove_effect(self, effect):
        old = self._find(effect)
        if old is self.montage.nodes[0]:
            raise EngineError("invalid_edit", "A clip cannot do without its framing", effect=effect)
        self.touched.append(("gone", place(old, self.montage.clock)))
        self._put(old, None)

    def _move_cut(self, start=None, end=None):
        montage = self.montage
        if start is None and end is None:
            raise EngineError("invalid_edit", "move-cut: give « start », « end » or both")
        start, end = montage.start if start is None else start, montage.end if end is None else end
        if not finite(start) or not finite(end):
            raise EngineError("invalid_cut", "move-cut: expected seconds")
        duration = round(end - start, 6)
        try:
            recut = montage.recut(start, duration)
        except EngineError as error:
            if error.code != "not_analysed" or self.widen is None:
                raise
            wider, warnings = self.widen(montage, start, end)
            self.warnings += warnings
            recut = wider.recut(start, round(min(end, wider.known[1]) - start, 6))  # The source may end just before.
        self.montage = recut.montage
        self.lost += recut.lost
        self.touched.append(("cut", None))

    def _find(self, name):
        found = named(self.montage)
        if not isinstance(name, str) or name not in found:
            raise EngineError("no_effect", f"This clip has no effect « {shown(name)} »", allowed=list(found))
        return found[name]

    def _put(self, old, new):
        montage = self.montage
        if old is montage.captions:
            self.montage = replace(montage, captions=new)
        else:
            nodes = [new if item is old else item for item in montage.nodes]
            self.montage = replace(montage, nodes=tuple(item for item in nodes if item is not None))
        self.touched = [entry for entry in self.touched if entry[1] is not old]
        if new is not None:
            self.touched.append(("effect", new))

    def moments(self):
        """A few moments worth looking at, on the final clip."""
        montage, clock, times = self.montage, self.montage.clock, []
        for kind, what in self.touched:
            if kind == "cut":
                times += [0.0, montage.duration]
            elif kind == "passage":
                times += [what[0] + (what[1] - what[0]) * part for part in (0.1, 0.5, 0.9)]
            elif kind == "word":
                word = clock.word(what)
                times += [(word["start"] + word["end"]) / 2 - montage.start] if word else []
            else:
                item = place(what, clock) if kind == "effect" else what
                found = moments_of(item) if item else []
                if item and item.type == "overlay.title":
                    found = [min(1.0, (item.end or montage.duration) / 2)]
                times += found or ([montage.duration / 2] if item else [])
        last = max(0.0, montage.duration - 0.1)
        return tuple(sorted({round(max(0.0, min(time, last)), 2) for time in times}))


def _all(effect):
    return {key: getattr(effect, key) for key in effect.kinds}


def _rank(item):
    return next((index for index, prefix in enumerate(ORDER) if item.type.startswith(prefix)), len(ORDER))


def _bare(text):
    return "".join(letter for letter in str(text).casefold() if letter.isalnum())


def _reworded(value, word, text, start):
    """Copy a caption plan with another text for one word. Say whether the word was found."""
    if isinstance(value, Mapping):
        copy, found = dict(value), False
        near = isinstance(value.get("start"), Real) and abs(value["start"] + start - word["start"]) <= NEAR
        for key, item in value.items():
            if near and key in ("text", "word") and isinstance(item, str) and _bare(item) == _bare(word["text"]):
                copy[key], found = text.upper() if len(item) > 1 and item.isupper() else text, True
            elif isinstance(item, (Mapping, tuple)):
                copy[key], inside = _reworded(item, word, text, start)
                found = found or inside
        return copy, found
    if isinstance(value, tuple):
        parts = [_reworded(item, word, text, start) for item in value]
        return tuple(part for part, _ in parts), any(found for _, found in parts)
    return value, False
