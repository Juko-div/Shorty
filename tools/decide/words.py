"""Words of a montage: those of the passage, and what is said around it."""
import json
from pathlib import Path

MARGIN = 10.0  # Seconds kept on each side, so that the cut can move.


def heard(transcript_path, start, end):
    """Return the words near the cut and their language. The identifiers are those of the whole transcript."""
    transcript = json.loads(Path(transcript_path).read_text(encoding="utf-8"))
    found, number = [], 0
    for index, segment in enumerate(transcript.get("segments", [])):
        timed = segment.get("words") or [
            {"word": segment.get("text", ""), "start": segment.get("start", 0), "end": segment.get("end", 0), "phrase": True}]
        words = []
        for word in timed:
            words.append({"id": f"w{number}", "text": word["word"].strip(), "start": float(word["start"]),
                          "end": float(word["end"]), "segment": index, **({"phrase": True} if "phrase" in word else {})})
            number += 1
        # A sentence is kept whole: its first word matters to the captions.
        if any(word["end"] >= start - MARGIN and word["start"] <= end + MARGIN for word in words):
            found += [word for word in words if word["text"]]
    return tuple(found), transcript.get("language")


def spoken(words):
    """The same words, in the form read by the detectors and the planners."""
    return [{"word": word["text"], "start": word["start"], "end": word["end"]} for word in words]


def said(words, start, end):
    """Words heard in a cut."""
    return [word for word in words if word["end"] >= start and word["start"] <= end]


def nearest(words, start, end, seconds):
    """Anchor a moment of the clip to the word of the cut that begins closest to it. The very start stays there."""
    later = [word for word in words if start < word["start"] <= end]
    if seconds <= 0 or not later:
        return seconds
    word = min(later, key=lambda item: abs(item["start"] - start - seconds))
    offset = round(seconds - (word["start"] - start), 6)
    return {"word": word["id"], **({"offset": offset} if offset else {})}
