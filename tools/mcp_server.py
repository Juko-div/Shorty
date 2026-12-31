"""MCP stdio server: read, preview and correct clips. Stdout is JSON-RPC only."""

import json
import sys
from math import isfinite

SCALAR_TYPES = {"string": (str,), "integer": (int,), "number": (int, float)}


def validate_fields(params, required, fields):
    missing = set(required) - params.keys()
    if missing:
        raise ValueError("Missing arguments: " + ", ".join(sorted(missing)))
    unknown = params.keys() - fields.keys()
    if unknown:
        raise ValueError("Unknown arguments: " + ", ".join(sorted(unknown)))
    for key, value in params.items():
        kind = fields[key]
        if type(value) not in SCALAR_TYPES[kind]:
            raise ValueError(f"{key} must be of type {kind}")
        if isinstance(value, float) and not isfinite(value):
            raise ValueError(f"{key} must be finite")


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
        "source": {"type": "boolean", "description": "Put the source beside each picture, with the frame drawn on it, the faces, and marks from "
                   "0 to 1. Done without asking when a reframe is among the corrections."},
        "edits": {"type": "array", "minItems": 1, "description": "Corrections, applied in order.", "items": {"oneOf": [{
            "type": "object", "description": text, "additionalProperties": False,
            "required": ["action", *(name for name in fields if not name.endswith("*"))],
            "properties": {"action": {"const": action}, **{
                name.rstrip("*"): {**_field_type(action, name), "description": what} for name, what in fields.items()}},
        } for action, (fields, text) in CORRECTIONS.items()]}},
    }
    return description, {"type": "object", "properties": {key: kinds[key] for key in (*required, *optional)},
                         "required": required, "additionalProperties": False}


def _field_type(action, name):
    if action == "reframe":
        name = name.rstrip("*")
        if name == "shot":
            return {"type": "integer"}
        if name in ("start", "end"):
            return {"type": ["number", "object"]}
        if name in ("top", "bottom"):
            return {"type": "array", "items": {"type": "integer"}, "minItems": 4, "maxItems": 4}
        return {"type": "string"} if name in ("frame", "shape") else {"type": "number"}
    if action == "move-cut":
        return {"type": "number"}
    return {"type": "object" if name == "settings" or (action, name) == ("add-effect", "effect") else "string"}


CLIP_TOOLS = {
    "clip-show": _clip_tool(
        "Read the kept decisions of a rendered clip: title, effects with their settings, words with their ids and times "
        "in the source, and versions already corrected.", ["clip"], []),
    "clip-preview": _clip_tool(
        "See a clip, with or without corrections, before rendering: pictures where the corrections show, or an excerpt "
        "with sound when start or duration is given. Creates no version.", ["clip"], ["edits", "at", "start", "duration", "source"]),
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


CATALOGUES = {
    "effects": (_effects, "name", "List the effects of a clip montage with their settings, permitted values and defaults, and how to "
                "anchor a time to a word. Optional name limits the answer to one effect."),
    "sounds": (_sounds, "search", "List the sounds that the effect audio.sfx can play on a word: name, use, duration, and seconds "
               "heard before the word. Optional search looks in names and uses, such as bell or punchline."),
}


def tools_list():
    lists = [{"name": name, "description": text, "inputSchema": {
        "type": "object", "properties": {field: {"type": "string"}}, "required": [], "additionalProperties": False,
    }} for name, (_, field, text) in CATALOGUES.items()]
    return lists + [{"name": name, "description": text, "inputSchema": schema} for name, (text, schema) in CLIP_TOOLS.items()]


def call(name, args):
    if name in CATALOGUES:
        return CATALOGUES[name][0](args)
    if name in CLIP_TOOLS:
        return _clip(name, args)
    raise ValueError("Unknown tool")


def handle(msg):
    method = msg.get("method")
    params = msg.get("params", {})
    if method == "initialize":
        return {
            "protocolVersion": "2024-11-05",
            "capabilities": {"tools": {}},
            "serverInfo": {"name": "shorty", "version": "2.0"},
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
