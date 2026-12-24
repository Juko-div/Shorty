"""Sounds, colours and windows asked by the plan of a clip: « sfx », « color » and « windows ». Nothing is added when they are absent."""
from pathlib import Path

from tools.decide.words import nearest, said
from tools.engine.capabilities import node
from tools.engine.library import check_lut
from tools.engine.settings import finite
from tools.engine.windows import WINDOWS

NEAR = 1.0  # Seconds between the time given by a plan and its word.


def _kept(item):
    """An absent value and null mean the same."""
    return {key: value for key, value in item.items() if value is not None}


def read_sfx(value, start, end, words=None):
    """Check the sounds of a plan before any analysis. `words` have « start », « end » and « text » or « word »."""
    if not isinstance(value, list):
        raise ValueError('« sfx » attend une liste, par exemple [{"sound": "cha_ching", "at": 512.3, "word": "aboard"}]')
    value = [_kept(item) if isinstance(item, dict) else item for item in value]
    for item in value:
        if not isinstance(item, dict) or {"sound", "at"} - set(item) or set(item) - {"sound", "at", "word", "volume", "length"}:
            raise ValueError("« sfx » : chaque son a « sound » et « at », puis « word », « volume » ou « length » au besoin")
        if not finite(item["at"]) or not start <= item["at"] <= end:
            raise ValueError(f"« sfx » : « at » est en secondes de la vidéo source, entre {start} et {end}")
        _effect(item, 0.0)
        if "word" in item and words is not None:
            _word(item, [word for word in words if start <= word["start"] < end])
    return value


def sfx(items, words, start, duration):
    """One effect per sound, anchored to its words."""
    found, inside = {}, said(words, start, start + duration)
    for item in map(_kept, items or ()):
        time = {"word": _word(item, inside)["id"]} if "word" in item else \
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
    raise ValueError(f"« sfx » : « {item['word']} » n'est pas dit dans le clip vers {item['at']} s. Mots proches : {heard or 'aucun'}")


def read_windows(value, start, end):
    """Check the moments that change the framing."""
    if not isinstance(value, list):
        raise ValueError('« windows » attend une liste, par exemple [{"shape": "window_keyhole", "from": 512.3, "until": 514.0}]')
    for item in value:
        if not isinstance(item, dict) or set(item) != {"shape", "from", "until"}:
            raise ValueError("« windows » : chaque cadre a « shape », « from » et « until »")
        if item["shape"] not in WINDOWS:
            raise ValueError(f"« windows » : cadre inconnu « {item['shape']} ». Connus : {', '.join(WINDOWS)}")
        if not all(finite(item[key]) for key in ("from", "until")) or not start <= item["from"] < item["until"] <= end:
            raise ValueError(f"« windows » : « from » puis « until », en secondes de la vidéo source, entre {start} et {end}")
    return value


def windows(items, words, start, duration):
    """One effect per moment, anchored to the closest words. The people are looked for afterwards."""
    def moment(seconds):
        return nearest(words, start, start + duration, round(max(0.0, seconds - start), 3))

    return [node("frame.window", shape=item["shape"], during=[(moment(item["from"]), moment(item["until"]))])
            for item in items or ()]


def read_color(value, *folders):
    """Check the colours of a plan. Return them with the full path of their table."""
    if not isinstance(value, dict) or not value:
        raise ValueError('« color » attend un objet, par exemple {"look": "warm"} ou {"contrast": 1.1, "lut": "film.cube"}')
    value = _kept(value)
    if "lut" in value:
        found = [Path(folder, str(value["lut"])) for folder in (*folders, "")]
        value["lut"] = str(next((path for path in found if path.is_file()), found[-1]).resolve())
        check_lut(value["lut"])
    colors(value)
    return value


def problems(clip, start, end, words, folder):
    """What is wrong with the sounds, colours and windows of a plan, for the checks made before rendering."""
    found = []
    for field, read in (("sfx", lambda value: read_sfx(value, start, end, words)), ("color", lambda value: read_color(value, folder)),
                        ("windows", lambda value: read_windows(value, start, end))):
        if clip.get(field) is not None:
            try:
                read(clip[field])
            except ValueError as error:
                found.append((field, str(error)))
    return found


def colors(value):
    """The table first, then the settings."""
    value = dict(value or {})
    table = {"file": value.pop("lut")} if "lut" in value else None
    if table and "lut_strength" in value:
        table["strength"] = value.pop("lut_strength")
    return [*([node("image.lut", **table)] if table else []), *([node("image.color", **value)] if value else [])]
