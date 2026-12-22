"""Local v1 adapter shared by Python, CLI and MCP."""
import os
import tempfile
from fractions import Fraction
from math import isfinite
from pathlib import Path

from tools import shorty3
from tools.engine.clipping import ExportSettings, MediaAsset
from tools.engine.project import Project, edit_title
from tools.engine.subtitles import subtitle_track
from tools.shorty3_review import review


def _create_document(path, document):
    if path.suffix.lower() != ".json":
        raise ValueError("New JSON destination required")
    if path.exists() or path.is_symlink():
        raise FileExistsError(str(path))
    history = path.parent / (path.stem + ".history")
    if any(history.glob("*.json")):
        raise FileExistsError(f"Project history already exists: {history}")
    errors, duration = shorty3.validate(document, path)
    if errors:
        raise ValueError("; ".join(errors))
    path.parent.mkdir(parents=True, exist_ok=True)
    # Publish the complete JSON without replacing an existing file.
    with tempfile.TemporaryDirectory(dir=path.parent) as work:
        temp = Path(work) / path.name
        shorty3.save(temp, document)
        os.link(temp, path)
    return duration


class LocalProject:
    def __init__(self, project):
        path = Path(project)
        self.path = path.parent.resolve() / path.name

    @staticmethod
    def from_source(source, start, end, *, output=ExportSettings(), words=()) -> Project:
        """Build a rough cut from a local video and optional source-time words."""
        from tools.ffmpeg import get_video_metadata
        from tools.manifest import get_cached_file_digest

        video = Path(source).resolve()
        if not video.is_file():
            raise FileNotFoundError(str(video))
        metadata = get_video_metadata(video)
        asset = MediaAsset(str(video), get_cached_file_digest(video), metadata["has_audio"])
        return Project.from_clip(asset.extract(start, end), output=output, words=words)

    def create(self, project: Project) -> Project:
        """Validate and save a project at a new JSON path."""
        document = project.to_document()
        _create_document(self.path, document)
        return Project(document)

    def open(self) -> Project:
        """Read the current revision without rewriting it or probing media."""
        return Project(self.load())

    def load(self):
        return shorty3.load(self.path)

    def commit(self, candidate, expected, summary):
        return shorty3.apply(self.path, candidate, expected, summary)

    def inspect(self, start, duration, offset=0):
        obj = self.load()
        clips, more = Project(obj).inspect(start, duration, offset)
        return shorty3.result(
            self.path, obj,
            items=[dict(target=c.target, kind=c.kind, start=float(c.span.start),
                        end=float(c.span.end), text=c.text) for c in clips],
            next_offset=offset + len(clips) if more else None,
        )

    def set_text(self, target, text, revision, dry_run=False):
        doc, diff = edit_title(self, target, text, revision, dry_run=dry_run)
        return shorty3.result(self.path, doc, "planned" if dry_run else "ready", diff=diff)

    def edit(self, edits, *, revision, dry_run=False):
        """Apply ordered corrections as one revision, or simulate without writing."""
        from tools.engine.project_edits import apply_edits, visual_diff

        if type(dry_run) is not bool:
            raise ValueError("dry_run must be a boolean")
        project = self._at_revision(revision)
        candidate = apply_edits(project, edits)
        before, after = project.to_document(), candidate.to_document()
        if dry_run:
            from tools.engine.validation import validate_document

            validation = validate_document(after)
            if validation.errors:
                raise ValueError("; ".join(validation.errors))
        diff = visual_diff(before, after)
        if diff["changed"] and not dry_run:
            candidate = self._commit_edit(project, candidate, f"Corrections groupées ({len(edits)})")
        return shorty3.result(
            self.path, {"revision": candidate.revision},
            "planned" if dry_run else "ready", changed=diff["changed"], edit_count=len(edits),
            diff=diff,
        )

    def update_title(self, target, *, revision, text=None, duration=None) -> Project:
        """Apply a title edit as one revision when the document changes."""
        project = self._at_revision(revision)
        updated = project.update_title(target, text=text, duration=duration)
        return self._commit_edit(project, updated, f"Title {target}")

    def _at_revision(self, revision):
        project = self.open()
        if type(revision) is not int or revision < 0 or revision != project.revision:
            raise ValueError("REVISION_CONFLICT")
        return project

    def _commit_edit(self, project, updated, summary):
        candidate = updated.to_document()
        if candidate == project.to_document():
            return updated
        return Project(self.commit(candidate, project.revision, summary))

    def list_subtitles(self, *, offset=0, limit=20):
        """Read a page of stored cues, including when the track is hidden."""
        if (
            type(offset) is not int or offset < 0
            or type(limit) is not int or not 1 <= limit <= 100
        ):
            raise ValueError("Invalid subtitle offset or limit")
        document = self.open().to_document()
        track = subtitle_track(document)
        items = [] if track is None else track["items"]
        page = [
            dict(id=item["id"], text=item["text"], start=item["start"],
                 end=item["start"] + item["duration"])
            for item in items[offset:offset + limit]
        ]
        return shorty3.result(
            self.path, document, items=page, style=None if track is None else track["style"],
            next_offset=offset + len(page) if offset + len(page) < len(items) else None,
        )

    def generate_subtitles(self, *, revision) -> Project:
        """Generate an initial track from the words already present in the project."""
        project = self._at_revision(revision)
        return self._commit_edit(project, project.with_subtitles(), "Génération des sous-titres")

    def replace_subtitles(self, cues, *, revision) -> Project:
        """Replace the cues with explicit project-time intervals."""
        project = self._at_revision(revision)
        if not isinstance(cues, list):
            raise ValueError("Subtitle cue list required")
        return self._commit_edit(project, project.with_subtitles(cues), "Remplacement des sous-titres")

    def update_subtitle(self, target, *, revision, text=None, start=None, end=None) -> Project:
        """Edit a single cue by its stable ID."""
        project = self._at_revision(revision)
        if text is None and start is None and end is None:
            raise ValueError("Specify at least one subtitle field")
        updated = project.update_subtitle(target, text=text, start=start, end=end)
        return self._commit_edit(project, updated, f"Sous-titre {target}")

    def style_subtitles(self, *, revision, **changes) -> Project:
        """Edit only the supplied style fields."""
        project = self._at_revision(revision)
        if not changes:
            raise ValueError("Specify at least one subtitle style field")
        return self._commit_edit(project, project.style_subtitles(**changes), "Style des sous-titres")

    def set_subtitles_enabled(self, enabled, *, revision) -> Project:
        """Toggle visibility while keeping all cue text and timings."""
        return self.style_subtitles(revision=revision, enabled=enabled)

    def restore_subtitles(self, version, *, revision) -> Project:
        """Restore only the subtitle track, including a snapshot without one."""
        project = self._at_revision(revision)
        if type(version) is not int or not 0 <= version < revision:
            raise ValueError("Snapshot version must precede the base revision")
        path = self.path.resolve()
        history = path.parent / (path.stem + ".history")
        snapshot = Project(shorty3.load(history / f"{version:08d}.json")).to_document()
        restored = subtitle_track(snapshot)
        candidate = project.to_document()
        current = subtitle_track(candidate)
        tracks = candidate["tracks"]
        if current is None:
            if restored is not None:
                tracks.append(restored)
        elif restored is None:
            tracks.remove(current)
        else:
            tracks[tracks.index(current)] = restored
        return self._commit_edit(project, Project(candidate), f"Restauration des sous-titres {version}")

    def framing(self, target="cut"):
        from tools.engine.framing import video
        document = self.load()
        item = video(document, target)
        plan = item.get("framing")
        summary = None
        if plan:
            summary = {k: plan[k] for k in ("layouts", "overrides", "samples", "missed") if k in plan}
            summary["points"] = {k: len(v) for k, v in plan["tracks"].items()}
        return shorty3.result(self.path, document, target=target, framing=summary)

    def track_faces(self, target="cut", *, revision, duo=False, replace=False):
        from tools.engine.framing import video
        from tools.face_tracks import observe
        from tools.manifest import get_cached_file_digest
        project = self._at_revision(revision)
        doc = project.to_document()
        item = video(doc, target)
        if item.get("framing") and not replace:
            raise ValueError("Suivi existant. Utiliser --replace pour remplacer aussi les corrections.")
        if "_phase" in item or item.get("move"):
            raise ValueError("Suivi réservé à une coupe complète sans mouvement de calque")
        if duo and doc["output"]["width"] >= doc["output"]["height"]:
            raise ValueError("Le duo superposé requiert une sortie verticale")
        media = next(m for m in doc["media"] if m["id"] == item["media"])
        path = (self.path.resolve().parent / media["path"]).resolve()
        if media.get("sha256") and get_cached_file_digest(path) != media["sha256"]:
            raise ValueError("La source de la coupe a changé")
        plan = observe(path, float(item.get("source_start", 0)), float(item["duration"]), duo)
        return self._commit_edit(project, project.with_framing(target, plan), "Suivi des visages")

    def edit_framing(self, target="cut", *, revision, **changes):
        project = self._at_revision(revision)
        return self._commit_edit(project, project.edit_framing(target, **changes), "Cadrage local")

    def restore_framing(self, version, target="cut", *, revision):
        from tools.engine.framing import video
        project = self._at_revision(revision)
        if type(version) is not int or not 0 <= version < revision:
            raise ValueError("Révision historique invalide")
        path = self.path.resolve()
        old = shorty3.load(path.parent / (path.stem + ".history") / f"{version:08d}.json")
        def source(doc):
            item = video(doc, target)
            media = next(m for m in doc["media"] if m["id"] == item["media"])
            return media, item.get("source_start", 0), item["duration"]
        if source(old) != source(project.to_document()):
            raise ValueError("La vidéo ou la coupe a changé depuis cette révision")
        plan = video(old, target).get("framing")
        return self._commit_edit(project, project.with_framing(target, plan), "Restauration du cadrage")

    def restore(self, version, *, revision) -> Project:
        """Restore a project snapshot as a new revision."""
        if type(version) is not int or version < 0:
            raise ValueError("Invalid snapshot version")
        if type(revision) is not int or revision < 0:
            raise ValueError("Invalid base revision")
        if version >= revision:
            raise ValueError("Snapshot version must precede the base revision")
        path = self.path.resolve()
        history = path.parent / (path.stem + ".history")
        candidate = shorty3.load(history / f"{version:08d}.json")
        return Project(self.commit(candidate, revision, f"Restauration {version}"))

    def bleep(self, start, duration, *, offset=0, limit=20, lang=None):
        """Audit supplied transcript words in an absolute, half-open project window."""
        from tools.bleeper import find_profanities_in_words
        from tools.engine.timeline import visible, words_for_item

        if (type(start) not in (int, float) or type(duration) not in (int, float)
                or not 0 <= start or not 0 < duration <= 30):
            raise ValueError("Indiquer une plage positive de 30 secondes au maximum")
        try:
            end = float(Fraction(str(start)) + Fraction(str(duration)))
        except (OverflowError, ValueError):
            raise ValueError("Fenêtre d’audit invalide") from None
        if not isfinite(end) or end <= start:
            raise ValueError("Fenêtre d’audit invalide")
        if type(offset) is not int or offset < 0 or type(limit) is not int or not 1 <= limit <= 20:
            raise ValueError("Indiquer un offset positif ou nul et une limite de 1 à 20")
        if lang not in (None, "fr", "en", "es"):
            raise ValueError("Langue d’audit attendue : fr, en ou es")

        document = self.load()
        checked_words = []
        uncovered_items = []
        transcribed_ranges = set()
        for track in document["tracks"]:
            for item in track.get("items", []):
                if item["type"] not in ("video", "framed_video", "audio") or not visible(item, start, end):
                    continue
                word_count = len(checked_words)
                for word in words_for_item(item):
                    a, b = word["start"], word["end"]
                    text = word.get("word") or word.get("text")
                    # Source-to-project float arithmetic can move a boundary by a few ulps.
                    if min(b, end) - max(a, start) > 1e-9 and isinstance(text, str) and text.strip():
                        checked_words.append({"word": text, "start": a, "end": b})
                placement = (item.get("media"), float(item.get("source_start", 0)),
                             float(item.get("start", 0)), float(item["duration"]))
                if len(checked_words) == word_count:
                    uncovered_items.append(placement)
                elif placement[0] is not None:
                    transcribed_ranges.add(placement)
        media_without_words = sum(placement not in transcribed_ranges for placement in uncovered_items)
        checked_words.sort(key=lambda word: word["start"])
        detections = find_profanities_in_words(checked_words, lang=lang)
        occurrences = [
            {"word": hit["raw_word"], "start": hit["start"], "end": hit["end"]}
            for hit in detections[offset:offset + limit]
        ]
        coverage = "no_words" if not checked_words else ("partial" if media_without_words else "words_available")
        return shorty3.result(
            self.path, document, start=start, duration=duration, lang=lang,
            scope="transcript_words_only", coverage=coverage,
            word_count=len(checked_words), media_items_without_words=media_without_words,
            total_profanities=len(detections), occurrences=occurrences,
            next_offset=offset + len(occurrences) if offset + len(occurrences) < len(detections) else None,
            limitations="Seuls les mots de transcription fournis ont été vérifiés. Aucun son n’a été vérifié ou censuré.",
        )

    def preview(self, start, duration):
        return review(self.path, start, duration)

    def export(self, destination):
        document = self.load()
        path = self.path.resolve()
        destination = Path(destination)
        dest = destination.parent.resolve() / destination.name
        media_paths = {
            (path.parent / media["path"]).resolve() for media in document.get("media", [])
        }
        resolved = dest.resolve()
        if resolved == path or resolved in media_paths:
            raise ValueError("Export destination is the project or a source media file")
        if dest.exists() or dest.is_symlink():
            raise FileExistsError(str(dest))
        return shorty3.render(document, path, dest)


def dispatch(action, project, **params):
    local = LocalProject(project)
    if action == "inspect":
        return local.inspect(**params)
    if action == "set-text":
        return local.set_text(**params)
    if action == "edit":
        return local.edit(**params)
    if action == "bleep":
        return local.bleep(**params)
    raise ValueError("Unknown operation")


def import_selection(plan, index, project):
    """Import approved bounds and words only. Never register as a campaign export."""
    from tools.boundary import load_all_words
    from tools.curation import load_curated_plan

    path = Path(plan).resolve()
    dest = LocalProject(project).path
    if dest.suffix.lower() != ".json" or dest.exists() or dest.is_symlink():
        raise ValueError("New JSON destination required")
    raw = shorty3.load(path)
    video = Path(raw.get("source_path") or raw["video_path"]).resolve()
    clips, transcript = load_curated_plan(path, str(video))
    if type(index) is not int or not 1 <= index <= len(clips):
        raise ValueError("Clip index out of range")
    selected = clips[index - 1]
    if "duo_revision" in selected or selected.get("edit_plan") or selected.get("_editorial_plan") or selected.get("mode"):
        raise ValueError("Explicit montage or framing requires the campaign renderer")
    rough_cut = LocalProject.from_source(
        video, selected["start"], selected["end"], words=load_all_words(transcript)
    )
    data = rough_cut.to_document()
    data["decisions"] = [{"kind": "selection_only", "index": index,
                          "plan_sha256": shorty3.sha256(path),
                          "hook_title": selected.get("hook_title")}]
    duration = _create_document(dest, data)
    return shorty3.result(dest, data, "rough_cut", duration=duration,
                          next_action="Review selection. Campaign styling and QA still required.")
