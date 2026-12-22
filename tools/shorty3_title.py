"""Render the standard campaign headline on a v1 project canvas."""

import os
from pathlib import Path

from PIL import Image

import config
from tools import emoji, title
from tools.engine.validation import FULL_TITLE_CANVAS


def render_full_title(text, destination, size):
    title.create_title_overlay(
        text, destination, *FULL_TITLE_CANVAS, layout_mode="full",
        allow_emoji_download=False,
    )
    if size != FULL_TITLE_CANVAS:
        with Image.open(destination) as overlay:
            preview = overlay.resize(size, Image.Resampling.LANCZOS)
        preview.save(destination)


def dependencies_for_titles(texts):
    paths = {Path(module.__file__) for module in (config, title, emoji)}
    paths.add(Path(__file__))
    # Include candidates that could take over if a font is added or changed.
    paths.update(title.bold_font_paths())
    resolved_font = getattr(title.get_bold_font(52), "path", None)
    if isinstance(resolved_font, (bytes, str, os.PathLike)):
        paths.add(Path(os.fsdecode(resolved_font)).resolve())
    for text in texts:
        for token, is_emoji in emoji.split_title_tokens(title.format_title_casing(text.strip())):
            if is_emoji:
                paths.update(emoji.apple_emoji_paths(token))
    return sorted(paths)
