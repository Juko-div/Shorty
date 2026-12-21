"""Import selected, approved source ranges and timed words without editing the old plan."""

import argparse
import json
import os
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from tools.shorty3 import SCHEMA, load, save, sha256, validate


def migrate(plan, project, selection=None):
    from tools.boundary import load_all_words
    from tools.curation import load_curated_plan

    plan = plan.resolve()
    project = project.resolve()
    if project.exists():
        raise FileExistsError(project)
    data = load(plan)
    source = (plan.parent / data["source_path"]).resolve()
    clips, transcript = load_curated_plan(plan, source)
    all_words = load_all_words(transcript)
    items, scenes = [], []
    start = 0.0
    for index in selection or range(1, len(clips) + 1):
        if not 1 <= index <= len(clips):
            raise ValueError(f"Indice de clip invalide {index}")
        clip = clips[index - 1]
        src, end = float(clip["start"]), float(clip["end"])
        duration = end - src
        key = f"scene-{len(items) + 1}"
        scenes.append(
            {
                "id": key,
                "start": start,
                "duration": duration,
                "source_clip": index,
                "intent": clip.get("local_idea"),
                "title": clip.get("hook_title"),
            }
        )
        items.append(
            {
                "id": key,
                "type": "video",
                "media": "original",
                "source_start": src,
                "start": start,
                "duration": duration,
                "audio": not clip.get("visual_only", False),
                "words": [w for w in all_words if src < w["end"] and w["start"] < end],
            }
        )
        start += duration
    try:
        ref = os.path.relpath(source, project.parent)
    except ValueError:
        ref = str(source)
    new = {
        "schema": SCHEMA,
        "revision": 0,
        "output": {"width": 1080, "height": 1920, "fps": 30},
        "brief": {"source_plan": str(plan), "import": "Coupes et mots uniquement"},
        "media": [{"id": "original", "path": ref, "sha256": sha256(source)}],
        "tracks": [{"id": "principal", "items": items}],
        "scenes": scenes,
        "decisions": [
            "Contrôler le recadrage, les incrustations et les raccords avant export."
        ],
    }
    errors, _ = validate(new, project)
    if errors:
        raise ValueError(errors)
    save(project, new)
    return {
        "project": str(project),
        "duration": start,
        "clips": len(items),
        "review": "Revoir les effets, le cadrage, les titres et les sous-titres de l’ancien plan.",
    }


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("plan", type=Path)
    parser.add_argument("project", type=Path)
    parser.add_argument("--clips", nargs="+", type=int)
    args = parser.parse_args()
    print(json.dumps(migrate(args.plan, args.project, args.clips), ensure_ascii=False))
