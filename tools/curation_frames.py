"""Produce small, timestamped visual context packs for the curation agents."""

import hashlib
import json
import math
from pathlib import Path


def build_frame_pack(request_path, start=None, end=None):
    import av
    from PIL import Image, ImageDraw

    request_path = Path(request_path).resolve()
    request = json.loads(request_path.read_text(encoding="utf-8"))
    source = Path(request["source_path"])
    transcript = json.loads((request_path.parent / request["transcript_path"]).read_text(encoding="utf-8"))
    duration = float(transcript["duration"])
    if (start is None) != (end is None):
        raise ValueError("Fournir les deux bornes du finaliste.")
    if start is None:
        # One sample per window, including the first and last windows of the source.
        count = max(3, min(24, math.ceil(duration / 20)))
        bounds = [duration * i / count for i in range(count + 1)]
        times = [(a + b) / 2 for a, b in zip(bounds, bounds[1:])]
    else:
        if not 0 <= start < end <= duration + .001 or end - start > 180:
            raise ValueError("Bornes du finaliste invalides.")
        times = [start - 5, start - 2, start, start + 1.5, start + 4,
                 start + (end - start) / 3, start + (end - start) * 2 / 3,
                 end - 4, end - 1.5, end, end + 2, end + 5]
        times = sorted({round(max(0, min(duration - .05, t)), 3) for t in times})
        bounds = [max(0, start - 6), min(duration, end + 6)]
    tag = hashlib.sha256(json.dumps([1, request["source_sha256"], request["transcript_sha256"], times]).encode()).hexdigest()[:16]
    folder = request_path.parent / "visual" / tag
    context = folder / "context.md"
    if context.is_file():
        return context

    folder.mkdir(parents=True, exist_ok=True)
    segments = transcript.get("segments", [])
    lines = ["# Observations visuelles pour la curation", "",
             "Décris seulement les actions visibles. Indique l'heure source et signale les incertitudes.",
             "Les paroles accompagnent l'image pour situer l'action et vérifier les noms.", ""]
    with av.open(str(source)) as media:
        stream = media.streams.video[0]
        origin = (media.start_time or 0) / 1_000_000
        for offset in range(0, len(times), 12):
            page_times = times[offset:offset + 12]
            board = Image.new("RGB", (960, 163 * math.ceil(len(page_times) / 4)), "#181918")
            draw = ImageDraw.Draw(board)
            filename = f"frames-{offset // 12 + 1:02d}.jpg"
            lines.extend([f"## {filename}", ""])
            for i, t in enumerate(page_times):
                target = origin + t
                media.seek(int(target / stream.time_base), stream=stream, backward=True)
                frame = next((f for f in media.decode(stream) if f.time is not None and f.time >= target - .04), None)
                x, y = i % 4 * 240, i // 4 * 163
                if frame is not None:
                    image = frame.to_image()
                    image.thumbnail((240, 135))
                    board.paste(image, (x + (240 - image.width) // 2, y))
                draw.text((x + 8, y + 138), f"{t:.2f} s" if frame is not None else f"{t:.2f} s · image absente", fill="white")
                if start is None:
                    left, right = max(bounds[offset + i], t - 5), min(bounds[offset + i + 1], t + 5)
                    spoken = " ".join(s["text"].strip() for s in segments if s["start"] < right and s["end"] > left)
                    lines.append(f"- {t:.2f} s · {spoken[:300] or 'Aucune parole transcrite autour de cette image.'}")
            board.save(folder / filename, quality=78, optimize=True)
            lines.append("")
    if start is not None:
        lines.extend(["## Paroles autour du passage", ""])
        for segment in segments:
            if segment["start"] < bounds[-1] and segment["end"] > bounds[0]:
                lines.append(f"- {segment['start']:.2f}–{segment['end']:.2f} s · {segment['text'].strip()}")
    context.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return context


def command(args):
    print(build_frame_pack(args.request, args.start, args.end))
