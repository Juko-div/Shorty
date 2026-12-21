"""Local v1 adapter shared by Python, CLI and MCP."""
from pathlib import Path

from tools import shorty3
from tools.engine.project import Project, edit_title
from tools.shorty3_review import review


class LocalProject:
    def __init__(self, project):
        self.path = Path(project).resolve()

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

    def preview(self, start, duration):
        return review(self.path, start, duration)

    def export(self, destination):
        return shorty3.render(self.load(), self.path, destination)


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
    from tools.engine.clipping import MediaAsset
    from tools.ffmpeg import get_video_metadata
    from tools.manifest import get_cached_file_digest
    import os
    import tempfile

    path, dest = Path(plan).resolve(), Path(project).resolve()
    if dest.suffix.lower() != ".json" or dest.exists():
        raise ValueError("New JSON destination required")
    raw = shorty3.load(path)
    video = Path(raw.get("source_path") or raw["video_path"]).resolve()
    clips, transcript = load_curated_plan(path, str(video))
    if type(index) is not int or not 1 <= index <= len(clips):
        raise ValueError("Clip index out of range")
    selected = clips[index - 1]
    if "duo_revision" in selected or selected.get("edit_plan") or selected.get("_editorial_plan") or selected.get("mode"):
        raise ValueError("Explicit montage or framing requires the campaign renderer")
    asset = MediaAsset(str(video), get_cached_file_digest(video), get_video_metadata(video)["has_audio"])
    cut = asset.extract(selected["start"], selected["end"])
    data = cut.project(words=load_all_words(transcript))
    data["decisions"] = [{"kind": "selection_only", "index": index,
                          "plan_sha256": shorty3.sha256(path),
                          "hook_title": selected.get("hook_title")}]
    errors, duration = shorty3.validate(data, dest)
    if errors:
        raise ValueError("; ".join(errors))
    dest.parent.mkdir(parents=True, exist_ok=True)
    # Atomic create without replacing an existing project, even under contention.
    with tempfile.TemporaryDirectory(dir=dest.parent) as work:
        temp = Path(work) / "cut.json"
        shorty3.save(temp, data)
        os.link(temp, dest)
    return shorty3.result(dest, data, "rough_cut", duration=duration,
                          next_action="Review selection. Campaign styling and QA still required.")
