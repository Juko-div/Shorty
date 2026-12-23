"""Captions of a clip: which words, written or drawn, and where they stay hidden."""
import json
import os
from copy import deepcopy
from pathlib import Path

from config import SUBTITLE_TEMPLATES
from tools.bleeper import is_profanity, mask_profane_word
from tools.boundary import load_all_words
from tools.editorial_plan import EDITORIAL_STYLES, KINETIC_STYLES
from tools.engine.capabilities import node
from tools.subtitles import generate_subtitles_ass


def anchored(transcript, edit_plan):
    """Keep the approved words, and move the first and last ones to the boundaries that were measured."""
    notes = edit_plan.get("audio_boundaries", {})
    if "approved_bounds" in edit_plan:
        start, end = edit_plan["approved_bounds"]
        for segment in transcript.get("segments", []):
            if segment.get("words"):
                segment["words"] = [word for word in segment["words"] if word["end"] > start and word["start"] < end]
        transcript["segments"] = [segment for segment in transcript["segments"] if segment.get("words")]
    for segment in transcript.get("segments", []):
        for word in segment.get("words", []):
            for side in ("start", "end"):
                anchor = notes.get(side + "_word")
                if anchor and word[side] == anchor[side] and word["word"].strip() == anchor["word"]:
                    word[side] = anchor["time"]
            word["start"] = min(word["start"], word["end"] - 0.01)
    return transcript


def special_intervals(edit_plan):
    """Shots that have their own captions."""
    return [(item["start"], item["end"]) for item in (edit_plan or {}).get("intervals", ())
            if item["frame"] in ("panels", "typography")]


def _fonts():
    for folder in (Path("assets/fonts").resolve(), Path(os.path.expanduser("~/AppData/Local/Microsoft/Windows/Fonts"))):
        if folder.exists():
            return str(folder)
    return None


def written(transcript_path, file, start, end, duration, *, template, mode, size, masked, hidden, edit_plan):
    """Write the subtitle files, beside `file`. Return the effects and the files."""
    source, notes = transcript_path, (edit_plan or {}).get("audio_boundaries", {})
    special = special_intervals(edit_plan)
    if special or "start_word" in notes or "end_word" in notes:
        source = anchored(json.loads(Path(transcript_path).read_text(encoding="utf-8")), edit_plan)
    generate_subtitles_ass(transcript_path=source, clip_start=start, clip_end=end, output_ass_path=file,
                           template=template, layout_mode=mode, mask_profanity=masked,
                           excluded_intervals=[*special, *hidden])
    files, extra = [file], []
    if special:
        from tools.montage_captions import write_montage_captions

        extra = [file.with_name(file.stem + "_montage.ass")]
        write_montage_captions(extra[0], source, edit_plan, mode, template, masked)
        files += extra
    settings = {"fonts": _fonts(), "hidden": hidden}
    plain = [str(path.resolve()) for path in extra]
    if template.startswith("difference") or SUBTITLE_TEMPLATES.get(template, {}).get("style_mode") == "difference":
        nodes = [node("captions.ass", files=plain, **settings)] if plain else []
        nodes.append(node("captions.difference", file=str(file.resolve()), size=size, duration=duration, **settings))
    else:
        nodes = [node("captions.ass", files=[*plain, str(file.resolve())], **settings)]
    return nodes, files


def _clip_words(words, language, start, end, masked):
    """Words of the clip, on its own clock."""
    found = []
    for word in words:
        if word["end"] >= start and word["start"] <= end:
            begin = max(0.0, round(word["start"] - start, 3))
            text = word.get("word", "")
            if masked and is_profanity(text, lang=language):
                text = mask_profane_word(text)
            found.append({"word": text, "start": begin, "end": max(begin + 0.05, round(word["end"] - start, 3)),
                          "score": word.get("score", 1.0)})
    return found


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


def drawn(transcript_path, language, start, end, *, template, mode, masked, hidden, plan):
    """Choose the scenes of a drawn style, unless they were already written in `plan`."""
    if not transcript_path or not Path(transcript_path).is_file():
        raise ValueError("Les sous-titres avancés nécessitent une transcription.")
    words = _clip_words(load_all_words(transcript_path), language, start, end, masked)
    if plan is not None:
        plan = _masked_plan(plan, language) if plan and masked else plan
    elif template == "spatial":
        from tools.spatial_subtitles import spatial_plan

        plan = spatial_plan(words)
    elif template in EDITORIAL_STYLES:
        from tools.editorial_subtitles import EditorialPlanner

        plan = EditorialPlanner(use_api=False).plan_from_words_deterministic(words)
    elif template in KINETIC_STYLES:
        from tools.kinetic_subtitles import KineticPlanner

        plan = KineticPlanner().plan_from_words(words)
    else:
        from tools.motion_subtitles import MotionPlanner

        plan = MotionPlanner().plan_from_words(words)
    return node("captions.drawn", style=template, layout=mode, plan=plan, words=words, hidden=hidden)
