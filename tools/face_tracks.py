"""Local observations for one continuous camera shot. No identity recognition."""
from math import hypot

from tools.ffmpeg import get_video_metadata


def observe(path, offset, length, duo):
    import av
    from config import DEFAULT_YUNET_MODEL
    from tools.reframer import _get_yunet_detector, filter_valid_human_faces

    if not DEFAULT_YUNET_MODEL.is_file():
        raise FileNotFoundError("Modèle de détection YuNet absent")
    if get_video_metadata(path).get("rotation"):
        raise ValueError("Source pivotée non prise en charge")
    samples = []
    with av.open(str(path)) as container:
        stream = container.streams.video[0]
        origin = stream.start_time or 0
        if offset:
            container.seek(origin + int(offset / float(stream.time_base)), stream=stream)
        next_time = 0
        for frame in container.decode(video=0):
            if frame.pts is None:
                continue
            t = float((frame.pts - origin) * stream.time_base) - offset
            if t >= length:
                break
            if t < next_time:
                continue
            next_time = t + 0.24
            w = min(640, frame.width)
            h = max(2, round(w * frame.height / frame.width))
            image = frame.reformat(width=w, height=h, format="bgr24").to_ndarray()
            detector = _get_yunet_detector(str(DEFAULT_YUNET_MODEL.resolve()), w, h)
            _, faces = detector.detect(image)
            ref_h = round(1920 * h / w)
            valid = filter_valid_human_faces(faces, w, h, 1920, ref_h)
            samples.append((round(t, 6), sorted(
                (float(f["cx"]) / 1920, float(f["cy"]) / ref_h, float(f["area"]))
                for f in valid if 0 <= f["cx"] <= 1920 and 0 <= f["cy"] <= ref_h
            )))
    # Establish the two seats from the first unambiguous observation.
    if duo:
        pair = next((row for _, row in samples if len(row) == 2 and row[1][0]-row[0][0] >= .20), None)
        if pair is None:
            raise ValueError("Deux visages distincts requis dans le même plan")
        seam = (pair[0][0] + pair[1][0]) / 2
        names = ("left", "right")
    else:
        names = ("solo",)
    tracks = {name: [] for name in names}
    missed = {name: 0 for name in names}
    for t, row in samples:
        for name, points in tracks.items():
            candidates = row if not duo else [
                f for f in row if (f[0] < seam - .015 if name == "left" else f[0] > seam + .015)
            ]
            if points:
                _, px, py = points[-1]
                face = min(candidates, key=lambda f: hypot(f[0]-px, f[1]-py), default=None)
                if not face or hypot(face[0]-px, face[1]-py) > .25:
                    missed[name] += 1
                    continue
                x, y, _ = face
                if abs(x-px) < .012 and abs(y-py) < .018:
                    continue
                # Hold during detection gaps, ease only into the next sample.
                if t - points[-1][0] > .38:
                    points.append([round(t-.24, 6), px, py])
                points.append([t, round(px+.55*(x-px), 5), round(py+.55*(y-py), 5)])
            elif candidates:
                x, y, _ = max(candidates, key=lambda f: f[2])
                points.append([0, round(x, 5), round(y, 5)])
            else:
                missed[name] += 1
    if not all(tracks.values()):
        raise ValueError("Visage non détecté sur la coupe")
    return {"version": 1, "tracks": tracks, "layouts": [[0, "duo" if duo else "solo"]],
            "overrides": {}, "samples": len(samples), "missed": missed}
