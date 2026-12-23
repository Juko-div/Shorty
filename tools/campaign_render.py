"""Resolve campaign settings before expensive analysis or media execution."""
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

from tools import clip_fx
from tools.edit_plan import PODCAST_MODES
from tools.editorial_plan import COMPOSED_CAPTION_STYLES
from tools.engine.render_plan import Preparation, RenderPlan
from tools.manifest import build_clip_identity


@dataclass(frozen=True)
class CampaignBatch:
    video: str
    transcript: Optional[str]
    transcript_sha256: Optional[str]
    render_library_sha256: str
    layout: dict
    flags: dict
    profile: dict
    explicit_title_duration: bool
    podcast: bool

    def _extras(self, clip, project):
        """Sounds and colours of the plan. The colour of the campaign serves the clips that have none."""
        from tools.decide.extras import read_color, read_sfx

        found, color = {}, clip.get("color")
        if clip.get("sfx"):
            found["sfx"] = read_sfx(clip["sfx"], float(clip["start"]), float(clip["end"]))
        if color is None:
            color = self.profile.get("color")
        if color is not None:
            found["color"] = read_color(color, Path(self.profile.get("_file_path") or "").parent)
        if found and (project or "duo_revision" in clip):
            raise ValueError("« sfx » et « color » ne sont pas pris en charge par --save-project ni par une révision duo.")
        return found

    def resolve(self, clip, title, *, directory=None, destination=None):
        """Cheap first pass, including only approved decisions and effective defaults."""
        layout, flags, profile = self.layout, self.flags, self.profile
        start, end = float(clip["start"]), float(clip["end"])
        duration = layout["title_duration"]
        if duration is not None and not self.explicit_title_duration and clip.get("title_duration") is not None:
            duration = min(float(clip["title_duration"]), end - start)
        style = flags["sub_template"]
        policy = None if flags.get("force_subs") else layout["source_caption_policy"]
        prep = Preparation(
            source_caption_policy=policy, podcast=self.podcast,
            preview_legacy=flags.get("preview_legacy", False),
            micro_snap=bool(flags.get("micro_snap")), visual_only=clip.get("visual_only") is True,
            min_duration=profile.get("min_duration"), max_duration=profile.get("max_duration"),
            preserve_illustrations=profile.get("preserve_illustrations") is True,
        )
        options = {k: layout[k] for k in (
            "mode", "duo_mode", "framing_focus", "enable_title", "watermark_path",
            "end_cta", "guest_name", "exposure", "sharpen", "video_filter", "title_font",
            "square_bg", "watermark_config",
        )}
        options.update(
            sub_template=style, enable_subtitles=not flags.get("no_subs") and style != "none",
            title_duration=duration, bleep=flags.get("bleep", False),
            bleep_sound=flags.get("bleep_sound", "duck"), money_sfx=flags.get("money_sfx", False),
            podcast_sfx=flags.get("podcast_sfx", False), encoder=flags["encoder"],
            loudnorm=not flags.get("no_loudnorm"),
            title_keywords=clip.get("keywords") or clip.get("title_keywords") or flags.get("title_keywords"),
            **clip_fx.resolve_options(flags, clip),
        )
        options.update(self._extras(clip, project=destination is None))
        plan = RenderPlan(
            video=self.video, transcript=self.transcript, start=start, end=end, approved_bounds=(start, end),
            hook_title=title if layout["enable_title"] else None,
            preparation=prep, options=deepcopy(options), transcript_sha256=self.transcript_sha256,
            render_library_sha256=self.render_library_sha256,
            edit_plan=deepcopy(clip.get("_edit_plan")), editorial_plan=deepcopy(clip.get("_editorial_plan")),
        )

        if "duo_revision" in clip:
            from tools.duo_revision import resolve

            revision = resolve(clip["duo_revision"], directory, plan, destination)
            plan = replace(plan, duo=revision, options={**plan.options, "encoder": "cpu"})
        return plan


def _prepare_bounds(plan, transcript_data, notify=None):
    p = plan.preparation
    start, end, edit = plan.start, plan.end, plan.edit_plan
    align = not (plan.editorial_plan or p.visual_only)
    minimum = 0 if p.min_duration is None else p.min_duration
    maximum = float("inf") if p.max_duration is None else p.max_duration
    if p.micro_snap and align and not edit and plan.transcript and Path(plan.transcript).exists():
        from tools.boundary import load_all_words, micro_snap_approved_boundaries

        try:
            start, end = micro_snap_approved_boundaries(
                all_words=load_all_words(transcript_data), start_time=start, end_time=end,
                min_duration=minimum, max_duration=maximum,
            )
        except (ValueError, TypeError, KeyError, IndexError, OSError, RuntimeError) as exc:
            # Best-effort legacy adjustment: keep the approved bounds.
            if notify:
                notify(f"Micro-Snap ignoré ({type(exc).__name__})")
        else:
            if notify and (start, end) != (plan.start, plan.end):
                notify(f"Micro-Snap {plan.start}s->{plan.end}s ajusté à {start}s->{end}s")
    return start, end, align, minimum, maximum


def prepare(plan, transcript_data, metadata, notify=None):
    """Second pass after a cache miss. Never realign director-approved compositions."""
    if plan.duo:
        return plan
    p, opts = plan.preparation, plan.options
    edit = plan.edit_plan
    start, end, align, minimum, maximum = _prepare_bounds(plan, transcript_data, notify)
    if edit is None and metadata and opts["mode"] in PODCAST_MODES and not p.preview_legacy:
        from tools.podcast import prepare_podcast

        start, end, edit = prepare_podcast(
            plan.video, start, end, transcript_data, metadata, align=align,
            captions=opts["enable_subtitles"] and opts["sub_template"] not in COMPOSED_CAPTION_STYLES,
            framing_focus=opts["framing_focus"], duo_mode=opts["duo_mode"],
            preserve_illustrations=p.preserve_illustrations, min_duration=minimum, max_duration=maximum,
        )
    return plan.prepared(start, end, edit)


def validate_project_duo(plan, metadata):
    opts = plan.options
    if opts["mode"] != "split" or opts["duo_mode"] != "split":
        raise ValueError("--project-framing duo requiert le format et le mode duo split.")
    if opts["framing_focus"]:
        raise ValueError("Le cadrage de campagne explicite est incompatible avec --project-framing duo.")
    if plan.edit_plan is not None or plan.editorial_plan is not None or plan.duo is not None:
        raise ValueError("--project-framing duo ne peut remplacer un montage, un plan éditorial ou une révision duo.")
    if metadata["width"] <= metadata["height"] or metadata.get("rotation"):
        raise ValueError("--project-framing duo requiert une source horizontale sans rotation.")


def prepare_project_duo(plan, transcript_data, metadata):
    """Keep the historical cut preparation and leave visual decisions to the project."""
    from tools.podcast import prepare_podcast_boundaries

    validate_project_duo(plan, metadata)
    start, end, align, minimum, maximum = _prepare_bounds(plan, transcript_data)
    start, end, approved, notes = prepare_podcast_boundaries(
        plan.video, start, end, dict(transcript_data), metadata, align=align,
        min_duration=minimum, max_duration=maximum,
    )
    return plan.prepared(start, end, None), {"approved_bounds": approved, "audio_boundaries": notes}


def identity(plan):
    return build_clip_identity(
        plan.video, plan.start, plan.end, plan.hook_title, plan.manifest_params(),
        editorial_plan=plan.editorial_plan, edit_plan=plan.edit_plan,
    )


def cutter_args(plan, output):
    """Translate decisions into the existing renderer's call signature."""
    return dict(
        video_path=plan.video, start_time=plan.start, end_time=plan.end,
        hook_title=plan.hook_title, transcript_path=plan.transcript, output_path=output,
        is_podcast=plan.preparation.podcast, source_caption_policy=plan.preparation.source_caption_policy,
        preserve_illustrations=plan.preparation.preserve_illustrations,
        snap_boundaries=False, editorial_plan=plan.editorial_plan, edit_plan=plan.edit_plan,
        **plan.options,
    )


def execute(plan, output, cutter):
    if plan.duo:
        from tools.duo_revision import render

        return render(plan, output)
    return cutter(**cutter_args(plan, output))
