"""Source-relative speaker evidence for the local curation handoff."""

import os
import math
from collections import defaultdict
from pathlib import Path

from tools.reading import sound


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
        samples = sound(video_path, start, end - start)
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
    
        torch.set_num_threads(min(torch.get_num_threads(), 4))
        samples = sound(video_path, start, end - start)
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
