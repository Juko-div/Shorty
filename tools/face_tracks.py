"""Local observations for one continuous camera shot. No identity recognition."""
from tools.engine.face_observations import FaceObservation, normalize_faces
from tools.engine.framing import plan_from_observations
from tools.ffmpeg import get_video_metadata


def collect_observations(path, offset, length):
    """Decode once and collect immutable samples for the requested source span."""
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
            in_frame = (
                face for face in valid if 0 <= face["cx"] <= 1920 and 0 <= face["cy"] <= ref_h
            )
            samples.append(FaceObservation(round(t, 6), normalize_faces(in_frame, 1920, ref_h)))
    return tuple(samples)


def observe(path, offset, length, duo):
    return plan_from_observations(collect_observations(path, offset, length), duo=duo)
