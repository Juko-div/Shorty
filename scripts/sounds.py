"""Catalogue des sons de assets/audio, lu par l'effet « audio.sfx ».

    python scripts/sounds.py update     mesurer les sons et réécrire assets/audio/sounds.json

`hit` est l'instant du fichier qui doit tomber sur le mot : la première attaque, ou le sommet d'un son qui monte.
`level` est le niveau du passage le plus fort. Il sert à jouer tous les sons à un volume comparable.
Les usages viennent du nom des fichiers. Personne n'a écouté chaque son pour les écrire.
"""
import json
import re
import subprocess
import sys
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
FOLDER = ROOT / "assets" / "audio"
CATALOGUE = FOLDER / "sounds.json"
LOCAL = FOLDER / "sounds.local.json"  # Sounds of assets/audio/local, kept out of Git: their licence belongs to a subscription.
RATE = 48000
RISING = ("riser", "reverse", "maximize", "open")
# First match wins. The words are looked for in the name of the file.
USES = (
    ("riser|reverse", "builds up, the peak falls on the word"), ("slam", "door slammed, for a refusal or an end"), ("shutdown", "power goes out, for a loss or a failure"),
    ("money|cash", "money or a sale"), ("shimmer", "light and warm, for a hopeful idea"), ("boom|impact|core", "deep boom or hit, on a punchline or a strong word"),
    ("shutter|camera|lens", "camera shutter, for a photo or a freeze"), ("typing", "keyboard, under a text that appears"),
    ("mouse_click|^click|/click|select|toggle|switch|tick", "small click, for a detail or a list"),
    ("cha_ching|register|coin", "money or a sale"), ("ding|bell|bong", "bell, for an idea or a right answer"),
    ("right|confirmation", "success or a right answer"), ("wrong|error", "failure or a wrong answer"),
    ("woosh|whoosh", "fast move, for a transition or a change of idea"), ("glitch|scratch", "digital fault"),
    ("pop|pluck|drop|glass", "light pop, for a word or an object that appears"), ("heartbeat|timer", "tension or waiting"),
    ("message|iphone", "phone"), ("knife", "threat or a sharp word"), ("among_us|fahhh|duck", "joke"),
    ("question", "doubt or a question"), ("maximize|open|pixel", "something opens or appears"),
    ("minimize|close|back", "something closes or leaves"), ("scroll|data|gear", "machine or data at work"),
)


def identifier(path):
    """Name written in a montage: kenney/click_001, cha_ching."""
    name = re.sub(r"\(.*?\)", "", path.relative_to(FOLDER).with_suffix("").as_posix()).lower()
    return re.sub(r"[^a-z0-9/]+", "_", name).strip("_")


def measure(path):
    from tools.ffmpeg import get_ffmpeg_exe

    raw = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-i", str(path), "-ac", "2", "-ar", str(RATE), "-f", "f32le", "-"],
                         capture_output=True, check=True, stdin=subprocess.DEVNULL).stdout
    both = np.frombuffer(raw, np.float32).astype(float).reshape(-1, 2)
    sound = np.sqrt((both ** 2).mean(1))  # As it is played: in stereo.

    def levels(seconds):
        size = round(RATE * seconds)
        padded = np.pad(sound, (0, -len(sound) % size))
        return np.sqrt((padded.reshape(-1, size) ** 2).mean(1))

    fine = levels(0.005)
    name = identifier(path)
    rising = any(word in name for word in RISING)
    hit = int(fine.argmax()) if rising else int(np.argmax(fine > 0.35 * fine.max()))
    use = next((use for words, use in USES if re.search(words, name)), "short sound")
    return {"file": path.relative_to(FOLDER).as_posix(), "duration": round(len(sound) / RATE, 2), "hit": round(hit * 0.005, 3),
            "level": round(20 * float(np.log10(levels(0.05).max())), 1), "peak": round(20 * float(np.log10(np.abs(both).max())), 1),
            "use": use}


def files():
    return sorted(path for path in FOLDER.rglob("*") if path.suffix.lower() in (".wav", ".mp3"))


def main():
    if sys.argv[1:] != ["update"]:
        sys.exit(__doc__)
    found = {}
    for path in files():
        name = identifier(path)
        if name in found:  # The same name twice, such as a WAV and an MP3 of the same sound.
            name += "_" + path.suffix[1:].lower()
        found[name] = measure(path)
    for catalogue in (CATALOGUE, LOCAL):
        kept = {name: item for name, item in sorted(found.items()) if name.startswith("local/") == (catalogue == LOCAL)}
        if kept or catalogue.is_file():
            lines = ",\n".join(f" {json.dumps(name)}: {json.dumps(item)}" for name, item in kept.items())
            catalogue.write_text("{\n" + lines + "\n}\n", encoding="utf-8", newline="\n")
            print(f"{len(kept)} sons enregistrés dans {catalogue.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
