"""Compare uncached CPU previews with and without experimental input seek."""

import argparse
import json
import math
import os
from pathlib import Path
from statistics import median
import subprocess
import sys
import tempfile
from time import perf_counter
from unittest.mock import patch

from engine_bench import inspect_media
from tools import shorty3
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty3_review import _selection


def peak_working_set(child):
    if os.name != "nt":
        return None

    import ctypes
    from ctypes import wintypes

    class ProcessMemoryCounters(ctypes.Structure):
        _fields_ = [
            ("cb", wintypes.DWORD),
            ("PageFaultCount", wintypes.DWORD),
            ("PeakWorkingSetSize", ctypes.c_size_t),
            ("WorkingSetSize", ctypes.c_size_t),
            ("QuotaPeakPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPagedPoolUsage", ctypes.c_size_t),
            ("QuotaPeakNonPagedPoolUsage", ctypes.c_size_t),
            ("QuotaNonPagedPoolUsage", ctypes.c_size_t),
            ("PagefileUsage", ctypes.c_size_t),
            ("PeakPagefileUsage", ctypes.c_size_t),
        ]

    try:
        handle = wintypes.HANDLE(int(child._handle))
        memory = ProcessMemoryCounters()
        memory.cb = ctypes.sizeof(memory)
        query = ctypes.windll.psapi.GetProcessMemoryInfo
        query.argtypes = (wintypes.HANDLE, ctypes.POINTER(ProcessMemoryCounters), wintypes.DWORD)
        query.restype = wintypes.BOOL
        if query(handle, ctypes.byref(memory), memory.cb):
            return memory.PeakWorkingSetSize or None
    except (AttributeError, OSError, ValueError):
        pass
    return None


def benchmark(project, start, duration, pairs, root):
    cut = _selection(shorty3.load(project), start, duration)
    cut["output"]["encoder"] = "cpu"
    ffmpeg = get_ffmpeg_exe()
    version = subprocess.check_output([ffmpeg, "-version"], text=True).splitlines()[0]
    report = {
        "start": start, "duration": duration, "pairs": pairs, "ffmpeg": version,
        "trials": [],
    }
    expected = None
    popen = subprocess.Popen

    def run(pair, seek):
        mode = "seek" if seek else "linear"
        target = root / f"pair-{pair:02d}-{mode}.mp4"
        used_seek = False
        render_processes = []

        def observe(command, **kwargs):
            nonlocal used_seek
            child = popen(command, **kwargs)
            if "-filter_complex_threads" in command:
                used_seek |= "-ss" in command
                render_processes.append(child)
            return child

        with patch.dict(os.environ, {"SHORTY_PREVIEW_SEEK": "1" if seek else "0"}), patch.object(
            shorty3.subprocess, "Popen", side_effect=observe,
        ):
            started = perf_counter()
            shorty3.render(cut, project, target, preview=True)
            seconds = perf_counter() - started
        peaks = [peak_working_set(child) for child in render_processes]
        report["trials"].append({
            "pair": pair, "warmup": pair == 0, "mode": mode, "seek_used": used_seek,
            "seconds": round(seconds, 6), "bytes": target.stat().st_size,
            "ffmpeg_peak_working_set_bytes": max(
                (peak for peak in peaks if peak is not None), default=None,
            ),
        })
        if used_seek != seek:
            if seek:
                raise ValueError("Fenêtre non éligible : FFmpeg n’a reçu aucune recherche en entrée.")
            raise ValueError("Recherche en entrée inattendue en mode linéaire.")
        observed = inspect_media(target)
        if any(not count for count, _ in observed.values()):
            raise ValueError(f"Flux décodé vide : {target.name}")
        return observed

    try:
        for pair in range(pairs + 1):
            # Seek first during warm-up to stop early on unsupported inputs.
            order = (False, True) if pair % 2 else (True, False)
            for seek in order:
                observed = run(pair, seek)
                if expected is None:
                    expected = observed
                    report["decoded_reference"] = expected
                if observed != expected:
                    kinds = ", ".join(kind for kind in expected if observed[kind] != expected[kind])
                    raise ValueError(f"Empreinte décodée ou horodatages différents : {kinds}.")
        report["summary"] = {}
        for mode in ("linear", "seek"):
            measured = [
                trial for trial in report["trials"] if not trial["warmup"] and trial["mode"] == mode
            ]
            times = [trial["seconds"] for trial in measured]
            peaks = [
                trial["ffmpeg_peak_working_set_bytes"] for trial in measured
                if trial["ffmpeg_peak_working_set_bytes"] is not None
            ]
            report["summary"][mode] = {
                "median_seconds": median(times), "min_seconds": min(times),
                "max_seconds": max(times),
                "median_ffmpeg_peak_working_set_bytes": median(peaks) if peaks else None,
                "ffmpeg_peak_working_set_samples": len(peaks),
            }
        report["status"] = "matched"
    except (ValueError, RuntimeError, OSError) as exc:
        report["status"] = "aborted"
        report["error"] = str(exc)
    (root / "metrics.json").write_text(
        json.dumps(report, indent=2, ensure_ascii=False) + "\n", encoding="utf-8",
    )
    print(json.dumps(report, indent=2, ensure_ascii=False))
    return report["status"] != "matched"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project", type=Path)
    parser.add_argument("--start", type=float, required=True)
    parser.add_argument("--duration", type=float, required=True)
    parser.add_argument("--pairs", type=int, default=5)
    args = parser.parse_args()
    if not math.isfinite(args.start) or args.start < 0:
        parser.error("--start doit être une valeur finie positive ou nulle")
    if not 0 < args.duration <= 30:
        parser.error("--duration doit être comprise entre 0 (exclu) et 30 secondes")
    if args.pairs < 1:
        parser.error("--pairs doit être supérieur ou égal à 1")

    project = args.project.resolve()
    if not project.is_file():
        parser.error("Projet introuvable")
    parent = Path(__file__).resolve().parents[1] / "output" / "engine-bench"
    parent.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(dir=parent, prefix="preview-"))
    print(f"Résultats : {root}", file=sys.stderr, flush=True)
    return benchmark(project, args.start, args.duration, args.pairs, root)


if __name__ == "__main__":
    sys.exit(main())
