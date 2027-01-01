"""Cloud transcription adapters. Return Shorty's source-relative word schema."""
import math
import os
from pathlib import Path

from tools.ffmpeg import run_ffmpeg


def configured_keys():
    names = ("ELEVENLABS_API_KEY", "GROQ_API_KEY")
    keys = {name: os.environ.get(name, "").strip() for name in names}
    if not all(keys.values()) and Path(".env").is_file():
        for line in Path(".env").read_text(encoding="utf-8-sig").splitlines():
            name, _, value = line.strip().partition("=")
            name = name.removeprefix("export ").strip()
            if name in keys and not keys[name]:
                keys[name] = value.strip().strip("\"'")
    return keys


def _normalize(payload, provider, model, duration, language):
    words, events = [], []
    for token in payload.get("words", []):
        kind = token.get("type", "word")
        text = (token.get("word") or token.get("text") or "").strip()
        start, end = token.get("start"), token.get("end")
        if not text or not all(isinstance(t, (int, float)) and math.isfinite(t) for t in (start, end)):
            continue
        if not 0 <= start < end <= duration + 1:
            continue
        item = {"start": start, "end": min(end, duration)}
        if item["end"] <= start:
            continue
        if kind == "audio_event":
            events.append({**item, "text": text})
        elif kind == "word":
            item["word"] = text
            if token.get("speaker_id"):
                item["speaker"] = token["speaker_id"]
            logprob = token.get("logprob")
            if isinstance(logprob, (int, float)) and math.isfinite(logprob):
                item["probability"] = math.exp(min(0, logprob))
            words.append(item)
    if not words:
        raise ValueError("Aucun mot horodaté exploitable")
    words.sort(key=lambda word: (word["start"], word["end"]))
    segments, group = [], []
    for word in words:
        if group and (
            word["start"] - group[-1]["end"] >= 0.65
            or word.get("speaker") != group[-1].get("speaker")
            or word["start"] - group[0]["start"] >= 8
            or group[-1]["word"].endswith((".", "?", "!"))
        ):
            segments.append(_segment(group, len(segments)))
            group = []
        group.append(word)
    segments.append(_segment(group, len(segments)))
    return {
        "source": provider,
        "model": model,
        "duration": duration,
        "language": payload.get("language_code") or payload.get("language") or language,
        "segments": segments,
        "words": words,
        "audio_events": events,
    }


def _segment(words, index):
    return {
        "id": index, "start": words[0]["start"], "end": max(word["end"] for word in words),
        "text": " ".join(word["word"] for word in words), "words": words,
    }


def _patience(duration):
    """Seconds to wait for the answer. The service reads the whole sound first, so a long video needs longer."""
    return max(300, duration)


def _request(wav, provider, key, duration, language, prompt):
    import httpx

    if provider == "elevenlabs":
        url = "https://api.elevenlabs.io/v1/speech-to-text"
        headers = {"xi-api-key": key}
        model = "scribe_v3"
        fields = {"model_id": model, "timestamps_granularity": "word", "diarize": "true", "tag_audio_events": "true"}
        if language:
            fields["language_code"] = language
        audio = wav
        mime = "audio/wav"
    else:
        url = "https://api.groq.com/openai/v1/audio/transcriptions"
        headers = {"Authorization": f"Bearer {key}"}
        model = "whisper-large-v3"
        fields = {"model": model, "response_format": "verbose_json", "timestamp_granularities[]": "word"}
        if language:
            fields["language"] = language
        if prompt:
            fields["prompt"] = prompt
        audio = wav.with_suffix(".mp3")
        mime = "audio/mpeg"
        run_ffmpeg(["-y", "-i", wav, "-codec:a", "libmp3lame", "-b:a", "32k", audio])
        if audio.stat().st_size > 25_000_000:
            raise ValueError("Fichier au-dessus de la limite Groq de 25 Mo")
    with audio.open("rb") as stream:
        response = httpx.post(url, headers=headers, data=fields, files={"file": (audio.name, stream, mime)},
                              timeout=httpx.Timeout(60, read=_patience(duration)))
    response.raise_for_status()
    return _normalize(response.json(), provider, model, duration, language)


def transcribe_cloud(wav, keys, duration, language=None, prompt=None, failures=None):
    """Try configured APIs in priority order without retrying billed requests. `failures` receives those that did not answer."""
    import httpx

    for provider, name in (("elevenlabs", "ELEVENLABS_API_KEY"), ("groq", "GROQ_API_KEY")):
        if not keys.get(name):
            continue
        try:
            return _request(Path(wav), provider, keys[name], duration, language, prompt)
        except httpx.HTTPStatusError as exc:
            detail = f"HTTP {exc.response.status_code}"
        except (httpx.RequestError, ValueError, TypeError, AttributeError, OSError, RuntimeError) as exc:
            detail = type(exc).__name__
        if failures is not None:
            failures.append(f"{provider} ({detail})")
        print(f"[Shorty Transcriber] {provider} indisponible ({detail}), passage à la source suivante.")
    return None
