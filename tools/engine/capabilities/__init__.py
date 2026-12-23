"""One file per effect. Adding a file here is enough to make its effect available.

An effect declares its settings as fields, and writes its filters in « compile ».
"""
import importlib
import pkgutil
from collections.abc import Mapping
from dataclasses import dataclass, fields
from types import MappingProxyType

_TYPES = {}


def capability(name):
    """Register an effect under the name written in montages."""
    def register(cls):
        if name in _TYPES:
            raise ValueError(f"Two effects are named {name}")
        cls.type = name
        _TYPES[name] = dataclass(frozen=True)(cls)
        return _TYPES[name]
    return register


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
    return value


def thaw(value):
    """Plain copy that can be modified or written as JSON."""
    if type(value) in _TYPES.values():
        return {"type": value.type, **{field.name: thaw(getattr(value, field.name)) for field in fields(value)}}
    if isinstance(value, Mapping):
        return {key: thaw(item) for key, item in value.items()}
    if isinstance(value, tuple):
        return [thaw(item) for item in value]
    return value


def node(name, **settings):
    """Create one immutable effect. Unknown names and settings are refused."""
    effect = known().get(name)
    if effect is None:
        raise ValueError(f"Unknown effect: {name}")
    try:
        return effect(**{key: freeze(value) for key, value in settings.items()})
    except TypeError as error:
        raise ValueError(f"Invalid settings for {name}: {error}") from None
