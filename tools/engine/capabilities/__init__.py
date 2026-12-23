"""One file per effect. Adding a file here is enough to make its effect available.

An effect declares its settings as fields, and writes its filters in « compile ». The kind of a setting says
what is permitted, and which times follow the cut. An effect can also define:
- check(): refuse settings that do not go together, with ValueError;
- arrange(clock): last changes once its times are placed. Return None to leave the effect out.
"""
import importlib
import inspect
import pkgutil
from collections.abc import Mapping
from dataclasses import MISSING, dataclass, fields, replace
from types import MappingProxyType

from ..errors import EngineError
from ..settings import GONE, Kind, Prepared, kind_of, shown

_TYPES = {}


def capability(name):
    """Register an effect under the name written in montages."""
    def register(cls):
        if name in _TYPES:
            raise ValueError(f"Two effects are named {name}")
        cls.type = name
        effect = dataclass(frozen=True)(cls)
        effect.kinds = {field.name: kind_of(field.type) for field in fields(effect)}
        _TYPES[name] = effect
        return effect
    return register


class Effect(Kind):
    """Another effect, used inside this one."""
    name = "effect"

    def read(self, value):
        if isinstance(value, Mapping) and "type" in value:
            return read(value)
        if type(value) not in _TYPES.values():
            raise ValueError("expected an effect")
        return value

    def place(self, value, clock):
        return place(value, clock) or GONE

    def files(self, value):
        return files_of(value)


def known():
    """Every effect by name."""
    for module in pkgutil.iter_modules(__path__):
        importlib.import_module(f"{__name__}.{module.name}")
    return MappingProxyType(_TYPES)


def freeze(value):
    if isinstance(value, Mapping):
        return MappingProxyType({key: freeze(item) for key, item in value.items()})
    if isinstance(value, (list, tuple)):
        return tuple(freeze(item) for item in value)
    return value.item() if type(value).__module__ == "numpy" and hasattr(value, "item") else value


def thaw(value):
    """Plain copy that can be modified or written as JSON."""
    if type(value) in _TYPES.values():
        return {"type": value.type, **{field.name: thaw(getattr(value, field.name)) for field in fields(value)}}
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value


def node(name, /, **settings):
    """Create one immutable effect. Unknown names, unknown settings and wrong values are refused."""
    effect = known().get(name)
    if effect is None:
        raise EngineError("unknown_effect", f"Unknown effect: {name}", effect=name, allowed=sorted(_TYPES))
    asked = [key for key, kind in effect.kinds.items() if not isinstance(kind, Prepared)]
    defaults, values = {field.name: field.default for field in fields(effect)}, {}
    for key, value in settings.items():
        if key not in effect.kinds:
            raise EngineError("unknown_setting", f"{name} has no setting « {key} ». Known: {', '.join(asked) or 'none'}",
                              effect=name, setting=key, allowed=asked)
        if value is not None or defaults[key] is not None:
            try:
                value = freeze(effect.kinds[key].read(freeze(value)))
            except EngineError:
                raise
            except ValueError as error:
                raise _invalid(name, key, f"{error}, got {shown(value)}", effect.kinds[key].describe()) from None
        values[key] = value
    for key, default in defaults.items():
        if default is MISSING and key not in values:
            raise EngineError("missing_setting", f"{name} needs « {key} »", effect=name, setting=key,
                              allowed=effect.kinds[key].describe())
    result = effect(**values)
    if hasattr(result, "check"):
        try:
            result.check()
        except ValueError as error:
            raise _invalid(name, None, str(error), None) from None
    return result


def _invalid(name, setting, reason, allowed):
    where = f"{name}.{setting}" if setting else name
    return EngineError("invalid_setting", f"{where}: {reason}", effect=name, setting=setting, allowed=allowed)


def read(data):
    """Create an effect from its JSON form."""
    if not isinstance(data, Mapping) or not isinstance(data.get("type"), str):
        raise EngineError("invalid_montage", f"An effect is an object with a « type », got {shown(data)}")
    return node(data["type"], **{key: value for key, value in data.items() if key != "type"})


def place(effect, clock):
    """Copy of an effect whose times are seconds of the clip. None when the cut removed what it follows."""
    changes, last = {}, getattr(effect, "arrange", None)
    for key, kind in effect.kinds.items():
        value = getattr(effect, key)
        if value is None:
            continue
        placed = kind.place(value, clock)
        if placed is GONE:
            if not last:
                return None
            placed = ()
        if placed != value:
            changes[key] = freeze(placed)
    placed = replace(effect, **changes) if changes else effect
    return placed.arrange(clock) if last else placed


def words_of(effect):
    """Words that an effect follows."""
    return _collected(effect, "words")


def files_of(effect):
    """Files that an effect reads."""
    return _collected(effect, "files")


def moments_of(effect):
    """When a placed effect shows or sounds, in seconds of the clip."""
    return _collected(effect, "moments")


def _collected(effect, what):
    return [item for key, kind in effect.kinds.items() if getattr(effect, key) is not None
            for item in getattr(kind, what)(getattr(effect, key))]


def describe(effect):
    """What an author can write, read from the code of the effect."""
    settings = {}
    for field in fields(effect):
        kind = effect.kinds[field.name]
        if not isinstance(kind, Prepared):
            default = {"required": True} if field.default is MISSING else {"default": thaw(field.default)}
            settings[field.name] = {**kind.describe(), **default}
    return {"type": effect.type, "description": inspect.cleandoc(effect.__doc__), "settings": settings}
