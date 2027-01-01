"""Resolve campaign settings before expensive analysis or media execution."""
import hashlib
import json
from copy import deepcopy
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Optional

from tools import clip_fx
from tools.decide.people import fingerprint
from tools.edit_plan import PODCAST_MODES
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

    def _extras(self, clip):
        """Sounds, colours, windows and caption choices of the plan. The colour of the campaign serves the clips that have none."""
        from tools.decide.extras import read_captions, read_color, read_sfx, read_windows

        found, color = {}, clip.get("color")
        if clip.get("sfx"):
            found["sfx"] = read_sfx(clip["sfx"], float(clip["start"]), float(clip["end"]))
        if clip.get("windows"):
            found["windows"] = read_windows(clip["windows"], float(clip["start"]), float(clip["end"]))
        if clip.get("captions"):
            found["caption_choices"] = read_captions(clip["captions"], float(clip["start"]), float(clip["end"]))
        if color is None:
            color = self.profile.get("color")
        if color is not None:
            found["color"] = read_color(color, Path(self.profile.get("_file_path") or "").parent)
        if found and "duo_revision" in clip:
            raise ValueError("« sfx », « color », « windows » et « captions » ne sont pas pris en charge par une révision duo.")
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
            people=fingerprint(self.video), min_duration=profile.get("min_duration"), max_duration=profile.get("max_duration"),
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
        if layout.get("title_alone"):
            options["title_alone"] = True
        options.update(self._extras(clip))
        plan = RenderPlan(
            video=self.video, transcript=self.transcript, start=start, end=end, approved_bounds=(start, end),
            hook_title=title if layout["enable_title"] else None,
            preparation=prep, options=deepcopy(options), transcript_sha256=self.transcript_sha256,
            render_library_sha256=self.render_library_sha256,
            edit_plan=deepcopy(clip.get("_edit_plan")),
        )

        if "duo_revision" in clip:
            from tools.duo_revision import resolve

            revision = resolve(clip["duo_revision"], directory, plan, destination)
            plan = replace(plan, duo=revision, options={**plan.options, "encoder": "cpu"})
        return plan


def _prepare_bounds(plan, transcript_data, notify=None):
    p = plan.preparation
    start, end, edit = plan.start, plan.end, plan.edit_plan
    align = not p.visual_only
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
        from tools.decide.passage import prepare as framed

        start, end, edit = framed(
            plan.video, start, end, transcript_data, metadata, mode=opts["mode"], duo_mode=opts["duo_mode"],
            focus=opts["framing_focus"], align=align, min_duration=minimum, max_duration=maximum,
        )
    return plan.prepared(start, end, edit)


def identity(plan):
    return build_clip_identity(
        plan.video, plan.start, plan.end, plan.hook_title, plan.manifest_params(),
        edit_plan=plan.edit_plan,
    )


def request_hash(plan, clip, profile):
    """What was asked for a clip: its passage in the plan, the profile of the lot, the words and the files. Never what Shorty deduced."""
    files = sorted(identity(plan)["assets"]["extra_assets"].values())
    asked = [clip, {key: value for key, value in profile.items() if key != "_file_path"}, plan.transcript_sha256, plan.preparation.people, files]
    return hashlib.sha256(json.dumps(asked, sort_keys=True, ensure_ascii=False, default=str).encode("utf-8")).hexdigest()


KEPT_CHOICES = ("mode", "sub_template", "sfx", "color", "windows", "caption_choices")
SNAP = 1.0  # The bounds of a finished clip follow the words: a little apart from those of the plan.


def same_request(saved, plan, clip, profile):
    """Whether a finished clip of a lot answers what is asked now. Lots made before `request_hash` are compared on their main choices."""
    known = saved["metadata"].get("request_hash")
    if known or plan.duo or plan.edit_plan:
        return known == request_hash(plan, clip, profile)
    now, then = identity(plan), saved["render_params"]
    return (saved["source"]["sha256"] == now["source"]["sha256"]
            and all(abs(saved["clip"][side] - now["clip"][side]) <= SNAP for side in ("start", "end"))
            and now["clip"]["hook_title"] in ("", saved["clip"]["hook_title"])
            and then["preparation"].get("people") == plan.preparation.people
            and then["transcript_sha256"] == plan.transcript_sha256
            and all(then.get(key) == now["render_params"].get(key) for key in KEPT_CHOICES))


def cutter_args(plan, output):
    """Translate decisions into the existing renderer's call signature."""
    return dict(
        video_path=plan.video, start_time=plan.start, end_time=plan.end,
        hook_title=plan.hook_title, transcript_path=plan.transcript, output_path=output,
        is_podcast=plan.preparation.podcast, source_caption_policy=plan.preparation.source_caption_policy,
        snap_boundaries=False, edit_plan=plan.edit_plan,
        **plan.options,
    )


def execute(plan, output, cutter):
    if plan.duo:
        from tools.duo_revision import render

        return render(plan, output)
    return cutter(**cutter_args(plan, output))
