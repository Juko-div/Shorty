"""Original motion graphics. Continuous time in seconds, editable vector layers."""

import argparse
import json
import subprocess
import sys
from bisect import bisect_right
from functools import lru_cache
from math import cos, pi, sin
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from score import DURATION, KEYS
from voice import OUT, ROOT

sys.path.insert(0, str(ROOT))
from tools.ffmpeg import get_ffmpeg_exe

W, H, FPS = 720, 1280, 24
CREAM, RED, BLUE, INK, GOLD = "#fff1da", "#ff5d42", "#aec3fb", "#131222", "#ffcb69"
CUTS = [0, 8.5, 18.25, 26.75, 34, 42, 52]
NAMES = ["batterie", "promesse", "salle", "quatre_mots", "reseau", "reponse"]
FONTS = [
    "Inter-Bold.ttf",
    "InstrumentSerif-Italic.ttf",
    "Montserrat-Black.ttf",
    "InstrumentSerif-Regular.ttf",
    "Caveat-Bold.ttf",
]


@lru_cache(200)
def font(k, sz):
    return ImageFont.truetype(str(ROOT / "assets/fonts" / FONTS[k]), sz)


def ease(x):
    return 1 - (1 - min(1, max(0, x))) ** 3


def label(d, xy, s, sz, color=CREAM, k=0, anchor="mm", limit=640):
    while sz > 10 and font(k, sz).getlength(s) > limit:
        sz -= 2
    d.text(xy, s, font=font(k, sz), fill=color, anchor=anchor)


def pill(d, x, y, w, h, r, c, outline=None, stroke=1):
    d.rounded_rectangle((x, y, x + w, y + h), r, fill=c, outline=outline, width=stroke)


@lru_cache(5)
def paper(kind):
    # Grain and soft reflected stage light are calculated once per palette.
    y, x = np.mgrid[0:H, 0:W].astype("float32")
    base, glow = [
        ((12, 11, 23), (56, 30, 48)),
        ((16, 18, 35), (41, 59, 114)),
        ((40, 9, 20), (154, 45, 27)),
        ((15, 12, 26), (117, 67, 38)),
        ((235, 205, 161), (25, 27, 40)),
    ][kind]
    halo = np.exp(-(((x - W * 0.46) / 500) ** 2) - ((y - H * 0.42) / 620) ** 2)
    grain = np.random.default_rng(kind).normal(0, 2.4, halo.shape)
    return Image.fromarray(
        np.clip(
            np.array(base) + halo[:, :, None] * glow + grain[:, :, None], 0, 255
        ).astype("uint8")
    )


def heart(d, x, y, r, color):
    pts = []
    for a in np.linspace(0, 2 * pi, 64):
        pts.append(
            (
                x + r * sin(a) ** 3,
                y
                - r * (13 * cos(a) - 5 * cos(2 * a) - 2 * cos(3 * a) - cos(4 * a)) / 16,
            )
        )
    d.polygon(pts, color)


def status(d, t, tone=CREAM):
    label(d, (65, 95), "19:59", 25, tone, anchor="lm")
    for i in range(4):
        h = 6 + i * 4
        pill(
            d,
            530 + 9 * i,
            104 - h,
            6,
            h,
            2,
            tone if i < (1 if t > 30 else 3) else "#695564",
        )
    pill(d, 587, 84, 53, 23, 6, None, tone, 2)
    pill(d, 643, 91, 4, 9, 2, tone)
    pill(d, 591, 88, 5, 15, 2, RED)
    d.line((60, 137, 660, 137), fill="#766073", width=1)


def avatar(d, x, y, r):
    d.ellipse((x - r, y - r, x + r, y + r), fill=GOLD)
    label(d, (x, y - 4), "L", int(1.34 * r), INK, 1)


def stars(d, t):
    for i in range(66):
        x = (i * 177 + 53 * sin(i + t * 0.29)) % 720
        y = (i * 31 - t * (2 + i % 5)) % 1280
        r = 1.5 + 0.8 * cos(i * 7 + t * 2)
        d.ellipse(
            (x - r, y - r, x + r, y + r), fill=("#b27556" if i % 5 else "#ffe4a1")
        )


def theatre(d, t, final=False):
    # Perspective, occlusion and parallax for rows of seats and the balcony.
    stars(d, t)
    delta = 18 * sin(t * 0.63)
    for k in range(5):
        margin = 48 + 18 * k
        d.arc(
            (margin, 205 + 17 * k, 720 - margin, 858 - 17 * k),
            180,
            360,
            fill="#be6947",
            width=2,
        )
    for i in range(25):
        a = i * pi / 24
        x = 360 + 297 * cos(a)
        y = 531 - 307 * sin(a)
        d.ellipse((x - 4, y - 4, x + 4, y + 4), GOLD)
    d.polygon(
        [(338, 250), (377, 250), (501 + delta, 750), (210 + delta, 750)], fill="#b86036"
    )
    d.polygon(
        [(348, 250), (367, 250), (464 + delta, 750), (247 + delta, 750)], fill="#e09251"
    )
    d.ellipse((211 + delta, 727, 500 + delta, 773), fill=GOLD)
    for side in (0, 1):
        for i in range(7):
            x = i * 20
            pts = [
                (x, 158),
                (x + 104, 158),
                (x + 29, 401),
                (x + 6, 540),
                (x + 34, 780),
                (x, 780),
            ]
            d.polygon(
                [(720 - u if side else u, v) for u, v in pts],
                fill=["#511121", "#751f26", "#961f2b", "#b63230"][i % 4],
            )
    # Singer, microphone and cable.
    x = 360 + int(sin(t * 2) * 3)
    d.ellipse((x - 18, 531, x + 17, 569), INK)
    d.ellipse((x - 23, 523, x - 5, 543), INK)
    d.polygon([(x - 14, 568), (x + 11, 567), (x + 30, 670), (x - 32, 670)], INK)
    for off in (-11, 10):
        d.line((x + off, 655, x + off + 2, 741), INK, 9)
    d.line((x - 10, 580, x - 23, 621, x - 48, 578 if final else 645), INK, 7)
    d.line((x + 9, 582, x + 25, 611, x + 41, 567), INK, 7)
    d.line((404, 561, 404, 745), INK, 4)
    d.line((388, 745, 421, 745), INK, 5)
    d.line((396, 561, 416, 568), INK, 9)
    d.line((131, 783, 594, 783), GOLD, 3)
    for n in range(5):
        for i in range(12):
            xx = (
                (i - 5) * (80 + 9 * n)
                + 360
                + int(delta * n * 0.45)
                + (-42 if n % 2 else 0)
            )
            y = 819 + n * 90 + int(8 * sin(i * 2 + n))
            r = 23 + n * 4
            c = ["#491922", "#391522", "#2a1220", "#1b101b", "#110c15"][n]
            d.ellipse((xx - r, y - r, xx + r, y + r), fill=c)
            pill(d, xx - r * 1.7, y + r * 0.61, r * 3.4, 120, r, c)
    if final:
        d.ellipse((319, 861, 401, 952), INK, outline="#f89d58", width=3)
        pill(d, 288, 938, 143, 294, 58, INK)
        d.line((310, 981, 267, 893, 245, 793), INK, 29)
        d.ellipse((226, 749, 251, 802), INK)


def ticket(im, t):
    a = Image.new("RGBA", (544, 682))
    d = ImageDraw.Draw(a)
    pill(d, 0, 0, 543, 681, 27, "#fff0ce")
    label(d, (272, 76), "CONSERVATOIRE", 27, INK)
    d.line((40, 125, 504, 125), INK, 3)
    label(d, (272, 224), "Premier", 110, INK, 3)
    label(d, (269, 323), "concert", 123, "#bd3027", 1)
    label(d, (272, 425), "L I N A     •     2 0  H", 28, INK)
    for i in range(37):
        d.line((i * 15, 490, i * 15 + 7, 490), INK, 2)
    for i in range(74):
        x = 58 + 6 * i
        d.line((x, 535, x, 608), INK, width=[1, 5, 3, 2, 1, 4, 2][i % 7])
    label(d, (272, 641), "RANG  01      /      PLACE  08", 19, INK)
    a = a.rotate(7 - 3 * (t - 13), resample=Image.Resampling.BICUBIC, expand=True)
    im.paste(
        a,
        (
            (720 - a.width) // 2,
            round(624 - a.height / 2 + 840 * (1 - ease((t - 13) / 0.6))),
        ),
        a,
    )


def bubble(d, y, s, send=False, size=38):
    w = round(font(0, size).getlength(s)) + 62
    x = 638 - w if send else 76
    pill(d, x, y, w, 96, 40, BLUE if send else CREAM)
    label(d, (x + 30, y + 47), s, size, INK, anchor="lm")


def frame(t):
    kind = (
        0
        if t < 8.5 or 26.75 <= t < 42
        else (1 if t < 13 else 2 if t < 18.25 or t >= 48 else 3)
    )
    im = paper(kind).copy()
    d = ImageDraw.Draw(im)
    if t < 2.92:
        q = ease(t * 3)
        w = 432 + round((1 - q) * 70)
        x = 342 - w // 2
        pill(d, x, 313, w, 224, 46, None, CREAM, 10)
        pill(d, x + w + 11, 380, 24, 86, 10, CREAM)
        pill(d, x + 20, 332, max(11, int(150 * (1 - q))), 186, 7, RED)
        label(d, (360, 710), "1 %", int(224 + 9 * cos(t * 3)), RED, 2)
        label(d, (360, 879), "de batterie.", 87, CREAM, 1)
        status(d, t)
    elif t < 8.5:
        status(d, t)
        avatar(d, 360, 310, 84)
        label(d, (360, 446), "Lina", 48)
        heart(d, 441, 443, 18, RED)
        label(d, (360, 568), "J’ai menti", 117, CREAM, 3)
        if t > 4.55:
            label(
                d,
                (360, 699 + 54 * (1 - ease((t - 4.55) * 3))),
                "à ma fille.",
                112,
                GOLD,
                1,
            )
        if t > 5.85:
            pill(d, 156, 904, 408, 84, 42, None, RED, 2)
            label(d, (360, 945), f"00 : {max(0, 30 - int(t - 5.85)):02d}", 45, RED)
    elif t < 13:
        status(d, t)
        avatar(d, 360, 265, 61)
        label(d, (360, 373), "Lina", 41)
        label(d, (360, 492), "CE MATIN   ·   08:12", 21, BLUE)
        bubble(d, 561, "Tu viens ce soir ?")
        if t > 9.68:
            bubble(d, 706, "Je finis trop tard.", True)
        if t > 11:
            bubble(d, 845, "D’accord, maman.", False)
    elif t < 18.25:
        stars(d, t)
        ticket(im, t)
        if t > 15.7:
            label(d, (360, 1072), "Une place vide.", 67, CREAM, 1)
    elif t < 22:
        # Reflections moving past the train window.
        for j in range(8):
            for i in range(8):
                x = round(((i * 147 + (t - 18) * (260 + 58 * j) + j * 39) % 1160) - 240)
                y = 265 + 98 * j
                pill(
                    d,
                    x,
                    y,
                    102,
                    17,
                    7,
                    ["#502839", "#934443", "#e78d52", "#efb566"][
                        ((i * 7 + j * 11) % 11) % 4
                    ],
                )
        d.rectangle((0, 466, W, 791), INK)
        label(d, (360, 551), "Toute la ville.", 86, CREAM, 3)
        label(d, (360, 688), "En courant.", 103, GOLD, 1)
    elif t < 26.75:
        theatre(d, t)
        label(d, (360, 1078), "Le dernier rang.", 73, CREAM, 1)
    elif t < 34:
        status(d, t)
        avatar(d, 360, 265, 62)
        label(d, (360, 374), "Lina", 42)
        label(d, (360, 483), "NOUVEAU MESSAGE", 21, BLUE)
        text = "Regarde au dernier rang."
        n = bisect_right(KEYS, t)
        p = ease((t - 32.14) * 3)
        x = 56 + round(p * 42)
        pill(
            d,
            x,
            560 - p * 64,
            605 - 51 * p,
            107,
            48,
            BLUE if p > 0.5 else "#352c45",
            BLUE,
            2,
        )
        label(
            d,
            (x + 24, 612 - p * 64),
            text[:n] + ("|" if p == 0 and int(t * 3) % 2 else ""),
            39,
            INK if p > 0.5 else CREAM,
            anchor="lm",
            limit=543,
        )
        if p > 0:
            label(
                d,
                (582, 672),
                "Envoi" + "." * (1 + int(4 * t) % 3),
                23,
                BLUE,
                anchor="rm",
            )
        for j, row in enumerate(("AZERTYUIOP", "QSDFGHJKLM", "WXCVBN")):
            for k, key in enumerate(row):
                x = 360 + (k - len(row) / 2) * 65
                y = 777 + j * 87 + round(570 * p)
                hit = (
                    n > 0
                    and n <= len(text)
                    and key == text[n - 1].upper()
                    and t - KEYS[n - 1] < 0.10
                )
                pill(d, x, y, 59, 77, 12, GOLD if hit else "#393444")
                label(d, (x + 29, y + 38), key, 29, INK if hit else CREAM)
        pill(d, 159, 1040 + 570 * p, 402, 68, 16, "#393444")
    elif t < 42:
        status(d, t)
        avatar(d, 360, 265, 62)
        label(d, (360, 374), "Lina", 42)
        bubble(d, 492, "Regarde au dernier rang.", True, 37)
        label(d, (630, 641), "Non distribué   !", 30, RED, anchor="rm")
        if t > 36.16:
            p = ease((t - 36.16) / 0.48)
            label(d, (360, 840 + 36 * (1 - p)), "Aucun réseau.", 78, CREAM, 1)
        for j in range(3):
            if 37.1 + j * 0.45 < t < 39.0:
                d.ellipse((328 + j * 25, 944, 337 + j * 25, 953), RED)
        if t > 40.45:
            im = Image.blend(
                im, Image.new("RGB", im.size, "#07060d"), ease((t - 40.45) / 0.73)
            )
    elif t < 48:
        status(d, t)
        stars(d, t)
        q = ease((t - 42) * 2.7)
        y = round(287 + 600 * (1 - q))
        avatar(d, 360, y, 72)
        label(d, (360, y + 119), "Lina", 45)
        label(d, (360, y + 202), "À L’INSTANT", 21, GOLD)
        if t > 42.49:
            bubble(d, 570, "Maman, je t’ai vue.", False, 42)
        if t > 45.1:
            bubble(d, 687, "T’es la seule debout.", False, 41)
            heart(d, 353, 956, 42 * (1 + 0.08 * sin(t * 7)), RED)
    else:
        theatre(d, t, True)
        if t > 50.68:
            im = Image.blend(
                im, Image.new("RGB", im.size, "#090811"), ease((t - 50.68) / 1.32)
            )
    return im


def plates(out, selected):
    out.mkdir(parents=True, exist_ok=True)
    for j, n in enumerate(NAMES):
        if selected is not None and j not in selected:
            continue
        start, end = CUTS[j : j + 2]
        target = out / (n + ".mp4")
        tmp = target.with_suffix(".next.mp4")
        cmd = [
            get_ffmpeg_exe(),
            "-v",
            "error",
            "-y",
            "-f",
            "rawvideo",
            "-pix_fmt",
            "rgb24",
            "-s",
            f"{W}x{H}",
            "-r",
            str(FPS),
            "-i",
            "-",
            "-an",
            "-c:v",
            "libx264",
            "-crf",
            "14",
            "-preset",
            "veryfast",
            "-threads",
            "2",
            "-pix_fmt",
            "yuv420p",
            str(tmp),
        ]
        with subprocess.Popen(cmd, stdin=subprocess.PIPE) as proc:
            for i in range(round(start * FPS), round(end * FPS)):
                proc.stdin.write(frame(i / FPS).tobytes())
            proc.stdin.close()
            if proc.wait():
                raise RuntimeError(n)
        tmp.replace(target)
        print(n, end - start, flush=True)


def project(out):
    narration = json.loads((out / "voix.json").read_text(encoding="utf8"))
    media = []
    scenes = []

    def asset(name, filename, origin):
        media.append({"id": name, "path": filename, "origin": origin})
        return name

    for i, name in enumerate(NAMES):
        asset(name, name + ".mp4", "Graphismes originaux · art.py")
        scenes.append({"id": name, "start": CUTS[i], "duration": CUTS[i + 1] - CUTS[i]})
    v = [dict(type="video", media=s["id"], audio=False, **s) for s in scenes]
    music = [
        {
            "type": "audio",
            "media": asset(n, n + ".wav", "Synthèse originale · score.py"),
            "start": 0,
            "duration": DURATION,
            "volume": 0.93,
        }
        for n in ("piano", "gestes")
    ]
    voice = []
    for i, line in enumerate(narration):
        key = asset(f"voix{i}", line["path"], line["voice"] + " · narration originale")
        voice.append(
            {
                "type": "audio",
                "media": key,
                "start": line["start"],
                "duration": line["duration"],
                "text": line["text"],
                "volume": 1.0,
            }
        )
    obj = {
        "schema": "shorty.project/v1",
        "revision": 0,
        "brief": {
            "title": "Le dernier 1 %",
            "genre": "fiction",
            "language": "fr",
            "intent": "Livrer un message avant que la batterie ne lâche.",
            "max_duration": 60,
        },
        "output": {"width": 1080, "height": 1920, "fps": FPS},
        "media": media,
        "scenes": scenes,
        "tracks": [
            {"id": "action", "items": v},
            {"id": "ambiance", "items": music},
            {"id": "narration", "items": voice},
        ],
        "decisions": [
            "Garder le silence avant le retour du réseau.",
            "Finir sur la silhouette debout.",
        ],
    }
    dest = out / "projet.json"
    if dest.exists():
        raise FileExistsError(
            "Projet présent, préserver son historique et utiliser project apply."
        )
    dest.write_text(json.dumps(obj, ensure_ascii=False, indent=2), encoding="utf-8")


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--scenes", nargs="+", type=int, choices=range(len(NAMES)))
    p.add_argument("--plan", action="store_true")
    p.add_argument("--sheet", action="store_true")
    args = p.parse_args()
    if args.sheet:
        page = Image.new("RGB", (900, 1280))
        for j, t in enumerate((1, 6, 12, 15, 20, 24, 31, 36.8, 39, 44, 46.5, 50)):
            page.paste(frame(t).resize((225, 400)), (j % 4 * 225, j // 4 * 400))
        page.save(args.out / "apercu.jpg", quality=91)
    elif args.plan:
        project(args.out)
    else:
        plates(args.out, args.scenes)
