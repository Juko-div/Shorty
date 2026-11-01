"""
Tools package officiel de Shorty AI.
Fournit la suite modulaire complète pour la découpe, le sous-titrage et le recadrage.
"""

from tools.transcriber import process_video_to_transcript
from tools.detector import detect_viral_segments
from tools.boundary import snap_short_boundaries, load_all_words
from tools.reframer import get_smart_reframing_filter
from tools.subtitles import generate_subtitles_ass, get_available_templates
from tools.title import create_title_overlay
from tools.cutter import cut_and_reframe
from tools.captions import generate_social_caption, save_or_update_caption_file
from tools.ffmpeg import get_ffmpeg_exe, get_optimal_encoder, get_video_metadata, run_ffmpeg
from tools.downloader import download_youtube_video
from tools.cleanup import cleanup_temp_files, check_and_clean_on_video_switch
from tools.subtitles_detector import detect_burned_in_subtitles
from tools.bleeper import (
    is_profanity,
    mask_profane_word,
    find_profanities_in_words,
    build_bleep_intervals,
    build_audio_bleep_filter,
    audit_transcript_profanities
)
from tools.layout_specs import (
    load_formats_spec,
    get_format_spec,
    get_all_formats,
    get_elements_spec,
    validate_and_sanitize_layout_options,
    resolve_format_id
)

__all__ = [
    "process_video_to_transcript",
    "detect_viral_segments",
    "snap_short_boundaries",
    "load_all_words",
    "get_smart_reframing_filter",
    "generate_subtitles_ass",
    "get_available_templates",
    "create_title_overlay",
    "cut_and_reframe",
    "generate_social_caption",
    "save_or_update_caption_file",
    "get_ffmpeg_exe",
    "get_optimal_encoder",
    "get_video_metadata",
    "run_ffmpeg",
    "download_youtube_video",
    "cleanup_temp_files",
    "check_and_clean_on_video_switch",
    "detect_burned_in_subtitles",
    "is_profanity",
    "mask_profane_word",
    "find_profanities_in_words",
    "build_bleep_intervals",
    "build_audio_bleep_filter",
    "audit_transcript_profanities",
    "load_formats_spec",
    "get_format_spec",
    "get_all_formats",
    "get_elements_spec",
    "validate_and_sanitize_layout_options",
    "resolve_format_id"
]
