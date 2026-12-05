"""Source-relative speaker evidence for the local curation handoff."""

import os
import math
from collections import defaultdict
from pathlib import Path


def assign_words(transcript, turns):
    """Attribute a word only when one speaker owns its interval."""
    active = []
    ordered = iter(sorted(turns, key=lambda turn: turn["start"]))
    pending = next(ordered, None)
    words = [
        word for segment in transcript.get("segments", []) for word in segment.get("words", [])
    ]
    words.extend(transcript.get("words") or [])
    for word in sorted(words, key=lambda item: item["start"]):
        start, end = word["start"], word["end"]
        active = [turn for turn in active if turn["end"] > start]
        while pending and pending["start"] < end:
            if pending["end"] > start:
                active.append(pending)
            pending = next(ordered, None)
        overlap = defaultdict(float)
        for turn in active:
            overlap[turn["speaker"]] += max(0, min(end, turn["end"]) - max(start, turn["start"]))
        scores = sorted(((n, s) for s, n in overlap.items() if n > 0), reverse=True)
        if scores and end > start and scores[0][0] >= 0.6 * (end - start) and (
            len(scores) == 1 or scores[1][0] < 0.25 * (end - start)
        ):
            word["speaker"] = scores[0][1]
        else:
            word["speaker"] = None


def _sherpa_turns(video_path, start, end):
    from tools.reframer import extract_audio_waveform_segment

    models = Path(__file__).resolve().parents[1] / "models" / "podcast"
    segmentation, embedding = models / "segmentation.onnx", models / "campplus.onnx"
    if not segmentation.is_file() or not embedding.is_file():
        return {"status": "not_configured"}
    try:
        import sherpa_onnx as s

        configuration = s.OfflineSpeakerDiarizationConfig(
            segmentation=s.OfflineSpeakerSegmentationModelConfig(
                pyannote=s.OfflineSpeakerSegmentationPyannoteModelConfig(model=str(segmentation)),
                num_threads=2,
            ),
            embedding=s.SpeakerEmbeddingExtractorConfig(model=str(embedding), num_threads=2),
            clustering=s.FastClusteringConfig(threshold=0.5),
            min_duration_on=0.3, min_duration_off=0.2,
        )
        samples = extract_audio_waveform_segment(video_path, start, end - start)
        if samples is None:
            return {"status": "failed", "error": "audio_unavailable", "backend": "sherpa-onnx"}
        diarizer = s.OfflineSpeakerDiarization(configuration)
        result = diarizer.process(samples)
        turns = [
            {"start": round(start + turn.start, 3), "end": round(min(end, start + turn.end), 3),
             "speaker": f"Voix {turn.speaker + 1}"}
            for turn in result.sort_by_start_time() if start + turn.start < end
        ]
        return {"status": "available", "turns": turns, "backend": "sherpa-onnx"}
    except (ImportError, OSError, RuntimeError, ValueError) as exc:
        return {"status": "failed", "error": type(exc).__name__, "backend": "sherpa-onnx"}


def analyze_speakers(video_path, start, end):
    """Infer local speaker turns; all returned times refer to the source."""
    model_dir = os.environ.get("SHORTY_DIARIZATION_MODEL")
    if not model_dir:
        return _sherpa_turns(video_path, start, end)
    return _pyannote_turns(video_path, model_dir, start, end)


def enrich_speaker_timeline(video_path, transcript):
    """Use locally provisioned pyannote weights when available."""
    duration = float(transcript.get("duration") or 0)
    analysis = analyze_speakers(video_path, 0, duration) if duration > 0 else {"status": "no_audio"}
    transcript["speaker_analysis"] = analysis
    if analysis["status"] == "available":
        assign_words(transcript, analysis["turns"])


def _pyannote_turns(video_path, model_dir, start, end):
    if not Path(model_dir).is_dir():
        return {"status": "model_missing", "backend": "pyannote"}
    try:
        import numpy as np
        import torch
        from pyannote.audio import Pipeline
        from tools.reframer import extract_audio_waveform_segment

        torch.set_num_threads(min(torch.get_num_threads(), 4))
        samples = extract_audio_waveform_segment(video_path, start, end - start)
        if samples is None:
            return {"status": "failed", "error": "audio_unavailable", "backend": "pyannote"}
        pipeline = Pipeline.from_pretrained(str(Path(model_dir).resolve().as_posix()))
        output = pipeline({"waveform": torch.from_numpy(samples.astype(np.float32, copy=False)).unsqueeze(0), "sample_rate": 16000})
        turns = [
            {"start": round(start + segment.start, 3), "end": round(min(end, start + segment.end), 3), "speaker": speaker}
            for segment, speaker in output.speaker_diarization if start + segment.start < end
        ]
    except (ImportError, OSError, RuntimeError, TypeError, ValueError) as exc:
        return {"status": "failed", "error": type(exc).__name__, "backend": "pyannote"}
    return {"status": "available", "turns": turns, "backend": "pyannote"}


def clip_visual_evidence(video_path, start, end, turns, cuts=None):
    """Associate visible mouths with isolated diarization turns, within camera cuts."""
    import cv2
    import numpy as np
    from config import DEFAULT_YUNET_MODEL
    from tools.diarization import compute_lip_audio_synchrony
    from tools.reframer import (
        _get_yunet_detector, detect_camera_cuts_ffmpeg, extract_audio_waveform_segment,
        extract_mouth_patch,
    )

    duration = end - start
    cuts = cuts if cuts is not None else detect_camera_cuts_ffmpeg(video_path, start, end)
    shots = [{"start": left, "end": min(right, duration), "speaker": None, "x": None}
             for left, right in zip(cuts, cuts[1:]) if left < duration]
    if not turns or not DEFAULT_YUNET_MODEL.is_file():
        return shots
    audio = extract_audio_waveform_segment(video_path, start, duration)
    if audio is None:
        return shots
    boundaries = sorted(set(cuts + [
        round(t - start, 3) for turn in turns for t in (turn["start"], turn["end"]) if start < t < end
    ]))
    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            return shots
        result = []
        for left, right in zip(boundaries, boundaries[1:]):
            row = {"start": left, "end": min(right, duration), "speaker": None, "x": None}
            result.append(row)
            speakers = {
                turn["speaker"] for turn in turns
                if turn["start"] < start + right - 0.01 and turn["end"] > start + left + 0.01
            }
            if right - left < 1.25 or len(speakers) != 1:
                continue
            candidates = {}
            previous = {}
            sequence = 0
            fps = cap.get(cv2.CAP_PROP_FPS) or 30
            hop = max(1, round(fps / 8))
            frame_idx = math.ceil((start + left) * fps)
            cap.set(cv2.CAP_PROP_POS_FRAMES, frame_idx)
            for index in range(frame_idx, math.ceil((start + right) * fps)):
                if not cap.grab():
                    break
                if (index - frame_idx) % hop:
                    continue
                ok, frame = cap.retrieve()
                if not ok:
                    break
                height, width = frame.shape[:2]
                scaled_w = min(480, width)
                scaled_h = max(1, round(height * scaled_w / width))
                frame = cv2.resize(frame, (scaled_w, scaled_h))
                detector = _get_yunet_detector(str(DEFAULT_YUNET_MODEL.resolve()), scaled_w, scaled_h)
                _, faces = detector.detect(frame)
                current = {}
                t = index / fps - start
                chunk = audio[max(0, round((t - 0.06) * 16000)):round((t + 0.06) * 16000)]
                if not len(chunk):
                    continue
                rms = float(np.sqrt(np.mean(chunk ** 2)))
                for face in faces if faces is not None else ():
                    x, y = (face[0] + face[2] / 2) / scaled_w, (face[1] + face[3] / 2) / scaled_h
                    matches = [(math.hypot(x - px, y - py), key)
                               for key, (px, py, _) in previous.items() if key not in current]
                    distance, track = min(matches, default=(1, sequence))
                    patch = extract_mouth_patch(frame, face, scaled_w, scaled_h, scaled_w, scaled_h)
                    if patch is None:
                        continue
                    if distance > 0.07:
                        track = sequence
                        sequence += 1
                    else:
                        old_patch = previous[track][2]
                        motion = float(np.mean(cv2.absdiff(patch.astype(np.float32), old_patch.astype(np.float32))))
                        candidates.setdefault(track, []).append((x, motion, rms))
                    current[track] = (x, y, patch)
                previous = current
            scores = []
            for samples in candidates.values():
                if len(samples) < max(7, (right - left) * fps / hop * 0.65):
                    continue
                positions, mouth, signal = zip(*samples)
                if np.mean(mouth) > 2:
                    scores.append((compute_lip_audio_synchrony(mouth, signal), float(np.median(positions))))
            scores.sort(reverse=True)
            if scores and scores[0][0] >= 0.55 and (len(scores) == 1 or scores[0][0] - scores[1][0] >= 0.2):
                confidence, x = scores[0]
                row.update(speaker=next(iter(speakers)), x=round(x, 3), correlation=round(confidence, 3))
        return result
    finally:
        cap.release()
