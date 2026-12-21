"""Content-addressed raw measurements. Policy and approval are never cached."""
import hashlib
import json
import os
from pathlib import Path
from tempfile import NamedTemporaryFile

from tools.manifest import compute_file_digest, get_cached_file_digest


def _digest(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, allow_nan=False).encode()).hexdigest()


def measure(path, cache, ffmpeg, probe, timeout):
    path = Path(path)
    try:
        stamp = path.stat()
        key = _digest(["av-probe/v1", get_cached_file_digest(ffmpeg), compute_file_digest(path)])
        entry = Path(cache) / (key + ".json")
    except OSError:
        return probe(path, timeout=timeout)
    try:
        saved = json.loads(entry.read_text(encoding="utf-8"))
        values = saved["values"]
        if (saved["digest"] == _digest([key, values]) and values["probed"] is True
                and not values.get("error") and path.stat().st_mtime_ns == stamp.st_mtime_ns):
            return values
    except (ValueError, KeyError, OSError, TypeError):
        pass
    values = probe(path, timeout=timeout)
    if not values.get("probed") or values.get("error"):
        return values
    tmp = None
    try:
        current = path.stat()
        if (stamp.st_size, stamp.st_mtime_ns) != (current.st_size, current.st_mtime_ns):
            return dict(values, probed=False, error="Export modified during QA")
        entry.parent.mkdir(exist_ok=True, parents=True)
        with NamedTemporaryFile("w", dir=entry.parent, delete=False, encoding="utf-8") as out:
            tmp = Path(out.name)
            json.dump({"digest": _digest([key, values]), "values": values}, out)
        os.replace(tmp, entry)
    except (OSError, ValueError):
        pass  # A read-only cache cannot invalidate a completed probe.
    finally:
        if tmp is not None:
            try:
                tmp.unlink(missing_ok=True)
            except OSError:
                pass
    return values
