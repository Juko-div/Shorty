"""Short, opt-in sound accents keyed to the rendered podcast captions."""

from pathlib import Path

ASSET_DIR = Path(__file__).resolve().parents[1] / "assets" / "audio"


def ass_cue_starts(path):
    starts = []
    for line in Path(path).read_text(encoding="utf-8").splitlines():
        if line.startswith("Dialogue:"):
            _, start, *_ = line.split(",", 3)
            hours, minutes, seconds = map(float, start.split(":"))
            starts.append(hours * 3600 + minutes * 60 + seconds)
    return starts


def podcast_sfx_cues(caption_starts, duration):
    shutter_at = 0.06
    keyboard_starts = []
    for start in sorted(set(caption_starts)):
        if not 0.55 <= start <= duration - 0.65:
            continue
        if not keyboard_starts or start - keyboard_starts[-1] >= 3.0:
            keyboard_starts.append(start)
        if len(keyboard_starts) == 3:
            break
    return shutter_at, keyboard_starts


def has_conversation(edit_plan):
    """Ignore brief reactions. Skip the preset on substantial speaker exchanges."""
    time_by_speaker = {}
    for turn in (edit_plan or {}).get("turns", []):
        speaker = turn.get("speaker")
        if speaker:
            time_by_speaker[speaker] = time_by_speaker.get(speaker, 0) + turn["end"] - turn["start"]
    return sum(seconds >= 1.0 for seconds in time_by_speaker.values()) > 1


def build_podcast_sfx(caption_starts, duration, input_index, voice_stream):
    shutter_at, keyboard_starts = podcast_sfx_cues(caption_starts, duration)
    cues = (
        ("Single Lens Reflex Shutter.MP3", "shutter", [shutter_at], 0.36, -14),
        ("Keyboard Typing.MP3", "keys", keyboard_starts, 0.37, -12),
    )
    inputs, graph, output = mix_accents(cues, input_index, voice_stream)
    return inputs, graph, output, (shutter_at, keyboard_starts)


def mix_accents(cues, input_index, voice_stream):
    inputs = []
    chains = []
    outputs = []
    for asset, label, times, length, gain in cues:
        if not times:
            continue
        path = ASSET_DIR / asset
        if not path.is_file():
            raise FileNotFoundError(f"Effet audio introuvable : {path}")
        source = f"[{input_index}:a]"
        inputs.extend(["-i", str(path)])
        input_index += 1
        # Decode each file once even when it accompanies several caption blocks.
        if len(times) > 1:
            branches = [f"[{label}_in{i}]" for i in range(len(times))]
            chains.append(f"{source}asplit={len(times)}{''.join(branches)}")
        else:
            branches = [source]
        for i, (branch, time) in enumerate(zip(branches, times)):
            output = f"[{label}_out{i}]"
            delay = round(time * 1000)
            chains.append(
                f"{branch}atrim=duration={length},asetpts=PTS-STARTPTS,highpass=f=110,"
                f"volume={gain}dB,afade=t=out:st={length - 0.04:.2f}:d=0.04,"
                f"adelay={delay}:all=1{output}"
            )
            outputs.append(output)
    output = "[a_podcast_sfx]"
    chains.append(
        f"{voice_stream}{''.join(outputs)}amix=inputs={len(outputs) + 1}:duration=first:"
        f"dropout_transition=0:normalize=0,alimiter=limit=0.89:level=0:latency=1{output}"
    )
    return inputs, ";".join(chains), output
