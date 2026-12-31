"""Prepare an approved passage: its exact limits, then the shots of its framing."""
from tools.decide.framing import Camera, steady

VERSION = 8  # Raise it when the same passage would be framed another way: finished clips are then made again.


def limits(path, start, end, transcript, metadata, *, align, min_duration=0, max_duration=float("inf")):
    """Set the limits on the words that are really heard. Return them, those approved, and what was found."""
    approved, notes = [start, end], {}
    if align:
        from tools.clip_boundaries import resolve_clip_boundaries

        start, end, notes = resolve_clip_boundaries(path, start, end, transcript, metadata["duration"])
        if not min_duration <= end - start <= max_duration:
            start, end = approved
            notes = {"status": "campaign_duration_limit"}
    return start, end, approved, notes


def prepare(path, start, end, transcript, metadata, *, mode="full", duo_mode="speaker", focus=None, align=True,
            min_duration=0, max_duration=float("inf")):
    """Limits of the passage and its plan « shorty.edit/v1 ». `focus` « scene » keeps the whole picture."""
    start, end, approved, notes = limits(path, start, end, transcript, metadata, align=align, min_duration=min_duration, max_duration=max_duration)
    length, camera = end - start, Camera(path, (metadata["width"], metadata["height"]), mode, duo_mode)
    if camera.whole:
        shots = [{"start": 0, "end": length, "frame": "auto"}]
    elif focus == "scene":
        shots = [{"start": 0, "end": length, "frame": "wide"}]
    else:
        shots = steady(camera.choose(start, end))
    turns = [{"speaker": turn["speaker"], "start": max(0.0, turn["start"] - start), "end": min(length, turn["end"] - start)}
             for turn in (transcript.get("speaker_analysis") or {}).get("turns", ()) if turn["end"] > start and turn["start"] < end]
    return start, end, {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": start, "intervals": shots,
                        "turns": turns, "montage_version": VERSION, "approved_bounds": approved, "audio_boundaries": notes}
