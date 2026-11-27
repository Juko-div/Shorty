"""
Tools package officiel de Shorty AI.
Fournit la suite modulaire complète pour la découpe, le sous-titrage et le recadrage.
Chargement paresseux (PEP 562) pour accélérer le démarrage CLI et éviter d'importer
OpenCV, SciPy ou Pillow sur les commandes légères.
"""

import importlib
from typing import Any

_LAZY_EXPORTS = {
    "process_video_to_transcript": ("tools.transcriber", "process_video_to_transcript"),
    "detect_viral_segments": ("tools.detector", "detect_viral_segments"),
    "detect_video_genre": ("tools.detector", "detect_video_genre"),
    "score_entertainment_dynamics": ("tools.detector", "score_entertainment_dynamics"),
    "generate_hook_title": ("tools.detector", "generate_hook_title"),
    "snap_short_boundaries": ("tools.boundary", "snap_short_boundaries"),
    "load_all_words": ("tools.boundary", "load_all_words"),
    "get_smart_reframing_filter": ("tools.reframer", "get_smart_reframing_filter"),
    "generate_subtitles_ass": ("tools.subtitles", "generate_subtitles_ass"),
    "get_available_templates": ("tools.subtitles", "get_available_templates"),
    "create_title_overlay": ("tools.title", "create_title_overlay"),
    "cut_and_reframe": ("tools.cutter", "cut_and_reframe"),
    "generate_social_caption": ("tools.captions", "generate_social_caption"),
    "save_or_update_caption_file": ("tools.captions", "save_or_update_caption_file"),
    "get_ffmpeg_exe": ("tools.ffmpeg", "get_ffmpeg_exe"),
    "get_optimal_encoder": ("tools.ffmpeg", "get_optimal_encoder"),
    "get_video_metadata": ("tools.ffmpeg", "get_video_metadata"),
    "run_ffmpeg": ("tools.ffmpeg", "run_ffmpeg"),
    "download_youtube_video": ("tools.downloader", "download_youtube_video"),
    "cleanup_temp_files": ("tools.cleanup", "cleanup_temp_files"),
    "check_and_clean_on_video_switch": ("tools.cleanup", "check_and_clean_on_video_switch"),
    "detect_burned_in_subtitles": ("tools.subtitles_detector", "detect_burned_in_subtitles"),
    "is_profanity": ("tools.bleeper", "is_profanity"),
    "mask_profane_word": ("tools.bleeper", "mask_profane_word"),
    "find_profanities_in_words": ("tools.bleeper", "find_profanities_in_words"),
    "build_bleep_intervals": ("tools.bleeper", "build_bleep_intervals"),
    "build_audio_bleep_filter": ("tools.bleeper", "build_audio_bleep_filter"),
    "audit_transcript_profanities": ("tools.bleeper", "audit_transcript_profanities"),
    "load_formats_spec": ("tools.layout_specs", "load_formats_spec"),
    "get_format_spec": ("tools.layout_specs", "get_format_spec"),
    "get_all_formats": ("tools.layout_specs", "get_all_formats"),
    "get_elements_spec": ("tools.layout_specs", "get_elements_spec"),
    "validate_and_sanitize_layout_options": ("tools.layout_specs", "validate_and_sanitize_layout_options"),
    "resolve_format_id": ("tools.layout_specs", "resolve_format_id"),
    "compute_file_digest": ("tools.manifest", "compute_file_digest"),
    "get_cached_file_digest": ("tools.manifest", "get_cached_file_digest"),
    "build_clip_identity": ("tools.manifest", "build_clip_identity"),
    "write_export_manifest": ("tools.manifest", "write_export_manifest"),
    "verify_export_manifest": ("tools.manifest", "verify_export_manifest"),
    "get_manifest_path": ("tools.manifest", "get_manifest_path"),
    "KineticSubtitleRenderer": ("tools.kinetic_subtitles", "KineticSubtitleRenderer"),
    "KineticPlanner": ("tools.kinetic_subtitles", "KineticPlanner"),
    "render_kinetic_clip": ("tools.kinetic_subtitles", "render_kinetic_clip"),
    "validate_kinetic_plan": ("tools.kinetic_subtitles", "validate_kinetic_plan"),
    "load_kinetic_style": ("tools.kinetic_subtitles", "load_kinetic_style"),
    "MotionSubtitleRenderer": ("tools.motion_subtitles", "MotionSubtitleRenderer"),
    "MotionPlanner": ("tools.motion_subtitles", "MotionPlanner"),
    "validate_motion_plan": ("tools.motion_subtitles", "validate_motion_plan"),
    "load_motion_style": ("tools.motion_subtitles", "load_motion_style"),
    "micro_snap_approved_boundaries": ("tools.boundary", "micro_snap_approved_boundaries"),
    "autofix_curated_plan": ("tools.curation", "autofix_curated_plan"),
    "build_curation_view_markdown": ("tools.curation", "build_curation_view_markdown"),
    "build_curator_delegation_prompt": ("tools.curation", "build_curator_delegation_prompt"),
    "prepare_captions_handoff": ("tools.curation", "prepare_captions_handoff"),
    "audit_export_clip": ("tools.qa", "audit_export_clip"),
    "audit_exports_folder": ("tools.qa", "audit_exports_folder"),
}

__all__ = list(_LAZY_EXPORTS.keys())


def __getattr__(name: str) -> Any:
    if name in _LAZY_EXPORTS:
        module_name, attr_name = _LAZY_EXPORTS[name]
        module = importlib.import_module(module_name)
        value = getattr(module, attr_name)
        globals()[name] = value
        return value
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")
