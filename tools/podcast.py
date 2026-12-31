"""Podcast framing policy shared by the studio and the batch renderer."""

from collections import Counter
from pathlib import Path
from math import ceil
from tempfile import TemporaryDirectory

from tools.engine.face_observations import normalize_faces


def observe_shots(path, start, end, cuts, *, preserve_illustrations=False):
    import cv2
    from statistics import median
    import numpy as np
    from config import DEFAULT_YUNET_MODEL
    from tools.reframer import _get_yunet_detector, filter_valid_human_faces

    result = []
    cap = cv2.VideoCapture(str(path))
    try:
        for left, right in zip(cuts, cuts[1:]):
            observations = []
            layouts = []
            count_samples = max(3, min(9, ceil((right - left) / 1.25)))
            times = [round(left + (right - left) * (i + 0.25) / (count_samples - 0.5), 3)
                     for i in range(count_samples)]
            for t in times:
                cap.set(cv2.CAP_PROP_POS_MSEC, 1000 * (start + t))
                ok, frame = cap.read()
                if not ok or not DEFAULT_YUNET_MODEL.is_file():
                    continue
                h, w = frame.shape[:2]
                dw, dh = min(640, w), round(h * min(640, w) / w)
                detector = _get_yunet_detector(str(DEFAULT_YUNET_MODEL.resolve()), dw, dh)
                _, faces = detector.detect(cv2.resize(frame, (dw, dh)))
                # The face-size guardrail uses source-scale pixels, even on the analysis proxy.
                ref_w = 1920
                ref_h = round(h * ref_w / w)
                valid = filter_valid_human_faces(faces, dw, dh, ref_w, ref_h)
                centers = [face.x for face in normalize_faces(valid, ref_w, ref_h)]
                observations.append((t, centers))
                if preserve_illustrations:
                    gray = cv2.cvtColor(cv2.resize(frame, (dw, dh)), cv2.COLOR_BGR2GRAY)
                    layouts.append(_source_layout(gray, centers))
            counts = Counter(len(row) for _, row in observations)
            count = max(counts, key=counts.get) if counts else 0
            consistent = [(t, row) for t, row in observations if len(row) == count]
            reliable = len(consistent) >= max(2, ceil(count_samples * 0.6))
            centers = [round(float(median(values)), 3) for values in zip(*(row for _, row in consistent))] if reliable else []
            track = [[t, round(row[0], 3)] for t, row in consistent] if len(centers) == 1 else []
            shot = {"start": left, "end": min(right, end - start), "faces": centers, "track": track}
            panels = [layout[1] for layout in layouts if layout and layout[0] == "side_by_side"]
            quorum = max(2, ceil(count_samples * 0.6))
            if len(centers) == 1 and len(panels) >= quorum and np.ptp(panels) <= 0.02:
                shot["illustration_seam"] = round(float(median(panels)), 3)
            elif not centers and sum(layout == ("text_at_edges",) for layout in layouts) >= quorum:
                shot["illustration_cropped"] = True
            result.append(shot)
        return result
    finally:
        cap.release()


def _divider(gray):
    import numpy as np

    w = gray.shape[1]
    columns = np.mean(np.abs(np.diff(gray.astype(np.int16), axis=1)) >= 42, axis=0)
    left, right = round(w * 0.32), round(w * 0.68)
    seam = left + int(np.argmax(columns[left:right]))
    return (seam + 1) / w if columns[seam] >= 0.72 else None


def _divider_changes(path, duration):
    """Find compositing changes that a scene histogram may miss."""
    import cv2

    cap = cv2.VideoCapture(str(path))
    fps = cap.get(cv2.CAP_PROP_FPS) or 12
    stride = max(1, round(fps / 6))
    changes, state, pending = [], None, None
    count = 0
    try:
        for index in range(ceil(duration * fps)):
            if not cap.grab():
                break
            if index % stride:
                continue
            ok, frame = cap.retrieve()
            if not ok:
                break
            gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
            visible = _divider(gray) is not None
            if state is None:
                state = visible
            if visible == state:
                pending, count = None, 0
                continue
            if pending is None:
                pending = index / fps
            count += 1
            if count == 3:
                if 0.25 <= pending <= duration - 0.25:
                    changes.append(round(pending, 3))
                state, pending, count = visible, None, 0
        return changes
    finally:
        cap.release()


def _source_layout(gray, faces):
    """Conservative signals for a baked-in pane or text outside the vertical crop."""
    import cv2
    import numpy as np

    h, w = gray.shape
    if w <= 0.7 * h:
        return None
    if len(faces) == 1:
        seam = _divider(gray)
        if seam is not None and abs(faces[0] - seam) >= 0.12:
            return "side_by_side", seam
    if not faces and w / h >= 1.15:
        grad = cv2.morphologyEx(gray, cv2.MORPH_GRADIENT, np.ones((3, 3), np.uint8))
        group = cv2.morphologyEx((grad > 55).astype(np.uint8), cv2.MORPH_CLOSE,
                                 np.ones((2, 12), np.uint8))
        count, _, stats, _ = cv2.connectedComponentsWithStats(group)
        crop_half = h * 9 / 32
        text_rows = [y for x, y, width, height, area in stats[1:count]
                     if 0.045 * w <= width <= 0.4 * w and 5 <= height <= 0.075 * h
                     and width >= 3 * height and area >= 0.45 * width * height
                     and (x < w / 2 - crop_half or x + width > w / 2 + crop_half)]
        if len({round(y / 8) for y in text_rows}) >= 3:
            return ("text_at_edges",)
    return None


def _exchange_zones(turns):
    """Find dialogue across the full clip, including across source camera cuts."""
    substantial = [t for t in turns if t["end"] - t["start"] >= 0.8 and t.get("words", 0) >= 2]
    candidates = []

    def add(left, right):
        if right > left:
            candidates.append((left, right))

    for index, (a, b) in enumerate(zip(substantial, substantial[1:])):
        if a["speaker"] == b["speaker"]:
            continue
        if a["end"] - b["start"] >= 0.22:
            add(max(a["start"], b["start"] - 0.3), min(b["end"] + 0.4, b["start"] + 2.4))
        if index + 2 < len(substantial):
            c = substantial[index + 2]
            if (a["speaker"] == c["speaker"] and b["start"] <= a["end"] + 1.2
                    and c["start"] <= b["end"] + 1.2 and c["start"] - b["start"] <= 4.3):
                add(max(a["start"], a["end"] - 0.35), min(c["end"], c["start"] + 1.7))
    zones = []
    for left, right in sorted(candidates):
        if zones and left <= zones[-1][1] + 0.9:
            zones[-1] = (zones[-1][0], max(zones[-1][1], right))
        else:
            zones.append((left, right))
    return zones


def plan_shot_intervals(shots, turns, visual, has_captions=False, *, preserve_illustrations=False, allow_split=True):
    """Choose a coherent sequence of layouts from the full scene map."""
    intervals = []
    exchange = _exchange_zones(turns) if allow_split else []
    last_reaction = -10
    for shot in shots:
        start, end, faces = shot["start"], shot["end"], shot["faces"]
        if start >= end:
            continue
        duo = len(faces) == 2 and faces[1] - faces[0] >= 0.18
        splits = [(max(start, a), min(end, b), "Échange rapide")
                  for a, b in exchange if duo and b > start and a < end]
        if allow_split and duo and not splits:
            for turn in turns:
                left = max(start, turn["start"] + 5.5)
                if (turn["end"] - turn["start"] >= 8.5 and left + 2.4 <= min(end, turn["end"])
                        and left >= last_reaction + 5.5
                        and not any(a < left + 4.4 and b > left - 2 for a, b in exchange)
                        and not any(t["speaker"] != turn["speaker"] and t["start"] < left + 2.4
                                    and t["end"] > left for t in turns)):
                    splits.append((left, left + 2.4, "Réaction pendant une prise de parole longue"))
                    last_reaction = left + 2.4
                    break
        evidence = [
            e for e in visual
            if e["speaker"] is not None and e["end"] > start and e["start"] < end
            and not any(t["speaker"] == e["speaker"] and t["start"] < e["end"] and t["end"] > e["start"]
                        and t.get("words") == 1 and t["end"] - t["start"] < 1.5 for t in turns)
        ]
        boundaries = sorted({start, end, *(t for a, b, _ in splits for t in (a, b)),
                             *(t for e in evidence for t in (e["start"], e["end"]) if start < t < end)})
        previous = None
        previous_until = start
        for left, right in zip(boundaries, boundaries[1:]):
            middle = (left + right) / 2
            split = next((r for a, b, r in splits if a <= middle < b), None)
            observed = next((e for e in evidence if e["start"] <= middle < e["end"]), None)
            seam = shot.get("illustration_seam")
            content = {"frame": "wide", "reason": "Vue d’ensemble"}
            if observed:
                previous, previous_until = observed, right
            if preserve_illustrations and seam is not None and len(faces) == 1:
                content = {"frame": "panels", "seam": seam, "x": faces[0],
                           "reason": "Locuteur et illustration séparables"}
            elif preserve_illustrations and shot.get("illustration_cropped") and has_captions and any(
                    t["end"] > left and t["start"] < right for t in turns):
                content = {"frame": "typography", "reason": "Texte source hors du recadrage"}
            elif split:
                content = {"frame": "split", "x": faces[0], "second_x": faces[1], "reason": split}
            elif observed or (previous and right - previous_until <= 0.65):
                visible = observed or previous
                x = min(faces, key=lambda cx: abs(cx - visible["x"])) if faces else visible["x"]
                content = {"frame": "focus", "x": x, "speaker": visible["speaker"],
                           "reason": "Voix et mouvement des lèvres concordants"}
                if len(faces) == 1 and shot.get("track"):
                    content["track"] = shot["track"]
            elif duo:
                # The source already shows both guests; retaining the full composition
                # also works on intervals where the audio-to-face match is ambiguous.
                content["reason"] = "Deux invités visibles"
            elif len(faces) == 1:
                content = {"frame": "focus", "x": faces[0], "reason": "Plan source à un visage"}
                if shot.get("track"):
                    content["track"] = shot["track"]
            if intervals and {k: v for k, v in intervals[-1].items() if k not in ("start", "end")} == content:
                intervals[-1]["end"] = right
            else:
                intervals.append({"start": left, "end": right, **content})
    return intervals


def plan_face_intervals(shots):
    intervals = []
    for shot in shots:
        interval = {"start": shot["start"], "end": shot["end"],
                    "frame": "wide", "reason": "Composition source conservée"}
        if len(shot["faces"]) == 1:
            interval.update(frame="focus", x=shot["faces"][0], reason="Un visage principal")
            if shot.get("track"):
                interval["track"] = shot["track"]
        if intervals and interval["frame"] == intervals[-1]["frame"] == "wide":
            intervals[-1]["end"] = interval["end"]
        else:
            intervals.append(interval)
    return intervals


MONTAGE_VERSION = 6


def prepare_podcast_boundaries(path, start, end, transcript, metadata, *, align,
                               min_duration, max_duration):
    """Align the approved audio without running visual analysis."""
    from tools.clip_boundaries import resolve_clip_boundaries

    approved = [start, end]
    notes = {}
    if align:
        start, end, notes = resolve_clip_boundaries(path, start, end, transcript, metadata["duration"])
        if not min_duration <= end - start <= max_duration:
            start, end = approved
            notes = {"status": "campaign_duration_limit"}
    return start, end, approved, notes


def prepare_podcast(path, start, end, transcript, metadata, *, align=True, captions=True,
                    min_duration=0, max_duration=float("inf"), preserve_illustrations=False,
                    framing_focus=None, duo_mode="speaker", mode="full"):
    """Prepare one approved passage for either rendering entry point."""
    evidence = dict(transcript)
    start, end, approved, notes = prepare_podcast_boundaries(
        path, start, end, evidence, metadata, align=align,
        min_duration=min_duration, max_duration=max_duration,
    )
    if framing_focus == "scene":
        plan = {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": start,
                "intervals": [{"start": 0, "end": end - start, "frame": "wide",
                               "reason": "Scène entière demandée"}]}
    elif metadata["width"] / metadata["height"] <= 0.65:
        plan = {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": start,
                "intervals": [{"start": 0, "end": end - start, "frame": "auto",
                               "reason": "Source verticale conservée"}]}
    elif framing_focus == "people":
        from tools.decide import framer
        from tools.edit_plan import CARD_MODES

        plan = {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": start,
                "intervals": framer.choose(path, start, end, ratio=1 if mode in CARD_MODES else 9 / 16)}
        plan["intervals"][-1]["end"] = end - start
    else:
        plan = plan_podcast(
            path, start, end, evidence,
            captions=captions, preserve_illustrations=preserve_illustrations,
            framing_focus=framing_focus, duo_mode=duo_mode,
        )
    plan.update(montage_version=MONTAGE_VERSION, approved_bounds=approved, audio_boundaries=notes)
    return start, end, plan


def plan_podcast(path, start, end, transcript, *, captions=True, preserve_illustrations=False,
                 framing_focus=None, duo_mode="speaker"):
    import cv2

    from tools.ffmpeg import run_ffmpeg
    from tools.reframer import detect_camera_cuts_ffmpeg
    from tools.source_timeline import analyze_speakers, clip_visual_evidence

    cv2.setNumThreads(2)
    duration = round(end - start, 3)
    speaker = transcript.get("speaker_analysis") or {}
    if framing_focus == "speaker" and speaker.get("status") in (None, "not_requested"):
        speaker = analyze_speakers(path, start, end)
    source_turns = [turn for turn in speaker.get("turns", [])
                    if turn["end"] > start and turn["start"] < end]
    turns = [
        {"start": max(0.0, t["start"] - start), "end": min(duration, t["end"] - start),
         "speaker": t["speaker"]}
        for t in source_turns
    ]
    with TemporaryDirectory(prefix="shorty-podcast-") as folder:
        proxy = Path(folder) / "analysis.mp4"
        run_ffmpeg([
            "-y", "-threads", "2", "-ss", str(start), "-t", str(duration), "-i", str(path),
            "-vf", "fps=12,scale='min(640,iw)':-2", "-filter_threads", "2",
            "-c:v", "libx264", "-threads", "2", "-preset", "ultrafast", "-an", str(proxy),
        ])
        cuts = sorted({0.0, duration, *(t for t in detect_camera_cuts_ffmpeg(proxy, 0, duration) if 0 < t < duration)})
        shots = observe_shots(proxy, 0, duration, cuts,
                              preserve_illustrations=framing_focus == "speaker" and preserve_illustrations)
    visual = []
    if framing_focus == "speaker":
        if source_turns:
            visual = clip_visual_evidence(path, start, end, source_turns, cuts)
        intervals = plan_shot_intervals(shots, turns, visual, has_captions=captions,
                                        preserve_illustrations=preserve_illustrations,
                                        allow_split=duo_mode in ("split", "smart"))
    else:
        intervals = plan_face_intervals(shots)
    while len(intervals) > 24:
        index = min(range(len(intervals)), key=lambda i: intervals[i]["end"] - intervals[i]["start"])
        short = intervals.pop(index)
        if index == 0:
            intervals[0]["start"] = short["start"]
        else:
            intervals[index - 1]["end"] = short["end"]
    return {"schema_version": "shorty.edit/v1", "timebase": "clip_relative", "source_start": start,
            "intervals": intervals, "speaker_status": speaker.get("status", "not_configured"),
            "backend": speaker.get("backend"), "turns": turns, "visual_evidence": visual, "shots": shots}
