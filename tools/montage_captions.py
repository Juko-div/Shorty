"""Local caption treatment for the two special montage layouts."""

from config import SUBTITLE_TEMPLATES
from tools.boundary import load_all_words
from tools.bleeper import is_profanity, mask_profane_word
from tools.edit_plan import CARD_MODES, CARD_TITLE_MODES
from tools.subtitles import format_ass_time


def write_montage_captions(path, transcript, plan, mode, template, mask_profanity):
    style = SUBTITLE_TEMPLATES.get(template, SUBTITLE_TEMPLATES["karaoke"])
    font = style["font_name"]
    color = style.get("highlight_color", "&H0000E8FF")
    words = load_all_words(transcript)
    clip_start = plan["source_start"]
    center = 1020 if mode in CARD_TITLE_MODES else 960
    lines = [
        "[Script Info]", "ScriptType: v4.00+", "PlayResX: 1080", "PlayResY: 1920",
        "[V4+ Styles]",
        "Format: Name, Fontname, Fontsize, PrimaryColour, SecondaryColour, OutlineColour, BackColour,"
        " Bold, Italic, Underline, StrikeOut, ScaleX, ScaleY, Spacing, Angle, BorderStyle,"
        " Outline, Shadow, Alignment, MarginL, MarginR, MarginV, Encoding",
        f"Style: Montage,{font},78,&H00FFFFFF,{color},&H00191922,&H00191922,"
        "-1,0,0,0,100,100,0,0,1,3,0,5,65,65,0,1",
        "[Events]",
        "Format: Layer, Start, End, Style, Name, MarginL, MarginR, MarginV, Effect, Text",
    ]
    for interval in plan["intervals"]:
        frame = interval["frame"]
        if frame not in ("panels", "typography"):
            continue
        left, right = interval["start"], interval["end"]
        tokens = []
        for word in words:
            a, b = word["start"] - clip_start, word["end"] - clip_start
            if not left <= (a + b) / 2 < right or not a < b:
                continue
            value = word["word"]
            if mask_profanity and is_profanity(value, lang=transcript.get("language")):
                value = mask_profane_word(value)
            value = value.replace("\\", "＼").replace("{", "｛").replace("}", "｝")
            tokens.append((max(left, a), min(right, b), value))
        group = []
        limit = 3 if frame == "typography" else 4
        for token in tokens:
            if group and (len(group) == limit or token[0] - group[-1][1] > 0.18
                          or sum(len(w[2]) + 1 for w in group) + len(token[2]) > 23):
                _event(lines, group, center, frame, mode)
                group = []
            group.append(token)
        if group:
            _event(lines, group, center, frame, mode)
    path.write_text("\n".join(lines) + "\n", encoding="utf-8")


def _event(lines, group, center, frame, mode):
    start, end = group[0][0], group[-1][1]
    if format_ass_time(start) == format_ass_time(end):
        return
    size = 88 if frame == "typography" else (50 if mode in CARD_MODES else 58)
    size = min(size, 1700 // max(1, sum(len(token[2]) + 1 for token in group)))
    anim = r"\fscx92\fscy92\t(0,120,\fscx100\fscy100)" if frame == "typography" else ""
    tags = rf"{{\an5\pos(540,{center})\fs{size}{anim}}}"
    parts = []
    tick = round(start * 100)
    for a, b, word in group:
        left, right = max(tick, round(a * 100)), max(tick, round(b * 100))
        if left > tick:
            parts.append(rf"{{\k{left - tick}}}")
        parts.append(rf"{{\k{max(1, right - left)}}}{word}")
        tick = max(left, right)
    lines.append(f"Dialogue: 0,{format_ass_time(start)},{format_ass_time(end)},Montage,,0,0,0,,"
                 + tags + " ".join(parts))
