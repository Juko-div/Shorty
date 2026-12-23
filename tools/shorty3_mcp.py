"""MCP stdio adapter for the Shorty project CLI; stdout is JSON-RPC only."""

import contextlib
import io
import json
import sys

from tools import shorty3
from tools.engine.project_edits import ACTIONS as EDIT_ACTIONS, EDITS_SCHEMA, validate_fields

ACTIONS = {
    "inspect": ["project", "start", "duration"],
    "set-text": ["project", "target", "text", "revision"],
    "edit": ["project", "revision", "edits"],
    "story": ["script", "project"],
    "capabilities": [],
    "effects": [],
    "sounds": [],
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
    "bleep": ["project", "start", "duration"],
}


HELP = {
    "inspect": "List up to 12 items and locators in a window up to 30 seconds. Page via offset.",
    "set-text": "Change one title at a specific revision. Use dry_run for an impact preview.",
    "edit": "Apply an ordered list of corrections as one revision. dry_run simulates without writing.",
    "story": "Build a new French vertical project from a storyboard JSON file with scenes (title, voiceover, optional image and usage). voice can be kokoro, sapi or none.",
    "capabilities": "Discover the local Shorty project contract and available actions.",
    "effects": "List the effects of a clip montage with their settings, permitted values and defaults, and how to anchor "
               "a time to a word. Optional name limits the answer to one effect.",
    "sounds": "List the sounds that the effect audio.sfx can play on a word: name, use, duration, and seconds heard before "
              "the word. Optional search looks in names and uses, such as bell or punchline.",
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
    "bleep": "Audit supplied transcript words overlapping a project window of up to 30 seconds. "
             "Returns project times and up to 20 detections per page. Optional lang: fr, en or es. "
             "Does not certify or censor audio.",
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


def _shared_edit_tool(name, description, method, **fixed):
    _, required, optional = EDIT_ACTIONS[name]
    return _project_tool(description, method, required=required, optional=optional, **fixed)


PROJECT_EDIT_TOOLS = {
    "update-title": _shared_edit_tool(
        "update-title", "Change a title's text, duration in seconds, or both at the supplied revision.",
        "update_title",
    ),
    "subtitles-list": _project_tool(
        "Read one page of project-time subtitle cues and the track's resolved style.",
        "list_subtitles", edit=False, optional={"offset": "integer", "limit": "integer"},
    ),
    "subtitles-generate": _project_tool(
        "Generate a subtitle track from existing project words, preserving a track already present.",
        "generate_subtitles",
    ),
    "subtitles-edit": _shared_edit_tool(
        "subtitles-edit", "Correct one subtitle by ID. Start and end are project seconds, with an exclusive end.",
        "update_subtitle",
    ),
    "subtitles-style": _shared_edit_tool(
        "subtitles-style", "Set supplied track style fields. Positions: top, center, bottom. "
        "Animations: none, fade, pop. Presets: simple, bold. Colors use #RRGGBB.",
        "style_subtitles",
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
    fields = {key: spec["type"] for key, spec in schema["properties"].items()}
    validate_fields(args, schema["required"], fields)
    if name == "update-title" and args.keys().isdisjoint({"text", "duration"}):
        raise ValueError("Specify at least one title field")
    local = LocalProject(args["project"])
    params = {key: value for key, value in args.items() if key != "project"}
    updated = getattr(local, method)(**params, **fixed)
    if method == "list_subtitles":
        return updated
    return shorty3.result(local.path, {"revision": updated.revision})


def _effects(args):
    from tools.commands.system import effects_catalogue
    from tools.engine.errors import EngineError

    try:
        validate_fields(args, [], {"name": "string"})
        data, failed = effects_catalogue(args.get("name")), False
    except (EngineError, ValueError) as error:
        data, failed = {"error": error.to_dict() if isinstance(error, EngineError) else str(error)}, True
    return _reply(data, failed)


def _sounds(args):
    from tools.commands.system import sounds_catalogue

    try:
        validate_fields(args, [], {"search": "string"})
        return _reply(sounds_catalogue(args.get("search")), False)
    except ValueError as error:
        return _reply({"error": str(error)}, True)


def _reply(data, failed):
    return {"content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}], "isError": failed}


def _clip_tool(description, required, optional):
    from tools.engine.corrections import ACTIONS as CORRECTIONS

    kinds = {
        "clip": {"type": "string", "description": "Path of a rendered MP4, or of a version already corrected."},
        "start": {"type": "number", "minimum": 0, "description": "Start of an excerpt with sound, in seconds of the clip."},
        "duration": {"type": "number", "exclusiveMinimum": 0, "description": "Length of the excerpt in seconds."},
        "at": {"type": "array", "minItems": 1, "items": {"type": "number", "minimum": 0},
               "description": "Moments of the pictures, in seconds of the clip. Chosen from the corrections without it."},
        "edits": {"type": "array", "minItems": 1, "description": "Corrections, applied in order.", "items": {"oneOf": [{
            "type": "object", "description": text, "additionalProperties": False,
            "required": ["action", *(name for name in fields if not name.endswith("*"))],
            "properties": {"action": {"const": action}, **{
                name.rstrip("*"): {"type": _field_type(action, name), "description": what} for name, what in fields.items()}},
        } for action, (fields, text) in CORRECTIONS.items()]}},
    }
    return description, {"type": "object", "properties": {key: kinds[key] for key in (*required, *optional)},
                         "required": required, "additionalProperties": False}


def _field_type(action, name):
    if action == "move-cut":
        return "number"
    return "object" if name == "settings" or (action, name) == ("add-effect", "effect") else "string"


CLIP_TOOLS = {
    "clip-show": _clip_tool(
        "Read the kept decisions of a rendered clip: title, effects with their settings, words with their ids and times "
        "in the source, and versions already corrected.", ["clip"], []),
    "clip-preview": _clip_tool(
        "See a clip, with or without corrections, before rendering: pictures where the corrections show, or an excerpt "
        "with sound when start or duration is given. Creates no version.", ["clip"], ["edits", "at", "start", "duration"]),
    "clip-edit": _clip_tool(
        "Correct a rendered clip without analysing it again. Renders a new version beside it and never changes the "
        "old one. Errors have a stable code.", ["clip", "edits"], []),
}


def _clip(name, args):
    from tools.commands import clip

    action = {"clip-show": clip.show, "clip-preview": clip.preview, "clip-edit": clip.edit}[name]
    schema = CLIP_TOOLS[name][1]

    def run():
        from tools.engine.errors import EngineError

        try:
            fields = {key: kind["type"] for key, kind in schema["properties"].items() if kind["type"] != "array"}
            scalars = {key: value for key, value in args.items() if key in fields or key not in schema["properties"]}
            validate_fields(scalars, [key for key in schema["required"] if key != "edits"], fields)
            if "edits" in schema["required"] and "edits" not in args:
                raise ValueError("Missing arguments: edits")
        except ValueError as error:
            raise EngineError("invalid_edit", str(error), allowed=list(schema["properties"])) from None
        return action(**args)

    return _reply(*clip.answer(run))


def tools_list():
    result = []
    for name, required in ACTIONS.items():
        optional = (
            ["offset"] if name == "inspect" else
            ["offset", "limit", "lang"] if name == "bleep" else
            ["name"] if name == "effects" else
            ["search"] if name == "sounds" else
            ["dry_run"] if name in ("set-text", "edit") else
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
            key: EDITS_SCHEMA if key == "edits" else {
                "type": "integer"
                if key in ("offset", "limit", "revision", "version", "width", "height", "fps")
                else "number"
                if key in ("start", "duration")
                else "boolean"
                if key in ("preview", "dry_run")
                else "string"
            }
            for key in set(required + optional)
        }
        if name == "bleep":
            props["lang"]["enum"] = ["fr", "en", "es"]
            props["start"]["minimum"] = 0
            props["duration"].update(exclusiveMinimum=0, maximum=30)
            props["offset"]["minimum"] = 0
            props["limit"].update(minimum=1, maximum=20)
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
        for name, (description, schema) in (*CLIP_TOOLS.items(), *((key, tool[:2]) for key, tool in PROJECT_EDIT_TOOLS.items()))
    )
    return result


def call(name, args):
    if name in CLIP_TOOLS:
        return _clip(name, args)
    if name not in ACTIONS and name not in PROJECT_EDIT_TOOLS:
        raise ValueError("Unknown tool")
    if name == "effects":
        return _effects(args)
    if name == "sounds":
        return _sounds(args)
    if name in ("inspect", "set-text", "edit", "bleep") or name in PROJECT_EDIT_TOOLS:
        try:
            if name in PROJECT_EDIT_TOOLS:
                data = _edit_project(name, args)
            else:
                from tools.shorty_sdk import dispatch

                if name == "edit" and (
                    not isinstance(args, dict) or type(args.get("project")) is not str
                ):
                    raise ValueError("project must be a string")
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
