"""Local 10-minute sync test and controlled comparison. No downloads or paid inference."""

import argparse
import json
import subprocess
import sys
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.ffmpeg import get_ffmpeg_exe
from tools.shorty3 import save

OUT = ROOT / "output/shorty3_validation"
PILOT = OUT / "pilote/Le-dernier-1-pourcent.mp4"
FF = get_ffmpeg_exe()


def run(*args):
    subprocess.run([str(a) for a in args], cwd=ROOT, check=True)


def cli(*args):
    t = time.perf_counter()
    run(sys.executable, "-X", "utf8", "shorty.py", *args)
    return time.perf_counter() - t


def long_test(folder):
    folder.mkdir(parents=True, exist_ok=True)
    items, media = [], []
    for idx, (name, rate, color) in enumerate(
        [("A", 25, "0x201735"), ("B", 30, "0x134050")]
    ):
        path = folder / (name + ".mkv")
        if not path.exists():
            # White flashes and 1 kHz audio markers each 10 seconds.
            run(
                FF,
                "-v",
                "error",
                "-f",
                "lavfi",
                "-i",
                f"color=c={color}:s=384x216:r={rate}:d=300,"
                "drawbox=x=0:y=0:w=140:h=100:color=white:t=fill:enable='lt(mod(t,10),0.2)'",
                "-f",
                "lavfi",
                "-i",
                r"aevalsrc=0.35*sin(2*PI*1000*t)*lt(mod(t\,10)\,0.2):s=48000:d=300",
                "-c:v",
                "libx264",
                "-threads",
                "2",
                "-preset",
                "ultrafast",
                "-c:a",
                "flac",
                path,
            )
        media.append(
            {"id": name, "path": path.name, "origin": "Synthetic sync markers"}
        )
        items.append(
            {
                "type": "video",
                "media": name,
                "start": 300 * idx,
                "duration": 300,
                "audio": True,
            }
        )
    song = folder / "liaison.wav"
    if not song.exists():
        run(
            FF,
            "-v",
            "error",
            "-i",
            OUT / "pilote/piano.wav",
            "-t",
            "25",
            "-ac",
            "1",
            song,
        )
    media.append({"id": "music", "path": song.name, "origin": "Original score"})
    captions = [
        {
            "type": "text",
            "text": f"SHORTY   /   {s // 60:02d}:{s % 60:02d}",
            "start": s,
            "duration": 4,
            "font_size": 38,
            "x": 260,
            "y": 282,
            "color": "white",
        }
        for s in (0, 298, 596)
    ]
    project = {
        "schema": "shorty.project/v1",
        "revision": 0,
        "output": {"width": 960, "height": 540, "fps": 24, "encoder": "qsv"},
        "media": media,
        "tracks": [
            {"items": items},
            {"items": captions},
            {
                "items": [
                    {
                        "type": "audio",
                        "media": "music",
                        "start": 288,
                        "duration": 25,
                        "volume": 0.25,
                    }
                ]
            },
        ],
    }
    plan = folder / "long.json"
    save(plan, project)
    dest = folder / "long.mp4"
    elapsed = (
        cli("project", "render", plan, "--output", dest) if not dest.exists() else None
    )
    import av
    import numpy as np

    readings = []
    for sec in (10, 290, 300, 310, 590):
        with av.open(str(dest)) as v:
            v.seek((sec - 1) * 1000000)
            first = next(
                f.time
                for f in v.decode(video=0)
                if f.time > sec - 0.3
                and f.to_ndarray(format="gray")[:60, :60].mean() > 180
            )
            duration = v.duration / 1e6
        with av.open(str(dest)) as a:
            a.seek((sec - 1) * 1000000)
            for frame in a.decode(audio=0):
                if frame.time < sec - 0.25:
                    continue
                peaks = np.flatnonzero(np.abs(frame.to_ndarray()[0]) > 0.09)
                if len(peaks):
                    onset = frame.time + peaks[0] / frame.sample_rate
                    break
                if frame.time > sec + 0.5:
                    raise RuntimeError(f"Missing audio marker at {sec}")
            else:
                raise RuntimeError("Missing audio")
        readings.append(
            {
                "target": sec,
                "video": first,
                "audio": onset,
                "delta_ms": round((first - onset) * 1000, 3),
            }
        )
    report = {"seconds": duration, "render_seconds": elapsed, "measurements": readings}
    print(json.dumps(report), flush=True)
    save(folder / "sync.json", report)
    assert abs(duration - 600) < 1 / 24 and all(
        abs(r["delta_ms"]) <= 1000 / 24 for r in readings
    )


def compare(folder):
    folder.mkdir(parents=True, exist_ok=True)
    source = PILOT.relative_to(OUT)
    a = ROOT / "experiments/previews/shorty3_comparatif/A.mp4"
    a.parent.mkdir(parents=True, exist_ok=True)
    if not a.exists():
        cli(
            "render",
            PILOT,
            "--start",
            "0",
            "--end",
            "18.25",
            "--no-title",
            "--no-snap",
            "--mode",
            "full",
            "--no-subs",
            "--no-loudnorm",
            "--output",
            a,
            "--json",
        )
    for name, cuts in [
        ("B", [(0, 18.25)]),
        ("C", [(34, 2.5), (0, 8.5), (22, 4.75), (42, 6)]),
    ]:
        items = []
        cursor = 0
        for start, d in cuts:
            items.append(
                {
                    "type": "video",
                    "media": "source",
                    "start": cursor,
                    "source_start": start,
                    "duration": d,
                    "audio": True,
                }
            )
            cursor += d
        plan = {
            "schema": "shorty.project/v1",
            "revision": 0,
            "media": [{"id": "source", "path": "../" + source.as_posix()}],
            "output": {"width": 1080, "height": 1920, "fps": 24, "encoder": "qsv"},
            "tracks": [{"items": items}],
        }
        save(folder / (name + ".json"), plan)
        if not (folder / (name + ".mp4")).exists():
            cli(
                "project",
                "render",
                folder / (name + ".json"),
                "--output",
                folder / (name + ".mp4"),
            )


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("case", choices=["long", "compare"])
    args = parser.parse_args()
    if args.case == "long":
        long_test(OUT / "long")
    else:
        compare(OUT / "compare")
