"""Reusable visual diagnostics, without changing or rendering the source video."""

from pathlib import Path

from PIL import Image, ImageDraw


def create_contact_sheet(video_path, output_path, samples=8):
    """Sample the whole clip into a labelled sheet for framing/caption review."""
    import cv2

    cap = cv2.VideoCapture(str(video_path))
    try:
        if not cap.isOpened():
            raise ValueError(f"Cannot open video: {video_path}")
        fps = cap.get(cv2.CAP_PROP_FPS) or 30.0
        duration = cap.get(cv2.CAP_PROP_FRAME_COUNT) / fps
        samples = max(1, min(24, samples))
        columns = min(4, samples)
        sheet = Image.new("RGB", (columns * 270, ((samples + columns - 1) // columns) * 504), "#222222")
        draw = ImageDraw.Draw(sheet)
        for index in range(samples):
            timestamp = min(max(0.0, duration - 1 / fps), duration * (index + 0.5) / samples)
            cap.set(cv2.CAP_PROP_POS_MSEC, timestamp * 1000)
            ok, frame = cap.read()
            if not ok:
                continue
            image = Image.fromarray(cv2.cvtColor(frame, cv2.COLOR_BGR2RGB))
            image.thumbnail((270, 480))
            x, y = (index % columns) * 270, (index // columns) * 504
            sheet.paste(image, (x + (270 - image.width) // 2, y))
            draw.text((x + 8, y + 483), f"{timestamp:.3f}s", fill="white")
        destination = Path(output_path)
        destination.parent.mkdir(parents=True, exist_ok=True)
        sheet.save(destination)
        return destination
    finally:
        cap.release()
