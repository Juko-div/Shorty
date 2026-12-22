"""Save a prepared campaign cut as a new, independent Shorty project."""
import hashlib
import json
from fractions import Fraction
from math import isfinite
from pathlib import Path

from tools import shorty3
from tools.boundary import load_all_words
from tools.engine.clipping import ExportSettings
from tools.engine.project import Project
from tools.engine.render_plan import audio_fades, effective_title
from tools.engine.validation import FULL_TITLE_CANVAS
from tools.ffmpeg import get_video_metadata
from tools.shorty_sdk import LocalProject


_NATIVE_MODES = {"smart", "full", "passthrough", "native"}
_SIMPLE_FRAMES = {"auto", "wide"}
_EXTERNAL_OPTIONS = ("watermark_path", "watermark_config", "end_cta", "title_font", "video_filter")


def _selection_snapshot(selection, index, plan):
    path = Path(selection).resolve()
    content = path.read_bytes()
    data = json.loads(content)
    if data.get("schema_version") != "shorty.curation/v1" or data.get("status") != "approved":
        raise ValueError("Une sélection de campagne approuvée est requise.")
    clips = data.get("clips", [])
    if type(index) is not int or not 1 <= index <= len(clips):
        raise ValueError("Index du clip approuvé hors limites.")
    source = data.get("source_path") or data.get("video_path")
    clip = clips[index - 1]
    if (not source or Path(source).resolve() != Path(plan.video).resolve()
            or (float(clip["start"]), float(clip["end"])) != tuple(plan.approved_bounds)):
        raise ValueError("Le RenderPlan ne correspond pas à la source ou aux bornes approuvées.")
    if "duo_revision" in clip or plan.duo is not None:
        raise ValueError("Une révision duo reste dans le pipeline historique.")
    if clip.get("editorial_plan") or plan.editorial_plan is not None:
        raise ValueError("Un plan éditorial de sous-titres reste dans le pipeline historique.")
    if clip.get("edit_plan") and plan.edit_plan is None:
        raise ValueError("La référence au plan de montage n’a pas été résolue.")
    return path, data, hashlib.sha256(content).hexdigest()


def _transcript_snapshot(selection, data, plan, transcript_data):
    reference = data.get("transcript_path")
    if not reference or not plan.transcript:
        raise ValueError("La transcription approuvée et résolue est requise.")
    transcript = Path(plan.transcript).resolve()
    if transcript != (selection.parent / reference).resolve():
        raise ValueError("Le RenderPlan référence une autre transcription.")
    content = transcript.read_bytes()
    digest = hashlib.sha256(content).hexdigest()
    if digest != plan.transcript_sha256 or digest != data.get("transcript_sha256"):
        raise ValueError("La transcription a changé depuis la préparation du clip.")
    if json.loads(content) != transcript_data:
        raise ValueError("Les mots fournis ne correspondent pas à la transcription approuvée.")
    return {"path": str(transcript), "sha256": digest, "timebase": transcript_data.get("timebase")}


def _check_edit_plan(edit):
    if edit is None:
        return
    intervals = edit.get("intervals", [])
    if (edit.get("schema_version") != "shorty.edit/v1"
            or edit.get("timebase") != "clip_relative"
            or len(intervals) != 1
            or set(intervals[0]) - {"start", "end", "frame", "reason"}
            or intervals[0]["frame"] not in _SIMPLE_FRAMES
            or set(edit) - {"schema_version", "timebase", "source_start", "intervals",
                            "approved_bounds", "audio_boundaries", "montage_version", "speaker_status",
                            "backend", "turns", "visual_evidence", "shots"}):
        raise ValueError("Un montage complexe ou comportant des références reste dans le pipeline historique.")


def _title(plan, mode, duration):
    opts = plan.options
    configured = opts["title_duration"]
    enabled, effective = effective_title(mode, opts["enable_title"], configured)
    text = plan.hook_title
    active = bool(enabled and text and text.strip())
    limits = None
    if active:
        # A positive duration is printed at two decimals in cutter.py's overlay expression.
        overlay = float(f"{effective:.2f}") if effective is not None and effective > 0 else None
        limits = [0.0, min(duration, overlay) if overlay is not None else duration]
    return {"text": text, "configured_duration": configured, "clip_interval": limits}


def _can_share_title(opts, output, title):
    interval = title["clip_interval"]
    if (not interval or interval[1] <= 0 or opts["mode"] != "full"
            or (output.width, output.height) != FULL_TITLE_CANVAS
            or any(opts.get(key) for key in ("guest_name", "title_keywords", "title_font"))
            or "advercase" in str(opts["sub_template"]).lower()):
        return False

    from tools.emoji import apple_emoji_paths, split_title_tokens
    from tools.title import format_title_casing

    tokens = split_title_tokens(format_title_casing(title["text"].strip()))
    return all(any(path.is_file() for path in apple_emoji_paths(token)) for token, is_emoji in tokens if is_emoji)


def _check_subtitle_words(edit, words):
    notes = edit.get("audio_boundaries", {})
    anchors = {side: notes[f"{side}_word"] for side in ("start", "end") if f"{side}_word" in notes}
    if not anchors:
        return

    # Analysis can record an anchor without changing its timestamp. Only accept
    # this case when the cutter's additional filtering would also be a no-op.
    if any(not isinstance(anchor, dict) or side not in anchor
           or anchor[side] != anchor.get("time") for side, anchor in anchors.items()):
        raise ValueError("Les corrections locales des mots restent dans le pipeline historique.")
    approved = edit.get("approved_bounds")
    for word in words:
        if (word["start"] > word["end"] - 0.01 or
                (approved and (word["end"] <= approved[0] or word["start"] >= approved[1]))):
            raise ValueError("Les corrections locales des mots restent dans le pipeline historique.")


def _differences(plan, meta, output, title, *, project_subtitles, duo_boundaries):
    opts = plan.options
    differences = []
    edit = plan.edit_plan
    simple_auto = edit is not None and edit["intervals"][0]["frame"] == "auto"
    if duo_boundaries is not None:
        differences.append("Cadrage split remplacé par deux suivis locaux et des vues jointives. Composition et suivi de campagne non reproduits.")
    elif (opts["mode"] not in _NATIVE_MODES or (edit is not None and not simple_auto)
            or (edit is None and opts.get("framing_focus"))
            or (meta["width"], meta["height"]) != (output.width, output.height)
            or meta.get("rotation") != 0):
        differences.append("Cadrage et format de campagne remplacés par une simple mise au format 9:16.")
    if opts["encoder"] != output.encoder:
        differences.append("Encodeur de campagne indisponible dans le projet. Sélection automatique utilisée.")
    if meta["fps"] != output.fps:
        differences.append("Cadence de la source remplacée par la cadence entière du projet.")
    if title.get("title_layout") == "full":
        differences.append("Titre éditable avec l’habillage de campagne. Il peut disparaître une image plus tôt dans le projet.")
    elif title["clip_interval"] is not None:
        differences.append("Titre statique éditable avec le style du projet. L’habillage et la limite à l’image de campagne peuvent différer.")
    if project_subtitles:
        differences.append("Sous-titres éditables regroupés à partir des mots source, avec le style du projet au lieu du style, de l’animation et du placement de campagne.")
        if plan.preparation.source_caption_policy:
            differences.append("Incrustations source non détectées. La règle de conservation ou de complément de campagne ne s’applique pas.")
        if opts["bleep"]:
            differences.append("Texte des sous-titres conservé sans censure de campagne.")
    elif opts["enable_subtitles"] and opts["sub_template"] != "none":
        differences.append("Mots horodatés conservés sans sous-titres superposés ni style de campagne.")
    if opts["loudnorm"]:
        differences.append("Son source conservé sans normalisation de campagne.")
    if opts["bleep"] or opts["money_sfx"] or opts["podcast_sfx"] or opts["text_sfx"] != "none":
        differences.append("Censure et effets sonores de campagne absents.")
    if opts["exposure"] or opts["sharpen"] or opts["intro"] != "none":
        differences.append("Effets d’image, étalonnage et effets d’ouverture de campagne absents.")
    notes = (duo_boundaries or edit or {}).get("audio_boundaries", {})
    if not project_subtitles and opts["enable_subtitles"] and {"start_word", "end_word"}.intersection(notes):
        differences.append("Mots de la transcription source conservés sans corrections locales des sous-titres.")
    return differences


def save_campaign_project(plan, destination, *, selection, index, transcript_data,
                          allow_draft=False, project_subtitles=False, duo_boundaries=None):
    """Import prepared decisions without modifying the campaign or producing a render."""
    path, selection_data, selection_sha = _selection_snapshot(selection, index, plan)
    transcript = _transcript_snapshot(path, selection_data, plan, transcript_data)
    _check_edit_plan(plan.edit_plan)
    project_duo = duo_boundaries is not None
    if project_duo:
        if not allow_draft or plan.edit_plan is not None:
            raise ValueError("Le suivi duo requiert un brouillon sans montage approuvé.")
        from tools.layout_specs import resolve_format_id

        clip_mode = selection_data["clips"][index - 1].get("mode", "split")
        if not isinstance(clip_mode, str) or resolve_format_id(clip_mode) != "split":
            raise ValueError("Le format approuvé du clip est incompatible avec le projet duo.")
    opts = plan.options
    if project_subtitles:
        if not allow_draft:
            raise ValueError("--project-subtitles requiert --allow-draft.")
        if not opts["enable_subtitles"] or opts["sub_template"] == "none":
            raise ValueError("--project-subtitles requiert des sous-titres de campagne activés.")
    external = [key for key in _EXTERNAL_OPTIONS if opts.get(key)]
    if external:
        raise ValueError("Références ou filtres externes réservés au pipeline historique : " + ", ".join(external))

    meta = get_video_metadata(plan.video)
    if not meta["has_audio"]:
        raise ValueError("Le cutter historique requiert une piste audio source.")
    if project_duo:
        from tools.campaign_render import validate_project_duo

        validate_project_duo(plan, meta)
    # Match the cutter's input seek precision and minimum duration.
    start = float(f"{plan.start:.3f}")
    legacy_duration = max(0.5, plan.end - plan.start)
    duration = float(f"{legacy_duration:.3f}")
    end = float(f"{start + duration:.3f}")
    if not isfinite(meta["duration"]) or meta["duration"] <= 0 or end > meta["duration"] + 0.001:
        raise ValueError("La coupe effective dépasse le média source ou sa durée est inconnue.")
    fps = meta["fps"]
    if not isfinite(fps) or fps <= 0:
        raise ValueError("Cadence de la source inconnue.")
    encoder = opts["encoder"]
    output = ExportSettings(fps=max(1, round(fps)),
                            encoder=encoder if encoder in ("cpu", "qsv", "auto") else "auto")
    duration = float(Fraction(str(end)) - Fraction(str(start)))
    title = _title(plan, opts["mode"], duration)
    if allow_draft and _can_share_title(opts, output, title):
        title["title_layout"] = "full"
    differences = _differences(
        plan, meta, output, title, project_subtitles=project_subtitles, duo_boundaries=duo_boundaries,
    )
    if differences and not allow_draft:
        raise ValueError("Import fidèle indisponible. " + " ".join(differences) + " Utiliser --allow-draft pour un brouillon.")

    project = LocalProject.from_source(plan.video, start, end, output=output,
                                       words=load_all_words(transcript_data))
    if title["clip_interval"] is not None and title["clip_interval"][1] > 0:
        project = project.with_title(
            "title", title["text"], duration=title["clip_interval"][1], title_layout=title.get("title_layout"),
        )
    document = project.to_document()
    source_digest = selection_data.get("source_sha256")
    if source_digest and document["media"][0]["sha256"] != source_digest:
        raise ValueError("La vidéo source a changé depuis la validation de la sélection.")
    cut = document["tracks"][0]["items"][0]
    # Micro-fades belong on audio only. Applying them to the video item would fade the image too.
    audio = {key: cut[key] for key in ("media", "source_start", "start", "duration")}
    fade_in, fade_out = audio_fades(legacy_duration)
    audio.update(id="source-audio", type="audio", fade_in=round(fade_in, 3), fade_out=round(fade_out, 3))
    cut["audio"] = False
    document["tracks"].append({"id": "audio", "items": [audio]})
    if project_subtitles:
        _check_subtitle_words(duo_boundaries or plan.edit_plan or {}, cut["words"])
        if not any(word["word"] for word in cut["words"]):
            raise ValueError("Aucun mot exploitable pour les sous-titres de la coupe effective.")
        style = {"position": "center"} if project_duo else None
        document = Project(document).with_subtitles(style=style).to_document()
    if project_duo:
        from tools.engine.framing import plan_from_observations
        from tools.face_tracks import collect_observations

        samples = collect_observations(Path(plan.video).resolve(), cut["source_start"], cut["duration"])
        if any(len(sample.faces) > 2 for sample in samples):
            raise ValueError("Plus de deux visages détectés : le suivi duo est ambigu.")
        framing = plan_from_observations(samples, duo=True)
        document = Project(document).with_framing("cut", framing).to_document()
    decision = {
        "kind": "campaign_clip",
        "selection": str(path),
        "plan_sha256": selection_sha,
        "index": index,
        "approved_bounds": list(plan.approved_bounds),
        "prepared_bounds": [plan.start, plan.end],
        "effective_bounds": [start, end],
        "transcript": transcript,
        "render_library_sha256": plan.render_library_sha256,
        "options": {key: opts[key] for key in (
            "mode", "framing_focus", "duo_mode", "sub_template", "enable_subtitles", "loudnorm",
            "bleep", "bleep_sound", "money_sfx", "podcast_sfx", "intro", "intro_sound", "text_sfx",
            "encoder", "exposure", "sharpen",
        )},
        "source_caption_policy": plan.preparation.source_caption_policy,
        "project_subtitles": project_subtitles,
        "framing_interval": plan.edit_plan["intervals"][0] if plan.edit_plan else None,
        "title": title,
        "differences": differences,
        "fidelity": "draft" if differences else "decisions_only",
    }
    if project_duo:
        decision["project_framing"] = "duo"
        decision["alignment"] = duo_boundaries
    document["decisions"] = [decision]
    local = LocalProject(destination)
    saved = local.create(Project(document))
    return shorty3.result(local.path, saved.to_document(), "draft" if differences else "ready",
                         duration=duration, campaign_import=decision, limitations=differences,
                         next_action="Relire le projet importé. La parité du rendu reste à vérifier.")
