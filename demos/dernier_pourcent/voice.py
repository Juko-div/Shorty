"""Generate local French takes for a timed script or for the demo."""

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT))
from tools.shorty3_voice import create, wav  # noqa: F401

OUT = ROOT / "output/shorty3_validation/pilote"
TAKES = [
    (0.24, "Il me reste un pour cent de batterie."),
    (3.25, "Et trente secondes pour avouer à ma fille que je lui ai menti."),
    (8.6, "Ce matin, je lui ai dit que je travaillais tard."),
    (13.05, "Que pour son premier concert, ma place resterait vide."),
    (18.42, "J'ai traversé la ville en courant."),
    (22.02, "J'arrive au dernier rang. Elle est déjà sur scène."),
    (27.12, "Je tape quatre mots."),
    (30.02, "Regarde au dernier rang."),
    (34.82, "Le message ne part pas."),
    (39.18, "Et là, juste avant le noir…"),
]


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("--voice", choices=["kokoro", "sapi"], default="kokoro")
    parser.add_argument(
        "--script", type=Path, help="JSON contenant des paires [début, texte]"
    )
    parser.add_argument("--out", type=Path, default=OUT)
    args = parser.parse_args()
    create(
        args.voice,
        json.loads(args.script.read_text("utf-8")) if args.script else TAKES,
        args.out.resolve(),
    )
