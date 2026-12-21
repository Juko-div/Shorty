"""Verify a real title edit on a disposable copy of the engine benchmark."""
import argparse
import json
from pathlib import Path
import tempfile

import av
import numpy as np

from engine_bench import api, inspect_media
from tools.shorty_sdk import LocalProject
from tools.shorty3_mcp import call


def compare(before, after):
    changes = []
    with av.open(str(before)) as a, av.open(str(after)) as b:
        for left, right in zip(a.decode(video=0), b.decode(video=0)):
            delta = np.abs(left.to_ndarray(format="gray").astype("int16")
                           - right.to_ndarray(format="gray"))
            changes.append([delta[100:240].mean(), delta[300:].mean()])
    values = np.array(changes)
    return {"title_mae": float(values[:48, 0].mean()),
            "below_mae": float(values[:, 1].mean()),
            "later_mae": float(values[48:, 0].mean())}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("baseline", type=Path)
    base = parser.parse_args().baseline.resolve()
    root = Path(tempfile.mkdtemp(dir=base))
    path = root / "project.json"
    original = api.load(base / "project.json")
    api.save(path, original)
    project = LocalProject(path)
    title = next(i for i in project.inspect(0, 2)["items"] if i["target"] == "t1")
    args = dict(project=str(path), target=title["target"], revision=0, text="Le dernier pour cent")
    planned = project.set_text("t1", args["text"], 0, dry_run=True)
    assert project.load() == original
    result = call("set-text", args)
    assert not result["isError"] and call("set-text", args)["isError"]
    preview = project.preview(0, 5)
    assert project.preview(0, 5)["cached"]
    edited = project.export(root / "edited.mp4")
    ref = base / "render0.mp4"
    expected = inspect_media(ref)
    actual = inspect_media(edited)
    assert actual["audio"] == expected["audio"]
    assert actual["video"][0] == expected["video"][0] == 120
    quality = compare(ref, edited)
    assert quality["title_mae"] > 1 and max(quality["below_mae"], quality["later_mae"]) < 1
    assert api.main(["restore", str(path), "0", "--revision", "1"]) == 0
    restored = project.export(root / "restored.mp4")
    assert inspect_media(restored) == expected
    report = dict(diff=planned["diff"], quality=quality, preview=preview["outputs"],
                  audio_identical=True, restored_identical=True, edited=edited)
    api.save(root / "proof.json", report)
    print(json.dumps(report))


if __name__ == "__main__":
    main()
