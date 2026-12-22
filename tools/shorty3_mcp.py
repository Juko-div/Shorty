"""MCP stdio adapter for the Shorty project CLI; stdout is JSON-RPC only."""

import contextlib
import io
import json
import math
import sys

from tools import shorty3

ACTIONS = {
    "inspect": ["project", "start", "duration"],
    "set-text": ["project", "target", "text", "revision"],
    "story": ["script", "project"],
    "capabilities": [],
    "create": ["project"],
    "open": ["project"],
    "validate": ["project"],
    "words": ["project"],
    "history": ["project"],
    "render": ["project", "output"],
    "preview": ["project", "output"],
    "apply": ["project", "plan", "revision"],
    "restore": ["project", "version", "revision"],
    "start": ["project", "output"],
    "status": ["job"],
    "cancel": ["job"],
    "resume": ["job"],
    "review": ["project", "start", "duration"],
}


HELP = {
    "inspect": "List up to 12 items and locators in a window up to 30 seconds. Page via offset.",
    "set-text": "Change one title at a specific revision. Use dry_run for an impact preview.",
    "story": "Build a new French vertical project from a storyboard JSON file with scenes (title, voiceover, optional image and usage). voice can be kokoro, sapi or none.",
    "capabilities": "Discover the local Shorty project contract and available actions.",
    "create": "Create an empty project JSON at a new path. Dimensions are even pixels.",
    "open": "Read a full editable project and its current revision. Prefer review for a small excerpt.",
    "validate": "Check schema, sources, intervals, stream availability and brief duration locally.",
    "words": "Return all supplied word timings remapped onto the edited timeline in seconds.",
    "history": "List earlier project revisions available for restoration.",
    "render": "Export an MP4 to a new path. Use start for long jobs. Optional start and duration are in seconds.",
    "preview": "Make a lightweight MP4. Supply both start and duration in seconds for a window.",
    "apply": "Apply an edited JSON plan file against the current revision and retain the previous version.",
    "restore": "Restore a saved version as a new revision. revision must match the current project.",
    "start": "Queue a local render and return a persistent job path. Optional start and duration are seconds.",
    "status": "Read the state and outputs at a previously returned job path.",
    "cancel": "Request cancellation of a queued or running render by job path.",
    "resume": "Restart an interrupted, cancelled or failed rendering job from its saved spec.",
    "review": "Inspect up to 30 seconds locally. mode is preview, frame, audio or words. Returns only a path or timed words.",
}


def _project_tool(description, method, *, required=None, optional=None, edit=True, **fixed):
    required_fields = {"project": "string"}
    if edit:
        required_fields["revision"] = "integer"
    required_fields.update(required or {})
    fields = required_fields | (optional or {})
    schema = {
        "type": "object",
        "properties": {key: {"type": kind} for key, kind in fields.items()},
        "required": list(required_fields),
        "additionalProperties": False,
    }
    return description, schema, method, fixed


PROJECT_EDIT_TOOLS = {
    "update-title": _project_tool(
        "Change a title's text, duration in seconds, or both at the supplied revision.",
        "update_title", required={"target": "string"},
        optional={"text": "string", "duration": "number"},
    ),
    "subtitles-list": _project_tool(
        "Read one page of project-time subtitle cues and the track's resolved style.",
        "list_subtitles", edit=False, optional={"offset": "integer", "limit": "integer"},
    ),
    "subtitles-generate": _project_tool(
        "Generate a subtitle track from existing project words, preserving a track already present.",
        "generate_subtitles",
    ),
    "subtitles-edit": _project_tool(
        "Correct one subtitle by ID. Start and end are project seconds, with an exclusive end.",
        "update_subtitle", required={"target": "string"},
        optional={"text": "string", "start": "number", "end": "number"},
    ),
    "subtitles-style": _project_tool(
        "Set supplied track style fields. Positions: top, center, bottom. "
        "Animations: none, fade, pop. Presets: simple, bold. Colors use #RRGGBB.",
        "style_subtitles",
        optional={
            "font": "string", "size": "integer", "color": "string", "outline_color": "string",
            "outline": "integer", "position": "string", "animation": "string", "preset": "string",
        },
    ),
    "subtitles-hide": _project_tool(
        "Hide all subtitles while keeping their text, timings and style.",
        "set_subtitles_enabled", enabled=False,
    ),
    "subtitles-show": _project_tool(
        "Show the project's saved subtitles again.",
        "set_subtitles_enabled", enabled=True,
    ),
    "subtitles-restore": _project_tool(
        "Restore only the subtitle track from a saved revision.",
        "restore_subtitles", required={"version": "integer"},
    ),
}


def _edit_project(name, args):
    from tools.shorty_sdk import LocalProject

    _, schema, method, fixed = PROJECT_EDIT_TOOLS[name]
    if not isinstance(args, dict):
        raise ValueError("Expected an arguments object")
    required = set(schema["required"])
    missing = required - args.keys()
    if missing:
        raise ValueError("Missing arguments: " + ", ".join(sorted(missing)))
    properties = schema["properties"]
    unknown = args.keys() - properties.keys()
    if unknown:
        raise ValueError("Unknown arguments: " + ", ".join(sorted(unknown)))
    types = {"string": (str,), "integer": (int,), "number": (int, float)}
    for key, value in args.items():
        kind = properties[key]["type"]
        if type(value) not in types[kind]:
            raise ValueError(f"{key} must be of type {kind}")
        if type(value) is float and not math.isfinite(value):
            raise ValueError(f"{key} must be finite")
    if name == "update-title" and args.keys().isdisjoint({"text", "duration"}):
        raise ValueError("Specify at least one title field")
    local = LocalProject(args["project"])
    params = {key: value for key, value in args.items() if key != "project"}
    updated = getattr(local, method)(**params, **fixed)
    if method == "list_subtitles":
        return updated
    return shorty3.result(local.path, {"revision": updated.revision})


def tools_list():
    result = []
    for name, required in ACTIONS.items():
        optional = (
            ["offset"] if name == "inspect" else
            ["dry_run"] if name == "set-text" else
            ["mode"]
            if name == "review"
            else ["width", "height", "fps"]
            if name == "create"
            else ["summary"]
            if name == "apply"
            else ["start", "duration", "preview"]
            if name in ("render", "preview", "start")
            else []
        )
        props = {
            key: {
                "type": "integer"
                if key in ("offset", "revision", "version", "width", "height", "fps")
                else "number"
                if key in ("start", "duration")
                else "boolean"
                if key in ("preview", "dry_run")
                else "string"
            }
            for key in set(required + optional)
        }
        result.append(
            {
                "name": name,
                "description": HELP[name],
                "inputSchema": {
                    "type": "object",
                    "properties": props,
                    "required": required,
                    "additionalProperties": False,
                },
            }
        )
    result.extend(
        {"name": name, "description": description, "inputSchema": schema}
        for name, (description, schema, _, _) in PROJECT_EDIT_TOOLS.items()
    )
    return result


def call(name, args):
    if name not in ACTIONS and name not in PROJECT_EDIT_TOOLS:
        raise ValueError("Unknown tool")
    if name in ("inspect", "set-text") or name in PROJECT_EDIT_TOOLS:
        try:
            if name in PROJECT_EDIT_TOOLS:
                data = _edit_project(name, args)
            else:
                from tools.shorty_sdk import dispatch

                data = dispatch(name, **args)
            failed = False
        except (ValueError, KeyError, OSError, TypeError) as exc:
            data = {"contract": shorty3.CONTRACT, "state": "failed", "error": str(exc)}
            failed = True
        return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                "isError": failed}
    required = ACTIONS[name]
    argv = [name] + [
        str(args[k])
        for k in required
        if k not in ("output", "revision", "start", "duration")
    ]
    for key in (
        "output",
        "revision",
        "summary",
        "width",
        "height",
        "fps",
        "start",
        "duration",
        "mode",
    ):
        if key in args:
            argv += ["--" + key, str(args[key])]
    if args.get("preview") and name in ("render", "preview", "start"):
        argv.append("--preview")
    output = io.StringIO()
    try:
        with (
            contextlib.redirect_stdout(output),
            contextlib.redirect_stderr(io.StringIO()),
        ):
            if name == "story":
                from tools.shorty3_story import main as story_main

                code = story_main(argv[1:])
            else:
                code = shorty3.main(argv)
    except SystemExit as exc:
        return {
            "content": [{"type": "text", "text": f"Arguments invalides: {exc}"}],
            "isError": True,
        }
    data = json.loads(output.getvalue())
    return {
        "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
        "isError": code != 0,
    }


def handle(msg):
    method = msg.get("method")
    params = msg.get("params", {})
    if method == "initialize":
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "shorty3", "version": "1.0"},
        }
    if method == "ping":
        return {}
    if method == "tools/list":
        return {"tools": tools_list()}
    if method == "tools/call":
        return call(params.get("name"), params.get("arguments", {}))
    raise ValueError("Method not found")


def main():
    for stream in (sys.stdin, sys.stdout):
        if hasattr(stream, "reconfigure"):
            stream.reconfigure(encoding="utf-8")
    for line in sys.stdin:
        try:
            msg = json.loads(line)
            if "id" not in msg:
                continue
            try:
                reply = {"jsonrpc": "2.0", "id": msg["id"], "result": handle(msg)}
            except (
                ValueError,
                KeyError,
                TypeError,
                AttributeError,
                OSError,
                RuntimeError,
                OverflowError,
            ) as exc:
                reply = {
                    "jsonrpc": "2.0",
                    "id": msg["id"],
                    "error": {"code": -32603, "message": str(exc)},
                }
        except (ValueError, KeyError, TypeError, AttributeError):
            reply = {
                "jsonrpc": "2.0",
                "id": None,
                "error": {"code": -32700, "message": "Parse error"},
            }
        print(json.dumps(reply, ensure_ascii=False), flush=True)


if __name__ == "__main__":
    main()
