"""Detached, restartable local render jobs."""

import hashlib
import json
import os
import subprocess
import sys
from pathlib import Path

from tools import shorty3


def launch(job):
    command = [sys.executable, "-B", "-m", "tools.shorty3_jobs", "worker", str(job)]
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(
        subprocess, "DETACHED_PROCESS", 0
    )
    process = subprocess.Popen(
        command,
        cwd=str(Path(__file__).resolve().parent.parent),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        creationflags=flags,
        start_new_session=os.name != "nt",
    )
    _pid_file(job).write_text(str(process.pid), encoding="ascii")


def _pid_file(job):
    return Path(str(job) + ".pid")


def _lock(job):
    return shorty3.exclusive(str(job) + ".lock", "Tâche en cours de création")


def _stopped(job, data):
    """Tell whether an unfinished job has no process left to finish it."""
    if data["state"] == "running":
        return bool(data.get("pid")) and not alive(data["pid"])
    if data["state"] != "queued":
        return False
    try:
        return not alive(int(_pid_file(job).read_text(encoding="ascii")))
    except (OSError, ValueError):
        pass
    try:
        _lock(job).release()
    except ValueError:
        return False  # Another process is launching it.
    return not _pid_file(job).exists()


def start(project, output, preview=False, start=None, duration=None):
    path = Path(project).resolve()
    obj = shorty3.load(path)
    if (start is None) != (duration is None):
        raise ValueError("--start et --duration doivent être fournis ensemble")
    selected = shorty3.window(obj, start, duration) if start is not None else obj
    errors, _ = shorty3.validate(selected, path)
    if errors:
        raise ValueError("; ".join(errors))
    spec = {
        "project": str(path),
        "revision": obj.get("revision", 0),
        "data": selected,
        "output": str(Path(output).resolve()),
        "preview": preview,
    }
    identity = hashlib.sha256(
        json.dumps(spec, sort_keys=True, ensure_ascii=False).encode()
    ).hexdigest()[:20]
    directory = path.parent / ".shorty3-jobs"
    directory.mkdir(exist_ok=True)
    job = directory / (identity + ".json")
    lock = _lock(job)
    try:
        if not job.exists():
            if Path(spec["output"]).exists():
                raise FileExistsError(spec["output"])
            shorty3.save(
                job,
                {
                    "contract": shorty3.CONTRACT,
                    "job": str(job),
                    "project": str(path),
                    "revision": spec["revision"],
                    "state": "queued",
                    "outputs": [],
                    "next_action": None,
                    "spec": spec,
                },
            )
            launch(job)
            return control("status", str(job))
    finally:
        lock.release()
    return control("status", str(job))


def alive(pid):
    if os.name == "nt":
        import ctypes

        handle = ctypes.windll.kernel32.OpenProcess(4096, False, pid)
        if not handle:
            return False
        code = ctypes.c_ulong()
        try:
            return (
                bool(
                    ctypes.windll.kernel32.GetExitCodeProcess(
                        handle, ctypes.byref(code)
                    )
                )
                and code.value == 259
            )
        finally:
            ctypes.windll.kernel32.CloseHandle(handle)
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def control(action, filename):
    job = Path(filename).resolve()
    data = shorty3.load(job)
    if _stopped(job, data):
        latest = shorty3.load(job)
        if latest["state"] != data["state"]:  # It moved on while being checked.
            return control(action, filename)
        data["state"] = "interrupted"
        data["error"] = "Processus arrêté ; vérifier le fichier partiel avant reprise."
        shorty3.save(job, data)
    if action == "cancel":
        if data["state"] in ("queued", "running"):
            Path(str(job) + ".cancel").touch()
    elif action == "resume":
        if data["state"] not in ("failed", "cancelled", "interrupted"):
            raise ValueError("La tâche doit être interrompue ou en échec")
        output = Path(data["spec"]["output"])
        partial = output.with_name(output.stem + ".partial" + output.suffix)
        if output.exists():
            raise FileExistsError("Export existant")
        if partial.exists():
            raise FileExistsError(
                "Fichier partiel présent : vérifier son processus avant de le retirer"
            )
        Path(str(job) + ".cancel").unlink(missing_ok=True)
        lock = _lock(job)
        try:
            _pid_file(job).unlink(missing_ok=True)
            data["state"] = "queued"
            data.pop("error", None)
            shorty3.save(job, data)
            launch(job)
        finally:
            lock.release()
    return {k: v for k, v in data.items() if k != "spec"}


def worker(filename):
    job = Path(filename)
    data = shorty3.load(job)
    cancel = Path(str(job) + ".cancel")
    try:
        if cancel.exists():
            raise RuntimeError("Rendu annulé")
        data["state"] = "running"
        data["pid"] = os.getpid()
        shorty3.save(job, data)
        spec = data["spec"]
        output = shorty3.render(
            spec["data"], spec["project"], spec["output"], spec["preview"], cancel
        )
        data["state"] = "completed"
        data["outputs"] = [output]
    except Exception as exc:  # noqa: BLE001 - persist unexpected worker failures for the supervising client
        data["state"] = "cancelled" if cancel.exists() else "failed"
        data["error"] = str(exc)
    shorty3.save(job, data)


if __name__ == "__main__" and len(sys.argv) == 3 and (sys.argv[1] == "worker"):
    worker(sys.argv[2])
