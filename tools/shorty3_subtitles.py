"""ASS overlay for the editable Shorty 3 subtitle track."""

import math
from pathlib import Path


def _ass_time(seconds):
    ticks = round(seconds * 100)
    hours, rest = divmod(ticks, 360_000)
    minutes, rest = divmod(rest, 6_000)
    whole, fraction = divmod(rest, 100)
    return f"{hours}:{minutes:02d}:{whole:02d}.{fraction:02d}"


def _ass_color(color):
    red, green, blue = color[1:3], color[3:5], color[5:7]
    return f"&H00{blue}{green}{red}"


def _literal(text):
    # A zero-width word joiner after a backslash keeps literal \N and \h
    # from becoming ASS control sequences. Escape braces for libass.
    text = text.replace("\\", "\\\u2060").replace("{", r"\{").replace("}", r"\}")
    return r"\N".join(text.splitlines())


def _animation(name, length_ms):
    if name == "fade":
        ramp = min(120, length_ms // 2)
        return rf"{{\fad({ramp},{ramp})}}"
    if name == "pop":
        ramp = min(140, length_ms)
        return rf"{{\fscx85\fscy85\t(0,{ramp},\fscx100\fscy100)}}"
    return ""


def overlay(track, scratch, width, height):
    """Write one ASS file and produce the filter for the composed video."""
    style = track["style"]
    # Reconstruct the original cues in a rebased review window. Moving the
    # video clock temporarily preserves each animation's elapsed time.
    cues = [
        (
            float(item["start"]) - float(item.get("_phase", 0)),
            float(item.get("_full_duration", item["duration"])),
            item["text"],
        )
        for item in track["items"]
    ]
    shift = math.ceil(max(0, -min(start for start, _, _ in cues)))
    alignment = {"top": 8, "center": 5, "bottom": 2}[style["position"]]
    primary = _ass_color(style["color"])
    outline = _ass_color(style["outline_color"])
    bold = -1 if style["preset"] == "bold" else 0
    horizontal_margin = max(1, round(width * 0.06))
    vertical_margin = max(1, round(height * 0.06))
    lines = [
        "[Script Info]",
        "ScriptType: v4.00+",
        f"PlayResX: {width}",
        f"PlayResY: {height}",
        "ScaledBorderAndShadow: yes",
        "",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour, "
        "Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle, "
        "Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Caption,{style['font']},{style['size']},{primary},{primary},{outline},&HFF000000,"
        f"{bold},0,0,0,100,100,0,0,1,{style['outline']},0,{alignment},"
        f"{horizontal_margin},{horizontal_margin},{vertical_margin},1",
        "",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for start, length, text in cues:
        begin = _ass_time(start + shift)
        end = _ass_time(start + shift + length)
        if begin == end:
            continue
        animation = _animation(style["animation"], round(length * 1000))
        lines.append(f"Dialogue: 0,{begin},{end},Caption,,0,0,0,,{animation}{_literal(text)}")

    filename = "shorty3-captions.ass"
    (Path(scratch) / filename).write_text("\n".join(lines) + "\n", encoding="utf-8")
    # FFmpeg runs inside scratch, so the filter never parses an absolute path.
    filter_spec = f"ass=filename={filename}"
    if shift:
        filter_spec = f"setpts=PTS+{shift}/TB,{filter_spec},setpts=PTS-{shift}/TB"
    return filter_spec
