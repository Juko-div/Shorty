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
