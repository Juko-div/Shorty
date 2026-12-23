"""Sounds and colours asked by the plan of a clip: « sfx » and « color ». Nothing is added when they are absent."""
from pathlib import Path

from tools.decide.words import nearest
from tools.engine.capabilities import node
from tools.engine.library import check_lut
from tools.engine.settings import finite

NEAR = 1.0  # Seconds between the time given by a plan and its word.


def read_sfx(value, start, end, words):
    """Check the sounds of a plan before any analysis. `words` have « start » and « text » or « word »."""
    if not isinstance(value, list):
        raise ValueError('« sfx » attend une liste, par exemple [{"sound": "vine_boom", "at": 512.3, "word": "aboard"}]')
    for item in value:
        if not isinstance(item, dict) or {"sound", "at"} - set(item) or set(item) - {"sound", "at", "word", "volume", "length"}:
            raise ValueError("« sfx » : chaque son a « sound » et « at », puis « word », « volume » ou « length » au besoin")
        if not finite(item["at"]) or not start <= item["at"] <= end:
            raise ValueError(f"« sfx » : « at » est en secondes de la vidéo source, entre {start} et {end}")
        _effect(item, 0.0)
        if "word" in item:
            _word(item, words)
    return value


def sfx(items, words, start, duration):
    """One effect per sound, anchored to its words."""
    found = {}
    for item in items or ():
        time = {"word": _word(item, words)["id"]} if "word" in item else \
            nearest(words, start, start + duration, round(max(0.0, item["at"] - start), 3))
        key = (item["sound"], item.get("volume", 0), item.get("length"))
        found.setdefault(key, (item, []))[1].append(time)
    return [_effect(item, *times) for item, times in found.values()]


def _effect(item, *times):
    return node("audio.sfx", times=times, **{key: item[key] for key in ("sound", "volume", "length") if key in item})


def _bare(text):
    return "".join(letter for letter in str(text).casefold() if letter.isalnum())


def _word(item, words):
    """The word closest to « at » with the text that was given."""
    near = sorted((word for word in words if abs(word["start"] - item["at"]) <= NEAR), key=lambda word: abs(word["start"] - item["at"]))
    for word in near:
        if _bare(word.get("text", word.get("word"))) == _bare(item["word"]):
            return word
    heard = ", ".join(str(word.get("text", word.get("word"))).strip() for word in sorted(near, key=lambda word: word["start"]))
    raise ValueError(f"« sfx » : « {item['word']} » n'est pas dit vers {item['at']} s. Mots proches : {heard or 'aucun'}")


def read_color(value, *folders):
    """Check the colours of a plan. Return them with the full path of their table."""
    if not isinstance(value, dict) or not value:
        raise ValueError('« color » attend un objet, par exemple {"look": "warm"} ou {"contrast": 1.1, "lut": "film.cube"}')
    value = dict(value)
    if "lut" in value:
        found = [Path(folder, str(value["lut"])) for folder in (*folders, "")]
        value["lut"] = str(next((path for path in found if path.is_file()), found[-1]).resolve())
        check_lut(value["lut"])
    colors(value)
    return value


def colors(value):
    """The table first, then the settings."""
    value = dict(value or {})
    table = {"file": value.pop("lut")} if "lut" in value else None
    if table and "lut_strength" in value:
        table["strength"] = value.pop("lut_strength")
    return [*([node("image.lut", **table)] if table else []), *([node("image.color", **value)] if value else [])]
