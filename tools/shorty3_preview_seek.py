"""Conservative input-seek eligibility for experimental video previews."""
import os


def enabled():
    return os.environ.get("SHORTY_PREVIEW_SEEK") == "1"


def supports_input_seek(path):
    if path.suffix.lower() != ".mp4" or not path.is_file():
        return False
    try:
        import av

        with av.open(str(path)) as container:
            if "mp4" not in container.format.name.split(",") or container.start_time != 0:
                return False
            video = tuple(container.streams.video)
            audio = tuple(container.streams.audio)
            if len(video) != 1 or len(audio) > 1 or len(container.streams) != 1 + len(audio):
                return False
            if video[0].codec_context.name != "h264" or not video[0].average_rate:
                return False
            if video[0].disposition & type(video[0].disposition).attached_pic:
                return False
            if audio and (audio[0].codec_context.name != "aac" or not audio[0].sample_rate):
                return False
            # Integer-second shifts must be exact in each participating time base.
            return all(
                stream.start_time == 0 and stream.duration and stream.time_base
                and stream.time_base.numerator == 1
                for stream in video + audio
            )
    except (OSError, ValueError, TypeError, AttributeError, ImportError, RuntimeError):
        return False
