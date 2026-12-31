"""Refusals that a program can act on."""

CODES = {
    "unknown_effect": "No effect has this name. `allowed` lists the names.",
    "unknown_setting": "The effect has no such setting. `allowed` lists its settings.",
    "missing_setting": "A setting without default is absent.",
    "invalid_setting": "The value is not permitted. `allowed` describes what is.",
    "invalid_montage": "The montage is not readable: wrong JSON, unknown field or wrong value.",
    "retired_captions": "The clip was made with a caption style that was removed. It can only be rendered again.",
    "unknown_word": "A time or an effect names a word that is not in the montage.",
    "invalid_cut": "The start or the duration of the cut is not a usable number.",
    "not_analysed": "The cut leaves the part of the source that was analysed, given in `allowed`.",
    "unknown_action": "No correction has this name. `allowed` lists them.",
    "invalid_edit": "A correction lacks a field, has a wrong one, or cannot apply to this clip.",
    "no_effect": "The clip does not have this effect. `allowed` lists those it has.",
    "no_clip": "No clip stands at this path.",
    "no_montage": "The decisions of this clip were not kept, or belong to an earlier render. Render it again.",
    "source_missing": "The source video is no longer where it was.",
    "source_changed": "The source video is not the one that was rendered.",
    "missing_file": "A logo, a font, a sound or another file used by the clip is absent.",
    "render_failed": "The clip could not be written. The message says why. Nothing was replaced.",
    "internal_error": "Shorty has a defect here. The message helps to report it.",
    "unknown_sound": "The library has no sound with this name. `allowed` gives close ones, the command sounds lists them all.",
    "unreadable_file": "A file exists but cannot be used. The message says why.",
    "not_prepared": "The effect needs files that only the renderer writes.",
}


class EngineError(ValueError):
    """`code` never changes. The message is for people."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.details = code, details

    def to_dict(self):
        return {"code": self.code, "message": str(self), **self.details}
