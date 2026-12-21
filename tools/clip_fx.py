"""Optional clip openings. Keep captions and branding above the effect."""

import argparse
import subprocess
from functools import lru_cache

from tools.podcast_sfx import ASSET_DIR, mix_accents

INTROS = ("none", "flash", "pixel")


def text_asset(value):
    import re

    presets = {
        "keyboard": "Keyboard Typing.MP3",
        "click": "kenney/click_001.wav",
        "pop": "kenney/pluck_001.wav",
        "tick": "kenney/tick_001.wav",
    }
    if isinstance(value, str):
        if value in presets:
            return presets[value]
        if re.fullmatch(r"kenney/[a-z]+_[0-9]{3}|essentials/[a-z0-9_]+", value):
            for ext in (".wav", ".mp3"):
                if (ASSET_DIR / (value + ext)).is_file():
                    return value + ext
    raise argparse.ArgumentTypeError(
        "Son inconnu. Choisir none, keyboard, click, pop, tick, kenney/nom_001 ou essentials/mac_typing."
    )


def text_choice(value):
    if value != "none":
        text_asset(value)
    return value


def add_options(parser):
    parser.add_argument("--intro", choices=INTROS, help="Ouverture facultative du clip")
    parser.add_argument(
        "--intro-sound", action=argparse.BooleanOptionalAction, default=None
    )
    parser.add_argument(
        "--text-sfx",
        type=text_choice,
        help="none, keyboard, click, pop, tick, kenney/nom_001 ou essentials/mac_typing",
    )


def options(args, clip=None):
    return resolve_options({key: getattr(args, key, None) for key in ("intro", "intro_sound", "text_sfx")}, clip)


def resolve_options(defaults, clip=None):
    clip = clip or {}
    result = {}
    for key, default in (
        ("intro", "none"),
        ("intro_sound", True),
        ("text_sfx", "none"),
    ):
        value = clip.get(key, defaults.get(key))
        result[key] = default if value is None else value
    text_choice(result["text_sfx"])
    if result["intro"] not in INTROS or type(result["intro_sound"]) is not bool:
        raise ValueError("Options d’ouverture ou de son invalides.")
    return result


FLASH_DURATION = 0.60
PIXEL_DURATION = 0.72


def pixel_filter():
    # Long first steps let the mosaic register, then accelerate towards detail.
    sizes = (96, 72, 52, 36, 24, 16, 10, 6, 4)
    edges = (0, 0.11, 0.21, 0.30, 0.39, 0.47, 0.54, 0.61, 0.67, PIXEL_DURATION)
    return ",".join(
        f"pixelize=w={size}:h={size}:enable='gte(t,{edges[i]:.2f})*lt(t,{edges[i + 1]:.2f})'"
        for i, size in enumerate(sizes)
    )


def flash_strength(t):
    # Non-periodic bursts share a continuous residual glow. Time is in seconds.
    if not 0 <= t < FLASH_DURATION:
        return 0.0
    keys = (
        (0, 0.42),
        (0.032, 1),
        (0.068, 0.79),
        (0.092, 0.55),
        (0.128, 0.94),
        (0.165, 0.71),
        (0.199, 0.80),
        (0.228, 0.49),
        (0.269, 1),
        (0.294, 0.96),
        (0.329, 0.63),
        (0.362, 0.77),
        (0.403, 0.39),
        (0.432, 0.46),
        (0.49, 0.17),
        (0.6, 0),
    )
    for (a, x), (b, y) in zip(keys, keys[1:]):
        if t <= b:
            u = (t - a) / (b - a)
            return x + (y - x) * u * u * (3 - 2 * u)
    return 0.0


def luminous_mask(matte, t):
    """White core, persistent edge light and short displaced horizontal slices."""
    import cv2
    import numpy as np

    power = flash_strength(t)
    if not power:
        return np.zeros_like(matte)
    h, w = matte.shape
    scale = min(h, w) / 360
    near = cv2.GaussianBlur(matte, (0, 0), 4 * scale)
    small = cv2.resize(
        matte, (max(1, w // 4), max(1, h // 4)), interpolation=cv2.INTER_AREA
    )
    far = cv2.resize(cv2.GaussianBlur(small, (0, 0), 6 * scale), (w, h))
    rim = np.clip(4 * near * (1 - near), 0, 1)
    # The halo decays more slowly than the core, even during the brief dips.
    light = power * matte + power**0.72 * (0.43 * rim + 0.53 * near + 0.72 * far) * (
        1 - 0.77 * matte
    )
    if 0.04 <= t < 0.39:
        tick = int(t * 30)
        if tick in (2, 3, 5, 7, 8, 10):
            rng = np.random.default_rng(713 + tick)
            for _ in range(5):
                y = int(rng.uniform(0.08, 0.92) * h)
                rows = slice(y, y + max(1, int(rng.uniform(0.004, 0.021) * h)))
                dx = int(rng.choice([-1, 1]) * rng.uniform(0.018, 0.06) * w)
                echo = cv2.warpAffine(
                    matte[rows],
                    np.float32([[1, 0, dx], [0, 1, 0]]),
                    (w, matte[rows].shape[0]),
                    borderMode=cv2.BORDER_REPLICATE,
                )
                light[rows] += power * (0.62 * echo - 0.46 * matte[rows])
    return np.clip(light, 0, 1)


def flash_geometry(width, height, fps):
    scale = 640 / max(width, height)
    return (
        round(width * scale),
        round(height * scale),
        min(60.0, max(1.0, float(fps or 30))),
    )


@lru_cache(maxsize=1)
def segmenter():
    import onnxruntime as ort
    from onnxruntime.capi import onnxruntime_pybind11_state as ort_errors

    opts = ort.SessionOptions()
    opts.intra_op_num_threads = 2
    root = ASSET_DIR.parents[1] / "models"
    for name in ("modnet.onnx", "selfie_segmentation.onnx"):
        if not (root / name).is_file():
            continue
        try:
            session = ort.InferenceSession(
                str(root / name), opts, providers=["CPUExecutionProvider"]
            )
            return session, name == "modnet.onnx"
        except (
            OSError,
            RuntimeError,
            ValueError,
            ort_errors.Fail,
            ort_errors.InvalidGraph,
            ort_errors.InvalidProtobuf,
            ort_errors.NoSuchFile,
            ort_errors.RuntimeException,
            ort_errors.InvalidArgument,
            ort_errors.NotImplemented,
        ) as error:
            print(f"[Shorty] {name} indisponible ({type(error).__name__}).")
    raise FileNotFoundError("Aucun modèle de détourage local")


def portrait_alpha(frame, session, modnet):
    import cv2
    import numpy as np

    h, w = frame.shape[:2]
    if modnet:
        # MODNet needs multiples of 32. Pad without stretching, then discard the border.
        padded = cv2.copyMakeBorder(frame, 0, -h % 32, 0, -w % 32, cv2.BORDER_REPLICATE)
        x = padded.transpose(2, 0, 1)[None].astype(np.float32) / 127.5 - 1
        alpha = session.run(None, {"input": x})[0][0, 0, :h, :w]
        return np.clip((alpha - 0.025) / 0.95, 0, 1)
    x = cv2.resize(frame, (256, 256)).transpose(2, 0, 1)[None].astype(np.float32) / 255
    alpha = session.run(None, {"pixel_values": x})[0][0, 0]
    return cv2.resize(np.clip((alpha - 0.2) / 0.65, 0, 1), (w, h))


def make_flash(path, inputs, graph, stream, start, duration, geometry=(360, 640, 30)):
    """Match the composed opening before titles, including all visible silhouettes."""
    import math

    import numpy as np

    from tools.ffmpeg import get_ffmpeg_exe

    w, h, fps = geometry
    cmd = [
        get_ffmpeg_exe(),
        "-v",
        "error",
        "-nostdin",
        "-ss",
        f"{start:.3f}",
        "-t",
        str(min(FLASH_DURATION + 0.12, duration)),
        *inputs,
        "-filter_complex_threads",
        "2",
        "-filter_complex",
        f"{graph};{stream}fps={fps},scale={w}:{h}[thumb]",
        "-map",
        "[thumb]",
        "-frames:v",
        str(math.ceil(FLASH_DURATION * fps)),
        "-pix_fmt",
        "rgb24",
        "-f",
        "rawvideo",
        "-",
    ]
    data = subprocess.run(cmd, capture_output=True, timeout=40, check=True).stdout
    frames = np.frombuffer(data, np.uint8).reshape(-1, h, w, 3)
    session, modnet = segmenter()
    print("[Shorty] Détourage :", "MODNet" if modnet else "Selfie (secours)")
    white = np.full((h, w, 4), 255, dtype=np.uint8)
    written = 0
    with path.open("wb") as out:
        for i, frame in enumerate(frames):
            matte = portrait_alpha(frame, session, modnet)
            if not 0.018 < (matte > 0.8).mean() < 0.95:
                break
            white[:, :, 3] = np.rint(255 * luminous_mask(matte, i / fps))
            out.write(white.tobytes())
            written += 1
    return written >= max(2, math.ceil(0.12 * fps))


def accents(intro, sound, text, starts, duration, index, voice):
    cues = []
    if sound and intro == "flash":
        cues.append(("Glitch.MP3", "glitch", [0.0], FLASH_DURATION, -15))
    if sound and intro == "pixel":
        cues.append(("pixel_resolve.wav", "resolve", [0.0], PIXEL_DURATION, -16))
    quiet_until = (
        (PIXEL_DURATION if intro == "pixel" else FLASH_DURATION) if cues else 0
    )
    if text != "none":
        asset = text_asset(text)
        times = []
        for t in sorted(set(starts)):
            if t < quiet_until or t > duration - 0.4:
                continue
            if not times or t - times[-1] >= 4:
                times.append(t)
            if len(times) == 2:
                break
        if times:
            cues.append((asset, "textfx", times, 0.32, -16))
    return mix_accents(cues, index, voice) if cues else ([], "", voice)
