"""Captions of a clip: which words, written or drawn, and where they stay hidden."""
import tempfile
from copy import deepcopy
from pathlib import Path

from tools.bleeper import is_profanity, mask_profane_word
from tools.clip_files import TEMPLATES, prepare
from tools.engine.capabilities import node
from tools.podcast_sfx import ass_cue_starts


def _anchored(words, edit_plan):
    """Keep the approved words, and move the first and last ones to the boundaries that were measured."""
    notes = edit_plan.get("audio_boundaries", {})
    if "approved_bounds" in edit_plan:
        start, end = edit_plan["approved_bounds"]
        words = [word for word in words if word["end"] > start and word["start"] < end and not word.get("phrase")]
    corrected = []
    for word in words:
        word = dict(word)
        if not word.get("phrase"):
            for side in ("start", "end"):
                anchor = notes.get(side + "_word")
                if anchor and word[side] == anchor[side] and word["text"] == anchor["word"]:
                    word[side] = anchor["time"]
            word["start"] = min(word["start"], word["end"] - 0.01)
        corrected.append(word)
    return corrected


def written(words, *, until, template, mode, masked, hidden, edit_plan):
    """Captions written from the words. Special shots have their own."""
    notes = (edit_plan or {}).get("audio_boundaries", {})
    special = [{key: item[key] for key in ("start", "end", "frame")} for item in (edit_plan or {}).get("intervals", ())
               if item["frame"] in ("panels", "typography")]
    measured = special or "start_word" in notes or "end_word" in notes
    return node("captions.written", template=template if template in TEMPLATES else "karaoke", layout=mode,
                masked=masked, hidden=hidden, special=special, until=until, corrected=_anchored(words, edit_plan) if measured else None)


def _masked_plan(value, language):
    """Copy a caption plan and mask its swear words."""
    if isinstance(value, dict):
        return {key: " ".join(mask_profane_word(token) if is_profanity(token, lang=language) else token
                              for token in item.split(" "))
                if key == "text" and isinstance(item, str) and item.strip() else _masked_plan(item, language)
                for key, item in value.items()}
    if isinstance(value, list):
        return [_masked_plan(item, language) for item in value]
    return deepcopy(value)


def drawn(transcribed, language, *, template, mode, masked, hidden, plan):
    """Captions of a drawn style. Their scenes come from the words, unless they were already written in `plan`."""
    if not transcribed:
        raise ValueError("Les sous-titres avancés nécessitent une transcription.")
    if plan and masked:
        plan = _masked_plan(plan, language)
    return node("captions.drawn", style=template, layout=mode, plan=plan, masked=masked, hidden=hidden)


def starts(montage):
    """Moments when a caption appears, in seconds of the clip."""
    with tempfile.TemporaryDirectory() as folder:
        ready, files = prepare(montage, Path(folder), "starts")
        if ready.captions:
            return [float(scene["start"]) for scene in ready.captions.plan["scenes"]]
        return [time for file in files if file.is_file() for time in ass_cue_starts(file)]
