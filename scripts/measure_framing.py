"""Measure how well Shorty frames people, on real excerpts. Excerpts whose video is absent are left out.

    python scripts/measure_framing.py                      every excerpt, tall clip
    python scripts/measure_framing.py --only RES           those whose name holds this text
    python scripts/measure_framing.py --ratio 1            square picture
    python scripts/measure_framing.py --current            the framing that « render --mode full » had before

« good »: each part of the clip holds a whole face, and no large face is sliced. Pictures without a face, and those
shown whole on black, do not count: « whole » says how much of the time that is. It does not say whether the person
shown is the right one: look at the clip for that.
"""
import argparse
import contextlib
import io
import os
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
DATING, LACY, TALK = "campaigns/blind_dating/input/red_flags.mp4", "campaigns/gentle_monster_intelligent_eyewear/input/Lacy_", "input/garyvee_lutnick/"
# The rules were chosen on the first nine. The others, « RES », were only measured afterwards.
EXCERPTS = {
    "mads": (DATING, 864.45, 896.8), "heidi": (DATING, 407.5, 427.85), "nixxi": (DATING, 1918.22, 1941.5), "dating2": (DATING, 1300, 1320),
    "lacy1": (LACY + "02-11-43_1351_firstlook.mp4", 0, 40), "lacy2": (LACY + "02-38-11_1418_translation.mp4", 5, 25),
    "lacy3": (LACY + "02-45-24_1425_gemini.mp4", 10, 30), "lacy4": (LACY + "02-51-26_1431_translation.mp4", 5, 25),
    "bureau": (TALK + "bureau.mp4", 0, 25),
    "RES_dating3": (DATING, 700, 725), "RES_dating4": (DATING, 2250, 2275),
    "RES_lacy5": (LACY + "02-13-19_1353_firstlook.mp4", 5, 35), "RES_lacy6": (LACY + "03-04-08_1444_translation.mp4", 10, 40),
    "RES_joie": (TALK + "joie.mp4", 0, 20), "RES_double": (TALK + "double.mp4", 0, 20),
}


def measure(footage, shown):
    """`shown(time)` gives the parts of the source on screen, or None for all of it."""
    good = sliced = empty = whole = seen = split = 0
    step = max(1, round(footage.fps / 4))
    numbers = [number for number in footage.faces if number % step == 0]
    for number in numbers:
        parts = shown(number / footage.fps)
        if parts is None:
            whole += 1
            continue
        split += len(parts) > 1
        faces = [face for face in footage.faces[number] if face.height > 0.04 * footage.height and face.edge > 0.1]
        if not faces:
            continue
        seen += 1
        missing = cut = False
        for x, y, width, height in parts:
            inside = [face for face in faces if x - 6 <= face.x - face.width / 2 and face.x + face.width / 2 <= x + width + 6
                      and y - 6 <= face.y - face.height / 2 and face.y + face.height / 2 <= y + height + 6]
            largest = max((face.height for face in inside), default=0)
            missing |= not inside
            cut |= any(face not in inside and face.height >= 0.75 * largest and y < face.y < y + height
                       and x + 0.15 * face.width < face.x + face.width / 2 and face.x - face.width / 2 < x + width - 0.15 * face.width
                       for face in faces)
        good += not missing and not cut
        sliced += cut and not missing
        empty += missing
    share = [100 * value / max(1, seen) for value in (good, sliced, empty)]
    return dict(zip(("good", "sliced", "empty"), share), whole=100 * whole / len(numbers), split=100 * split / len(numbers), seen=seen)


def run(name, ratio, current):
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")
    import cv2

    from tools.decide import framer, framing
    from tools.decide.footage import Footage
    from tools.engine.capabilities import node
    from tools.engine.regions import shown

    cv2.setNumThreads(1)
    source, start, end = EXCERPTS[name]
    source, began = str(ROOT / source), time.perf_counter()
    footage = Footage.read(source, start, end)
    if current:
        began = time.perf_counter()
        with contextlib.redirect_stdout(io.StringIO()):
            frame = framing._full(source, start, end, footage.width, footage.height, "speaker")[0]
        count = 0
    else:
        shots = framer.Framer(footage, ratio).shots()
        frame, count = node("frame.shots", shots=shots, source_size=(footage.width, footage.height), size=(1080, round(1080 / ratio / 2) * 2)), len(shots)
    return name, count, time.perf_counter() - began, measure(footage, lambda moment: shown(frame, moment))


def main():
    sys.stdout.reconfigure(encoding="utf-8")
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--only", default="")
    parser.add_argument("--ratio", type=float, default=9 / 16)
    parser.add_argument("--current", action="store_true")
    options = parser.parse_args()
    names = [name for name, (source, *_) in EXCERPTS.items() if options.only in name and (ROOT / source).is_file()]
    print(f"{'excerpt':13}{'good':>7}{'sliced':>8}{'empty':>7}{'whole':>7}{'split':>7}{'shots':>7}{'seconds':>9}")
    found = []
    with ProcessPoolExecutor(3) as pool:
        for name, count, seconds, result in pool.map(run, names, [options.ratio] * len(names), [options.current] * len(names)):
            found.append((name, result))
            print(f"{name:13}" + "".join(f"{result[key]:{wide}.0f}" for key, wide in (("good", 7), ("sliced", 8), ("empty", 7), ("whole", 7), ("split", 7)))
                  + f"{count:7}{seconds:9.1f}", flush=True)
    for title, kept in (("chosen on", False), ("reserved", True)):
        values = [result["good"] for name, result in found if name.startswith("RES") == kept]
        if values:
            print(f"{title:13}{sum(values) / len(values):7.1f}")


if __name__ == "__main__":
    main()
