"""Compile a French agent-authored storyboard to ordinary editable project layers."""

import argparse
import contextlib
import io
import json
import math
import sys
import tempfile
from pathlib import Path

from tools import shorty3


def _lines(text, font, max_width):
    lines = []
    for token in text.split():
        if font.getlength(token) > max_width:
            raise ValueError("Mot trop long pour le titre : " + token)
        if lines and font.getlength(lines[-1] + " " + token) <= max_width:
            lines[-1] += " " + token
        else:
            lines.append(token)
    if len(lines) > 6:
        raise ValueError(
            "Raccourcir le texte à l’écran ou le répartir sur plusieurs scènes"
        )
    return lines


def build(script, destination):
    from PIL import ImageFont

    destination = Path(destination).resolve()
    if destination.exists():
        raise FileExistsError(f"Le projet existe déjà : {destination}")
    script = Path(script).resolve()
    spec = shorty3.load(script)
    scenes = spec["scenes"]
    if not isinstance(scenes, list) or not scenes:
        raise ValueError("Le storyboard doit contenir des scènes")
    width, height, fps = 1080, 1920, 24
    font_path = Path(__file__).resolve().parents[1] / "assets/fonts/Inter-Bold.ttf"
    font = ImageFont.truetype(str(font_path), 94)
    headings = [_lines(str(s["title"]).strip(), font, width - 210) for s in scenes]
    if any(not h for h in headings):
        raise ValueError("Titre de scène manquant")
    backend = spec.get("voice", "kokoro")
    if backend not in ("kokoro", "sapi", "none"):
        raise ValueError("Voix attendue : kokoro, sapi ou none")
    destination.parent.mkdir(exist_ok=True, parents=True)
    folder = Path(
        tempfile.mkdtemp(prefix=destination.stem + ".assets-", dir=destination.parent)
    )
    takes = [(0, s.get("voiceover", s["title"])) for s in scenes]
    if backend != "none":
        from tools.shorty3_voice import create

        with contextlib.redirect_stdout(io.StringIO()):
            speech = create(backend, takes, folder)
    else:
        speech = [None] * len(scenes)
    media, timing, visual, text, audio = [], [], [], [], []
    cursor = 0
    for idx, (scene, lines, take) in enumerate(zip(scenes, headings, speech)):
        start = cursor / fps
        seconds = max(
            float(scene.get("duration", 0)),
            1.5 + len(lines) * 0.5,
            take["duration"] + 0.62 if take else 0,
        )
        frames = math.ceil(seconds * fps)
        duration = frames / fps
        cue = {"start": start, "duration": duration}
        accent = scene.get("accent", "0xffcc77")
        visual.append(
            {"type": "shape", "color": scene.get("background", "0x171525"), **cue}
        )
        if scene.get("image"):
            image = (script.parent / scene["image"]).resolve()
            key = f"still-{idx}"
            if not scene.get("origin") or not scene.get("usage"):
                raise ValueError(
                    f"Indiquer origin et usage pour l’image de la scène {idx + 1}"
                )
            media.append(
                {
                    "id": key,
                    "path": str(image),
                    "origin": scene["origin"],
                    "usage": scene["usage"],
                    "sha256": shorty3.sha256(image),
                }
            )
            visual.append(
                {"type": "image", "media": key, "width": width, "fade_in": 0.22, **cue}
            )
        visual.append(
            {
                "type": "shape",
                "x": 96,
                "y": 845,
                "width": 84,
                "height": 9,
                "color": accent,
                **cue,
            }
        )
        for j, line in enumerate(lines):
            y = 899 + j * 122
            offset = j * 0.1
            text.append(
                {
                    "type": "text",
                    "text": line,
                    "x": 96,
                    "y": y + 42,
                    "font": str(font_path),
                    "font_size": 94,
                    "color": accent if j == len(lines) - 1 else "white",
                    "move": {"y": y, "duration": 0.32},
                    "start": start + offset,
                    "duration": duration - offset,
                    "fade_in": 0.18,
                    "fade_out": 0.12,
                }
            )
        if take:
            take["start"] = start + 0.18
            rel = folder.name + "/" + take["path"]
            key = f"voice-{idx}"
            media.append(
                {
                    "id": key,
                    "path": rel,
                    "origin": backend,
                    "sha256": shorty3.sha256(folder / take["path"]),
                }
            )
            audio.append(
                {
                    "type": "audio",
                    "media": key,
                    "text": take["text"],
                    "start": take["start"],
                    "duration": take["duration"],
                }
            )
        timing.append(
            {
                "id": f"scene-{idx + 1}",
                "intent": scene.get("intent", scene["title"]),
                **cue,
            }
        )
        cursor += frames
    plan = {
        "schema": shorty3.SCHEMA,
        "revision": 0,
        "brief": spec.get("brief", {}),
        "decisions": spec.get("decisions", []),
        "output": {"width": width, "height": height, "fps": fps},
        "tracks": [
            {"id": name, "items": items}
            for name, items in [("visual", visual), ("titles", text), ("voice", audio)]
            if items
        ],
        "media": media,
        "scenes": timing,
    }
    if backend != "none":
        shorty3.save(folder / "voix.json", speech)
    errors, duration = shorty3.validate(plan, destination)
    if errors:
        raise ValueError(errors)
    shorty3.save(destination, plan)
    return shorty3.result(
        destination, plan, "ready", duration=duration, scenes=len(scenes)
    )


def main(argv=None):
    p = argparse.ArgumentParser(prog="shorty.py story")
    p.add_argument("script")
    p.add_argument("project")
    args = p.parse_args(argv)
    try:
        print(json.dumps(build(args.script, args.project), ensure_ascii=False))
    except (
        ValueError,
        KeyError,
        TypeError,
        AttributeError,
        OSError,
        RuntimeError,
        ImportError,
        OverflowError,
    ) as exc:
        print(
            json.dumps(
                {"contract": shorty3.CONTRACT, "state": "failed", "error": str(exc)}
            )
        )
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
