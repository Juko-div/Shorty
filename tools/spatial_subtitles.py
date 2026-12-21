"""Spatial captions: choose a stable patch of negative space per spoken phrase."""

from functools import lru_cache
from pathlib import Path

import cv2
import numpy as np
from PIL import Image, ImageDraw, ImageFilter

from tools.editorial_subtitles import EditorialSubtitleRenderer

ROOT = Path(__file__).resolve().parents[1]


def spatial_plan(words):
    """Keep the actual transcript, breaking at pauses and natural short clauses."""
    entries = [
        {
            "text": w["word"].strip(),
            "start": max(0.0, float(w["start"])),
            "end": float(w["end"]),
        }
        for w in words
        if w["word"].strip() and w["end"] > 0
    ]
    scenes = []
    group = []
    for i, word in enumerate(entries):
        nxt = entries[i + 1] if i + 1 < len(entries) else None
        word["end"] = max(word["start"] + 0.01, word["end"])
        group.append(word)
        if nxt and nxt["start"] <= word["start"] + 0.01:
            continue
        if (
            not nxt
            or nxt["start"] - word["end"] > 0.34
            or word["text"].endswith((".", "!", "?", "…", ";"))
            or (
                len(group) >= 2
                and nxt["text"].lower()
                in {"to", "pour", "avec", "dans", "sur", "from", "with"}
                and i + 2 < len(entries)
                and entries[i + 2]["start"] - nxt["end"] < 0.34
                and word["end"] - group[0]["start"] > 0.48
            )
            or len(group) >= 5
            or sum(len(w["text"]) for w in group) + len(nxt["text"]) > 24
            or (
                len(group) >= 3
                and nxt["text"].lower()
                in {"and", "but", "et", "mais", "because", "donc"}
            )
        ):
            start = group[0]["start"]
            end = max(start + 0.62, word["end"] + 0.19)
            if nxt:
                end = min(end, nxt["start"])
            for w in group:
                w["end"] = min(w["end"], end)
            scenes.append(
                {"type": "narrative_flow", "words": group, "start": start, "end": end}
            )
            group = []
    return {"scenes": scenes}


@lru_cache(maxsize=1)
def _selfie():
    import onnxruntime as ort

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    return ort.InferenceSession(
        str(ROOT / "models/selfie_segmentation.onnx"),
        opts,
        providers=["CPUExecutionProvider"],
    )


def occupancy(frame, detector):
    # Analyze small frames only. Faces are hard exclusions even when the matte misses one.
    h, w = frame.shape[:2]
    thumb = cv2.resize(frame, (256, 256), interpolation=cv2.INTER_AREA)
    x = thumb[:, :, ::-1].transpose(2, 0, 1)[None].astype(np.float32) / 255
    mask = _selfie().run(None, {"pixel_values": x})[0][0, 0]
    body = cv2.resize(mask, (w, h)) > 0.52
    faces = np.zeros((h, w), np.uint8)
    _, detections = detector.detect(frame)
    if detections is not None:
        for left, top, fw, fh in detections[:, :4]:
            cv2.rectangle(
                faces,
                (int(left - 0.18 * fw), int(top - 0.32 * fh)),
                (int(left + fw * 1.18), int(top + fh * 1.16)),
                1,
                -1,
            )
    gray = cv2.cvtColor(frame, cv2.COLOR_BGR2GRAY)
    edges = cv2.Canny(gray, 75, 155) / 255.0
    return np.stack((body, faces, edges, gray / 255.0), axis=2).astype(np.float32)


def place(maps, ratio, previous):
    """Score actual caption footprints over the full phrase, not just its first frame."""
    h, w = maps.shape[:2]
    integral = cv2.integral(maps)
    choices = []
    for zone, cx, cy, limit in (
        ("top", 0.50, 0.16, 0.74),
        ("top", 0.5, 0.24, 0.72),
        ("left", 0.215, 0.22, 0.32),
        ("right", 0.765, 0.22, 0.30),
        ("left", 0.205, 0.35, 0.30),
        ("right", 0.775, 0.35, 0.28),
        ("left", 0.215, 0.49, 0.32),
        ("right", 0.765, 0.49, 0.30),
        ("left", 0.235, 0.63, 0.36),
        ("right", 0.745, 0.63, 0.34),
        ("left", 0.16, 0.26, 0.24),
        ("left", 0.16, 0.39, 0.24),
        ("left", 0.16, 0.52, 0.24),
        ("right", 0.815, 0.26, 0.23),
        ("right", 0.815, 0.39, 0.23),
        ("right", 0.815, 0.52, 0.23),
        ("bottom", 0.49, 0.735, 0.76),
        ("bottom", 0.49, 0.81, 0.74),
    ):
        for factor in (1.0, 0.84):
            height = min(0.175 * h, 0.205 * w, limit * w / ratio) * factor
            width = height * ratio
            x0, y0 = (
                max(0, int(cx * w - width / 2) - 3),
                max(0, int(cy * h - height / 2) - 3),
            )
            x1, y1 = (
                min(w, int(cx * w + width / 2) + 4),
                min(h, int(cy * h + height / 2) + 4),
            )
            body, face, edges, lum = (
                integral[y1, x1]
                - integral[y1, x0]
                - integral[y0, x1]
                + integral[y0, x0]
            ) / ((x1 - x0) * (y1 - y0))
            size = height / min(0.175 * h, 0.205 * w)
            penalty = (
                (1000 if face > 0.001 else 0)
                + face * 500
                + body * 11
                + edges * 13
                + lum * 0.48
            )
            penalty += (1 - size) * 3.3 + max(0, 0.62 - size) * 18
            penalty += (zone == "bottom") * 2.4 + (zone == previous) * 3.3
            penalty += abs(cy - 0.35) * 0.6
            choices.append((penalty, zone, cx, cy, height / h))
    return min(choices)[1:]


class SpatialRenderer(EditorialSubtitleRenderer):
    def _layout(self, words):
        # Design in fixed units. The entire phrase is measured before the reveal.
        if len(words) == 1:
            split = 0
        else:
            split = min(
                range(1, len(words)),
                key=lambda i: abs(
                    len(" ".join(words[:i])) - 1.2 * len(" ".join(words[i:]))
                ),
            )
        lines = []
        for start, end, face, size in [
            (0, split, "SF-Pro-Display-Bold.otf", 64),
            (split, len(words), "InstrumentSerif-Italic.ttf", 91),
        ]:
            if start == end:
                continue
            font = self.get_font("assets/fonts/" + face, size)
            txt = " ".join(words[start:end])
            box = font.getbbox(txt)
            lines.append((start, end, font, box))
        width = max(b[2] - b[0] for _, _, _, b in lines) + 16
        height = sum(b[3] - b[1] + 6 for _, _, _, b in lines) + 8
        return width, height, lines

    def prepare(self, path, scenes, start):
        cap = cv2.VideoCapture(str(path))
        try:
            if not cap.isOpened():
                raise ValueError("Vidéo indisponible pour le placement spatial")
            self.width, self.height = int(cap.get(3)), int(cap.get(4))
            fps = cap.get(5) or 30
            self.fps = fps
            w, h = (
                round(dim * 384 / max(self.width, self.height))
                for dim in (self.width, self.height)
            )
            detector = cv2.FaceDetectorYN.create(
                str(ROOT / "models/face_detection_yunet_2023mar.onnx"), "", (w, h), 0.65
            )
            previous = None
            self.cues = []
            index = -1
            sample = None
            if start:
                cap.set(cv2.CAP_PROP_POS_MSEC, start * 1000)
            for scene in scenes:
                words = scene["words"]
                layout = self._layout([word["text"] for word in words])
                maps = None
                length = scene["end"] - scene["start"]
                for offset in np.linspace(
                    0, max(0, length - 0.075), max(2, int(np.ceil(length / 0.45)) + 1)
                ):
                    target = int((scene["start"] + offset) * fps)
                    while index < target:
                        if not cap.grab():
                            break
                        index += 1
                    else:
                        ok, frame = cap.retrieve()
                        if ok:
                            sample = occupancy(
                                cv2.resize(frame, (w, h), interpolation=cv2.INTER_AREA),
                                detector,
                            )
                    if sample is not None:
                        maps = sample if maps is None else np.maximum(maps, sample)
                if maps is None:
                    raise ValueError("Impossible de lire les images du clip")
                pos = place(maps, layout[0] / layout[1], previous)
                previous = pos[0]
                self.cues.append((scene, layout, pos))
        finally:
            cap.release()

    def render_overlay(
        self,
        input_video,
        output_video,
        plan,
        start=0.0,
        duration=None,
        source_words=None,
        **kwargs,
    ):
        from tools.editorial_plan import validate_editorial_plan

        validate_editorial_plan(plan)
        if any(
            s["type"] != "narrative_flow" or len(s["words"]) > 5 for s in plan["scenes"]
        ):
            entries = []
            for s in plan["scenes"]:
                items = (
                    s.get("words", [])
                    if s["type"] == "narrative_flow"
                    else [
                        *s.get("amorce", []),
                        s["hero"],
                        *s.get("resolution", {}).get("words", []),
                    ]
                )
                entries.extend(dict(w, word=w["text"]) for w in items)
            plan = spatial_plan(entries)
        self.prepare(input_video, plan["scenes"], start)
        return super().render_overlay(
            input_video,
            output_video,
            plan,
            start=start,
            duration=duration,
            source_words=source_words,
            **kwargs,
        )

    def get_frame_elements(self, plan, t):
        for i, (scene, _, _) in enumerate(self.cues):
            if scene["start"] <= t < scene["end"]:
                n = sum(w["start"] <= t + 0.035 for w in scene["words"])
                return [(i, n)] if n else []
        return []

    def render_elements(self, elements):
        i, n = elements[0]
        scene, (width, height, lines), (_, cx, cy, rel) = self.cues[i]
        words = [w["text"] for w in scene["words"]]
        card = Image.new("RGBA", (width + 64, height + 64))
        draw = ImageDraw.Draw(card)
        y = 36
        for a, b, font, box in lines:
            x = (card.width - (box[2] - box[0])) / 2 - box[0]
            if n > a:
                text = " ".join(words[a : min(n, b)])
                color = "#fff3d6" if b == len(words) else "white"
                draw.text(
                    (x, y - box[1]),
                    text,
                    font=font,
                    fill=color,
                    stroke_width=1,
                    stroke_fill=color,
                )
            y += box[3] - box[1] + 6
        alpha = card.getchannel("A")
        shadow = Image.new("RGBA", card.size)
        shadow.putalpha(
            alpha.filter(ImageFilter.MaxFilter(5)).filter(ImageFilter.GaussianBlur(6))
        )
        shadow.alpha_composite(card)
        scale = self.height * rel / height
        tile = shadow.resize(
            (max(1, round(card.width * scale)), max(1, round(card.height * scale))),
            Image.Resampling.LANCZOS,
        )
        result = Image.new("RGBA", (self.width, self.height))
        result.alpha_composite(
            tile,
            (
                round(cx * self.width - tile.width / 2),
                round(cy * self.height - tile.height / 2),
            ),
        )
        return result, None
