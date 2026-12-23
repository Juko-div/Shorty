"""Lay captions drawn picture by picture over an encoded clip. The styles only draw."""
import math
from pathlib import Path

from tools.editorial_plan import EDITORIAL_STYLES, KINETIC_STYLES, MOTION_STYLES
from tools.engine.capabilities import thaw
from tools.engine.frames import FrameCache
from tools.engine.graph import Graph
from tools.ffmpeg import encode, get_optimal_encoder, get_video_metadata


def renderer(style, layout, fps):
    """Create the drawing class of a style."""
    if style == "spatial":
        from tools.spatial_subtitles import SpatialRenderer

        return SpatialRenderer(layout_mode=layout)
    if style in EDITORIAL_STYLES:
        from tools.editorial_subtitles import EditorialSubtitleRenderer

        return EditorialSubtitleRenderer(layout_mode=layout)
    if style in KINETIC_STYLES:
        from tools.kinetic_subtitles import KineticSubtitleRenderer

        return KineticSubtitleRenderer(layout_mode=layout, fps=fps or 30)
    if style in MOTION_STYLES:
        from tools.motion_subtitles import MotionSubtitleRenderer

        return MotionSubtitleRenderer(layout_mode=layout, fps=fps or 30)
    raise ValueError(f"Style de sous-titres inconnu : {style}")


def burn_montage(captions, video, output, duration, fps, encoder):
    """Second encoding of a montage."""
    burn(renderer(captions.style, captions.layout, fps), video, output, thaw(captions.plan), duration=duration,
         words=thaw(captions.words), hidden=captions.hidden, encoder=encoder)


def burn_source(style, video, output, plan, start, duration, *, reframe=True):
    """Caption a source directly, without a montage."""
    framing, duration = None, _length(plan, duration)
    if reframe:
        from tools.reframer import get_smart_reframing_filter

        size = get_video_metadata(video)
        framing, strategy = get_smart_reframing_filter(video, start, start + duration, size["width"], size["height"],
                                                       mode=style.layout_mode, duo_mode="speaker")
        print(f"[Shorty] Cadrage : {strategy}", flush=True)
    burn(style, video, output, plan, start=start, duration=duration, framing=framing)


def _length(plan, duration):
    """Without a duration, stop with the last caption."""
    return max((float(scene["end"]) for scene in plan["scenes"]), default=15.0) if duration is None else duration


def burn(style, video, output, plan, *, start=0.0, duration=None, words=None, hidden=(), encoder="auto", framing=None):
    """Draw `plan` with a style and encode the result. `framing` first reframes a source that is not a clip yet."""
    plan = style.prepare(video, plan, start, words)
    duration = _length(plan, duration)
    if duration <= 0 or not math.isfinite(duration) or start < 0:
        raise ValueError("Expected positive duration and non-negative start")
    Path(output).resolve().parent.mkdir(parents=True, exist_ok=True)
    selected = get_optimal_encoder(encoder)
    sound = ["-c:a", "aac", "-b:a", "192k"]
    if hasattr(style, "pictures"):  # The style changes the picture itself, not only what is laid over it.
        encode(["-y", "-f", "rawvideo", "-pix_fmt", "rgb24", "-s", f"{style.width}x{style.height}",
                "-r", f"{style.fps:.4f}", "-i", "-", "-ss", start, "-t", duration, "-i", video,
                "-map", "0:v:0", "-map", "1:a:0?"], selected,
               ["-pix_fmt", "yuv420p", *sound, "-movflags", "+faststart", "-shortest", output],
               spare=["-preset", "veryfast", "-crf", "20"],
               pictures=lambda: style.pictures(video, plan, start, duration, hidden))
        return
    graph = _overlay_graph(style, video, framing)
    after = [*sound, "-t", f"{duration:.3f}", "-r", style.fps, "-movflags", "+faststart"]
    if get_video_metadata(video).get("has_audio"):
        after += ["-af", "asetpts=PTS-STARTPTS"]
    encode(["-y", "-ss", f"{start:.3f}", "-t", f"{duration:.3f}", *graph.inputs, "-filter_complex", graph.text,
            "-map", graph.video, "-map", "0:a?"], selected, [*after, output],
           spare=["-preset", "fast", "-crf", "18"], pictures=lambda: _overlays(style, plan, duration, hidden))


def _overlay_graph(style, video, framing):
    graph = Graph(video)
    if framing:
        graph.add(framing.replace("[0:v]", graph.source()).replace("[v]", "[base]"))
        graph.video = "[base]"
    under, (width, height) = graph.source(), (style.width, style.height)
    drawn = graph.input("-f", "rawvideo", "-pix_fmt", "rgba", "-s", f"{width}x{height * 2 if style.difference else height}",
                        "-r", style.fps, "-i", "pipe:0")
    if not style.difference:
        graph.picture(f"{under}[{drawn}:v]overlay=0:0:shortest=1,format=yuv420p", "v")
        return graph
    # The upper half inverts the picture. The lower half is laid over the result.
    first, second, letters, normal, picture = map(graph.label, ("upper", "lower", "letters", "normal", "picture"))
    graph.add(f"[{drawn}:v]split=2{first}{second}")
    graph.add(f"{first}crop={width}:{height}:0:0,format=gbrp{letters}")
    graph.add(f"{second}crop={width}:{height}:0:{height}{normal}")
    graph.add(f"{under}format=gbrp{picture}")
    graph.picture(f"{picture}{letters}blend=all_mode=difference,format=yuv420p", "inverted")
    graph.picture(f"{graph.video}{normal}overlay=0:0:shortest=1,format=yuv420p", "v")
    return graph


def _overlays(style, plan, duration, hidden):
    """Raw transparent pictures, drawn once when they repeat."""
    cache = FrameCache()
    for index in range(math.ceil(duration * style.fps)):
        time = index / style.fps
        concealed = any(left <= time < right for left, right in hidden)
        key = () if concealed else tuple(style.get_frame_elements(plan, time))
        picture = cache.get(key)
        if picture is None:
            picture = style.draw(key)
            cache.put(key, picture)
        yield picture
