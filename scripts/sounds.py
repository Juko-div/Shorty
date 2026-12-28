"""Catalogue des sons de assets/audio, lu par l'effet « audio.sfx ».

    python scripts/sounds.py update     mesurer les sons et réécrire assets/audio/sounds.json

`hit` est l'instant du fichier qui doit tomber sur le mot : la première attaque, ou le sommet d'un son qui monte.
`level` est le niveau du passage le plus fort. Il sert à jouer tous les sons à un volume comparable.
Les usages viennent du nom des fichiers. Personne n'a écouté chaque son pour les écrire.
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from tools import sound_catalogue  # noqa: E402
from tools.library_files import AUDIO_SUFFIXES  # noqa: E402

FOLDER = ROOT / "assets" / "audio"
CATALOGUE = FOLDER / "sounds.json"
LOCAL = FOLDER / "sounds.local.json"  # Sounds of assets/audio/local, kept out of Git: their licence belongs to a subscription.
RATE = sound_catalogue.RATE


def identifier(path):
    return sound_catalogue.identifier(path, FOLDER)


def measure(path):
    return sound_catalogue.measure(path, FOLDER)


def files():
    return sorted(path for path in FOLDER.rglob("*") if path.suffix.lower() in AUDIO_SUFFIXES)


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
        kept = {name: item for name, item in found.items() if name.startswith("local/") == (catalogue == LOCAL)}
        if kept or catalogue.is_file():
            sound_catalogue.write(catalogue, kept)
            print(f"{len(kept)} sons enregistrés dans {catalogue.relative_to(ROOT).as_posix()}")


if __name__ == "__main__":
    main()
