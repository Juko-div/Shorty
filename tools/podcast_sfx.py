"""Short, opt-in sound accents keyed to the rendered podcast captions."""

from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"


def ass_cue_starts(path):
    starts = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("Dialogue:"):
            _, start, *_ = line.split(",", 3)
            hours, minutes, seconds = map(float, start.split(":"))
            starts.append(hours * 3600 + minutes * 60 + seconds)
    return starts


def podcast_sfx_cues(caption_starts, duration):
    shutter_at = 0.06
    keyboard_starts = []
    for start in sorted(set(caption_starts)):
        if not 0.55 <= start <= duration - 0.65:
            continue
        if not keyboard_starts or start - keyboard_starts[-1] >= 3.0:
            keyboard_starts.append(start)
        if len(keyboard_starts) == 3:
            break
    return shutter_at, keyboard_starts


def has_conversation(edit_plan):
    """Ignore brief reactions. Skip the preset on substantial speaker exchanges."""
    time_by_speaker = {}
    for turn in (edit_plan or {}).get("turns", []):
        speaker = turn.get("speaker")
        if speaker:
            time_by_speaker[speaker] = time_by_speaker.get(speaker, 0) + turn["end"] - turn["start"]
    return sum(seconds >= 1.0 for seconds in time_by_speaker.values()) > 1


def cue(asset, times, length, gain):
    """Describe one sound and the times when it plays. See the effect « audio.accents »."""
    path = ASSET_DIR / asset
    if not path.is_file():
        raise FileNotFoundError(f"Effet audio introuvable : {path}")
    return {"file": str(path), "times": list(times), "length": length, "gain": gain}


def podcast_cues(shutter_at, keyboard_starts):
    cues = [cue("Single Lens Reflex Shutter.MP3", [shutter_at], 0.36, -14)]
    if keyboard_starts:
        cues.append(cue("Keyboard Typing.MP3", keyboard_starts, 0.37, -12))
    return cues
