"""Local v1 adapter shared by Python, CLI and MCP."""
import os
import tempfile
from pathlib import Path

from tools import shorty3
from tools.engine.clipping import ExportSettings, MediaAsset
from tools.engine.project import Project, edit_title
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

    def update_title(self, target, *, revision, text=None, duration=None) -> Project:
        """Apply a title edit as one revision when the document changes."""
        document = self.load()
        project = Project(document)
        if type(revision) is not int or revision != project.revision:
            raise ValueError("REVISION_CONFLICT")
        updated = project.update_title(target, text=text, duration=duration)
        candidate = updated.to_document()
        if candidate == document:
            return updated
        return Project(self.commit(candidate, revision, f"Title {target}"))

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
