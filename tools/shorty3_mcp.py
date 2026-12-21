"""MCP stdio adapter for the Shorty project CLI; stdout is JSON-RPC only."""

import contextlib
import io
import json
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
    return result


def call(name, args):
    if name not in ACTIONS:
        raise ValueError("Unknown tool")
    if name in ("inspect", "set-text"):
        from tools.shorty_sdk import dispatch

        try:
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
