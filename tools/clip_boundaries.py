"""Verify approved boundary words against short windows of the source audio."""

from functools import lru_cache
from threading import Lock
import unicodedata

from tools.boundary import load_all_words
from tools.reading import sound

_decode_lock = Lock()
PRECISE = ("elevenlabs",)  # Services whose times of words are better than those of the small local model.


@lru_cache(maxsize=1)
def _local_model():
    from faster_whisper import WhisperModel

    return WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                        local_files_only=True)


def _key(word):
    return "".join(c for c in unicodedata.normalize("NFKC", word).casefold() if c.isalnum())


def _read_window(path, left, right, language):
    audio = sound(path, left, right - left)
    if audio is None:
        return []
    with _decode_lock:
        segments, _ = _local_model().transcribe(
            audio, language=language, beam_size=2, word_timestamps=True,
            condition_on_previous_text=False,
        )
        return [(w.word, left + w.start, left + w.end, w.probability)
                for segment in segments for w in segment.words]


def _match_boundary(expected, decoded, boundary, side):
    keys = [_key(w[0]) for w in decoded]
    edge = 0 if side == "start" else -1
    column = 1 if side == "start" else 2
    for length in range(len(expected), 1, -1):
        anchor = expected[:length] if side == "start" else expected[-length:]
        candidates = []
        for i in range(len(keys) - length + 1):
            if keys[i:i + length] != anchor:
                continue
            word = decoded[i:i + length][edge]
            if abs(word[column] - boundary) <= 0.85 and word[3] >= 0.55:
                candidates.append(word[column])
        if len(candidates) == 1:
            return candidates[0]
    return None


def _whole_words(words, approved, bounds, source_duration):
    """Keep the first and last words whole, and never let in the end of the one before or the start of the one after.

    A word belongs to the passage when its middle is between the approved limits, whatever was found since.
    """
    (start, end), (low, high) = approved, bounds
    timed = sorted((word["start"], word["end"]) for word in words if _key(word["word"]))
    inside = [word for word in timed if start <= sum(word) / 2 <= end]
    if not inside:
        return low, high
    before = max((right for left, right in timed if (left + right) / 2 < start), default=0.0)
    after = min((left for left, right in timed if (left + right) / 2 > end), default=source_duration)
    first, last = inside[0][0], inside[-1][1]
    return (round(min(max(min(low, first - 0.04), before + 0.02, 0.0), max(first, 0.0)), 3),
            round(max(min(max(high, last + 0.06), after - 0.02, source_duration), min(last, source_duration)), 3))


def resolve_clip_boundaries(path, start, end, transcript, source_duration):
    """Set the limits on the words. A transcript with sure times is believed. Otherwise its words are found again in the sound."""
    if transcript.get("source") in PRECISE:
        return *_whole_words(load_all_words(transcript), (start, end), (start, end), source_duration), {"start": "transcript", "end": "transcript"}
    words = [w for w in load_all_words(transcript)
             if start - 0.055 <= w["start"] and w["end"] <= end + 0.055 and _key(w["word"])]
    notes = {}
    bounds = [start, end]
    if len(words) < 2:
        return start, end, {"start": "unconfirmed", "end": "unconfirmed"}
    language = transcript.get("language")
    if not isinstance(language, str) or len(language) != 2:
        language = None
    anchors = {}
    for i, (side, point, expected) in enumerate((
            ("start", start, words[:3]), ("end", end, words[-3:]))):
        left, right = max(0, point - 3.0), min(source_duration, point + 3.0)
        try:
            decoded = _read_window(path, left, right, language)
        except (ImportError, OSError, RuntimeError, ValueError):
            notes[side] = "model_unavailable"
            continue
        aligned = _match_boundary([_key(w["word"]) for w in expected], decoded, point, side)
        if aligned is None:
            notes[side] = "unconfirmed"
            continue
        bounds[i] = round(max(0, aligned - 0.08) if i == 0 else
                          min(source_duration, aligned + 0.09), 3)
        notes[side] = "aligned"
        anchors[side] = round(aligned, 3)
    if bounds[1] <= bounds[0]:
        return start, end, {"start": "unconfirmed", "end": "unconfirmed"}
    # Keep audio-derived timestamps for the same text in the caption renderer.
    for side, word in (("start", words[0]), ("end", words[-1])):
        if notes[side] == "aligned":
            notes[side + "_word"] = {"word": word["word"], "start": word["start"], "end": word["end"],
                                    "time": anchors[side]}
    return *_whole_words(load_all_words(transcript), (start, end), bounds, source_duration), notes
