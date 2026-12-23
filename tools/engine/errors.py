"""Refusals that a program can act on."""

CODES = {
    "unknown_effect": "No effect has this name. `allowed` lists the names.",
    "unknown_setting": "The effect has no such setting. `allowed` lists its settings.",
    "missing_setting": "A setting without default is absent.",
    "invalid_setting": "The value is not permitted. `allowed` describes what is.",
    "invalid_montage": "The montage is not readable: wrong JSON, unknown field or wrong value.",
    "unknown_word": "A time or an effect names a word that is not in the montage.",
    "invalid_cut": "The start or the duration of the cut is not a usable number.",
    "not_analysed": "The cut leaves the part of the source that was analysed, given in `allowed`.",
    "not_prepared": "The effect needs files that only the renderer writes.",
}


class EngineError(ValueError):
    """`code` never changes. The message is for people."""

    def __init__(self, code, message, **details):
        super().__init__(message)
        self.code, self.details = code, details

    def to_dict(self):
        return {"code": self.code, "message": str(self), **self.details}
