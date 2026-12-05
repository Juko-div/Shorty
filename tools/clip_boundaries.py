"""Verify approved boundary words against short windows of the source audio."""

from functools import lru_cache
from threading import Lock
import unicodedata

from tools.boundary import load_all_words

_decode_lock = Lock()


@lru_cache(maxsize=1)
def _local_model():
    from faster_whisper import WhisperModel

    return WhisperModel("small", device="cpu", compute_type="int8", cpu_threads=2,
                        local_files_only=True)


def _key(word):
    return "".join(c for c in unicodedata.normalize("NFKC", word).casefold() if c.isalnum())


def _read_window(path, left, right, language):
    from tools.reframer import extract_audio_waveform_segment

    audio = extract_audio_waveform_segment(path, left, right - left)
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


def resolve_clip_boundaries(path, start, end, transcript, source_duration):
    """Use the approved words as anchors, accepting overlap on the mixed audio."""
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
    return *bounds, notes
