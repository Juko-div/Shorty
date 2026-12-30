"""Answer the desktop application: one JSON request per line, one JSON answer per line. It stays open between requests.

Every answer comes from the code and the folders of Shorty. A style added to tools/caption_styles, a sound, a font, a colour
table, a video added to input or a clip added to output appears here without any change. The service writes in temp/app,
where it keeps the previews: the engine draws them once, in the background, and « None » means that one is not ready. It also
copies in the videos, sounds and music that the person adds, and keeps the links that they paste.
"""
import csv
import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
from concurrent.futures import ThreadPoolExecutor
from functools import lru_cache, partial
from pathlib import Path
from threading import Lock

HOME = Path(os.environ.get("SHORTY_HOME") or Path(__file__).resolve().parents[1])
TRIALS = "Essais"

PACE, SPOKEN = 0.34, 0.3  # Seconds from one word to the next, and seconds to say one, in a preview.
SIZE = (1080, 1920)
LONGEST = 200  # Letters of a sentence to preview.
WEIGHTS = ("black", "extrabold", "bold", "semibold", "medium", "regular", "roman", "light", "thin", "xthin", "xxthin")


@lru_cache(maxsize=1)
def _files():
    from tools import caption_styles as drawing

    """Name of each font for the subtitle engine, and its file."""
    found = {}
    for path in sorted(drawing.FONTS.iterdir()):
        if path.suffix.lower() in (".ttf", ".otf"):
            found.setdefault(drawing.font((path.name,)).name, path.name)
    return found


def styles():
    """The animated caption styles, in the words of their files."""
    from tools.engine import caption_styles

    return [{"name": name, "description": caption_styles.description(name)} for name in caption_styles.names()]


def captions(style, text, strong=(), scene=None):
    """The real subtitle file of a style for a sentence, with the fonts that it needs. The text stays off the person of the scene."""
    from tools import caption_styles as drawing
    from tools.engine import caption_styles
    from tools.engine.capabilities import node
    from tools.engine.errors import EngineError

    if style not in caption_styles.names():
        raise EngineError("invalid_setting", f"No animated caption style is named « {style} »", setting="style")
    said = str(text)[:LONGEST].split()
    words = [drawing.Word(f"w{rank}", word, rank * PACE, rank * PACE + SPOKEN) for rank, word in enumerate(said)]
    duration = len(words) * PACE + 1.0
    subject = next((item["subject"] for item in _json(_place() / "scenes.json", {}).get("scenes", ()) if item["id"] == scene), ())
    effect = node("captions.animated", style=style, strong=tuple(f"w{rank}" for rank in strong if rank in range(len(words))))
    with tempfile.TemporaryDirectory() as folder:
        file = Path(folder) / "preview.ass"
        inverted = file.with_name("inverted.ass")
        drawing.write(file, inverted, effect, words, SIZE, duration, subject=subject)
        content = file.read_text(encoding="utf-8")
        if inverted.is_file():  # Letters that invert the picture in the clip. The preview shows them in their plain colour.
            content += "".join(line for line in inverted.read_text(encoding="utf-8").splitlines(True) if line.startswith("Dialogue: "))
    names = dict.fromkeys(re.findall(r"\\fn([^\\}]+)", content))
    return {"ass": content, "duration": duration, "fonts": [_files()[name] for name in names if name in _files()]}


def _json(file, otherwise):
    try:
        return json.loads(file.read_text(encoding="utf-8"))
    except (OSError, ValueError):  # Absent, or being written.
        return otherwise


def _campaign(folder):
    """Name of the campaign of a folder of output, or None when it holds trials."""
    profile = _json(folder / ".campaign-profile.json", {})
    run = _json(folder / ".campaign.json", {})
    if not profile and run.get("profile"):
        profile = _json(Path(run["profile"]), {}) or {"name": Path(run["profile"]).stem.replace("_", " ").capitalize()}
    if not profile or str(profile.get("id", "")).startswith("test-"):
        return None
    return profile.get("name") or folder.name


def _hidden(file, folder):
    """Copies, sources, leftovers of the tests and renders in progress are not clips."""
    return file.name.startswith(".") or any(part.startswith((".", "tmp", "preview-")) or part in ("media", "temp", "maquette_studio")
               for part in file.relative_to(folder.parent).parts[:-1])


def _listed(folder):
    """Titles and captions to post, by clip."""
    entries = _json(folder / ".manifests" / "captions_ready_to_post.json", [])
    return {item.get("slug"): item for item in entries if isinstance(item, dict)}


def _family(file):
    """The original clip of a corrected version, and its number. See tools/commands/clip.py."""
    found = re.fullmatch(r"(.+)_v(\d+)", file.stem)
    if file.parent.name == "corrections" and found:
        return file.parent.parent / f"{found[1]}.mp4", int(found[2])
    return file, 1


def _correctable(file):
    """Whether « clip edit » can start from the montage of a clip: it is there, and its effects still exist."""
    from tools.manifest import get_montage_path

    try:
        path = get_montage_path(file)
        return _readable(path, path.stat().st_mtime_ns)
    except OSError:
        return False


@lru_cache(maxsize=None)
def _readable(path, _changed):
    from tools.engine.errors import EngineError
    from tools.engine.montage import Montage

    try:
        Montage.from_json(json.dumps(_json(path, {})["montage"]))
        return True
    except (EngineError, KeyError, TypeError, ValueError):
        return False


def outputs(output=None):
    """Every clip of output, the newest first. The versions of a clip are together, and so are the campaigns."""
    output, clips, seen = Path(output or HOME / "output"), {}, set()
    folders = [(folder, _campaign(folder)) for folder in sorted(output.iterdir()) if folder.is_dir()] if output.is_dir() else []
    for folder, campaign in sorted(folders, key=lambda item: item[1] is None):  # The campaigns first: a copy keeps their titles.
        pattern = "source_*/clips/**/*.mp4" if campaign else "**/*.mp4"
        titles = {}
        for file in sorted(folder.glob(pattern)):
            if _hidden(file, folder):
                continue
            try:
                state = file.stat()
            except OSError:  # Removed since.
                continue
            if (state.st_dev, state.st_ino) in seen:  # A delivery folder holds links to the same files.
                continue
            seen.add((state.st_dev, state.st_ino))
            first, number = _family(file)
            for place in (file.parent, first.parent):
                titles.setdefault(place, _listed(place))
            entry = titles[file.parent].get(file.stem) or titles[first.parent].get(first.stem) or {}
            clip = clips.setdefault(first, {"campaign": campaign or TRIALS, "trial": campaign is None, "versions": []})
            clip["versions"].append({
                "number": number, "file": file.relative_to(output.parent).as_posix(), "date": state.st_mtime,
                "title": entry.get("title") or file.stem.replace("_", " "), "caption": entry.get("caption") or "",
                "montage": _correctable(file),
                **_picture(file, state)})
    for first, clip in clips.items():
        clip["versions"].sort(key=lambda version: -version["number"])
        clip["id"] = hashlib.sha1(first.relative_to(output.parent).as_posix().encode()).hexdigest()[:12]
    return sorted(clips.values(), key=lambda clip: -max(version["date"] for version in clip["versions"]))


def sources():
    """Every video to edit, the newest first, with its folder or its campaign: those of « shorty.py list », and those that
    a campaign keeps beside its profile."""
    from tools.source_files import iter_local_videos

    found, roots = [], {HOME / "input": "", HOME / "experiments" / "inputs": ""}
    for profile in sorted((HOME / "campaigns").glob("*/profile.json")):
        roots[profile.parent / "input"] = _json(profile, {}).get("name") or profile.parent.name
    for root, campaign in roots.items():
        for file in iter_local_videos(root) if root.is_dir() else ():
            if re.search(r"\.f\d+$", file.stem):  # Half of a download: the image or the sound alone.
                continue
            try:
                state = file.stat()
            except OSError:  # Removed since.
                continue
            inside = file.relative_to(root).parts[:-1]
            found.append({
                "id": hashlib.sha1(file.relative_to(HOME).as_posix().encode()).hexdigest()[:12],
                "file": file.relative_to(HOME).as_posix(), "title": re.sub(r"[_\s]+", " ", file.stem).strip(),
                "folder": campaign or (inside[0] if inside else ""), "trial": root.name == "inputs", "date": state.st_mtime,
                "bytes": state.st_size, **_picture(file, state, whole=True)})
    return sorted(found, key=lambda source: -source["date"])


_workers, _lock, _turn = ThreadPoolExecutor(2), Lock(), [0]
_asked = {}  # What is prepared in the background: when it was last asked and how to do it, then None once it has begun.


def _later(key, prepare):
    """Prepare something once. The page that is open goes first, from its top: it asks again until it has everything."""
    with _lock:
        if key not in _asked:
            _workers.submit(_next)
        if _asked.get(key, True):
            _asked[key] = (_turn[0], prepare)


def _next():
    with _lock:
        key = max((key for key, waiting in _asked.items() if waiting), key=lambda key: _asked[key][0])
        prepare, _asked[key] = _asked[key][1], None
    prepare(key)


def _place():
    return HOME / "temp" / "app"


def _ready(about, prepare):
    """What is kept in temp/app about something, and its key. The first time, « prepare » is called in the background."""
    key = hashlib.sha1("|".join(map(str, about)).encode()).hexdigest()[:20]
    known = _json(_place() / f"{key}.json", None)
    if known is None:
        _later(key, prepare)
    return key, known


def _keep(key, facts):
    """Write the facts whole, and last: the pictures of the key are there when they appear."""
    _place().mkdir(parents=True, exist_ok=True)
    draft = _place() / f"{key}.draft"
    draft.write_text(json.dumps(facts), encoding="utf-8")
    draft.replace(_place() / f"{key}.json")


def _save(picture, name, quality=80):
    _place().mkdir(parents=True, exist_ok=True)
    picture.convert("RGB").save(_place() / f"{name}.webp", "WEBP", quality=quality)


def _state(file):
    state = file.stat()
    return file.resolve(), state.st_size, state.st_mtime_ns


def _picture(file, state, whole=False):
    """The small picture of a video, its duration, colour and size."""
    key, known = _ready((file.resolve(), state.st_size, state.st_mtime_ns), partial(_prepare, file, whole))
    return {**known, "picture": f"temp/app/{key}.webp"} if known else {"picture": None, "duration": None, "tint": [70, 70, 70]}


def _frame(file, part, most=1e9):
    """An upright picture of a video, its moment and the duration. The moment is a part of the duration, or « most » seconds."""
    import av

    with av.open(str(file)) as video:
        duration = float(video.duration / av.time_base)
        video.streams.video[0].thread_type = "SLICE"
        video.seek(int(min(most, duration * part) * av.time_base))
        frame = next(video.decode(video=0))
        picture = frame.to_image()
        if frame.rotation % 360:  # A phone films upright and writes the angle beside the image.
            picture = picture.rotate(frame.rotation, expand=True)
        return picture, float(frame.time or 0), duration


def _prepare(file, whole, key):
    """A clip fills a vertical picture, a source keeps its shape. An unfinished video cannot be read: its file changes when it ends, and it is asked again."""
    import av
    from PIL import ImageOps

    try:
        picture, _, duration = _frame(file, 0.3, 20.0 if whole else 4.0)
    except (av.error.FFmpegError, StopIteration, TypeError, OSError):
        return
    data = picture.convert("RGB").resize((24, 42)).tobytes()
    pixels = sorted((pixel for pixel in zip(*[iter(data)] * 3) if max(pixel) > 40), key=lambda pixel: min(pixel) - max(pixel))
    vivid = pixels[:max(1, len(pixels) // 3)] or [(70, 70, 70)]
    _save(ImageOps.contain(picture, (640, 480)) if whole else ImageOps.fit(picture, (360, 640)), key)
    _keep(key, {"duration": round(duration, 1), "size": picture.size, "tint": [sum(pixel[side] for pixel in vivid) // len(vivid) for side in range(3)]})


def scenes():
    """Three moments of the videos of the user, with a person when there is one. The other previews are drawn on them.
    They stay the same until one of the videos goes away."""
    kept, videos = _json(_place() / "scenes.json", None), sources()
    if kept and all((HOME / scene["file"]).is_file() for scene in kept["scenes"]) and (len(kept["scenes"]) == 3 or kept["among"] == len(videos)):
        return kept["scenes"]
    _later("scenes", partial(_choose_scenes, videos))
    return None


def _choose_scenes(videos, key):
    """Look at one video of each folder first, then at the others. A face that is neither far nor too close is preferred."""
    import av

    first = {source["folder"]: source["file"] for source in reversed(videos)}.values()
    names, good, others = list(dict.fromkeys([*first, *(source["file"] for source in videos)]))[:16], [], []
    for name in names:
        try:
            for part in (0.3, 0.6):
                picture, time, _ = _frame(HOME / name, part)
                if picture.width < picture.height * 1.2:
                    break
                face = _face(picture)
                (good if face and 0.15 < face[1] < 0.6 else others).append((name, time, picture, face[0] if face else 0.5, face[2] if face else 99))
                if good and good[-1][0] == name:
                    break
        except (av.error.FFmpegError, StopIteration, TypeError, OSError):
            continue
        if len(good) == 3:
            break
    spare = {item[0]: item for item in others if item[0] not in {kept[0] for kept in good}}.values()
    chosen = sorted([*good, *spare][:3], key=lambda item: item[4])  # Somebody alone first: a frame is easier to judge.
    _keep(key, {"among": len(videos), "scenes": [_scene(*item[:4]) for item in chosen]})
    with _lock:
        del _asked[key]


def _face(picture):
    """Middle of the largest face and its height, in parts of the picture, then how many faces there are. None without a face."""
    import numpy

    from tools.reframer import _get_yunet_detector

    small = picture.convert("RGB").resize((640, round(640 * picture.height / picture.width)))
    model = Path(__file__).resolve().parents[1] / "models" / "face_detection_yunet_2023mar.onnx"
    found = _get_yunet_detector(str(model), *small.size).detect(numpy.asarray(small)[..., ::-1].copy())[1]
    faces = [face for face in (found if found is not None else ()) if face[14] > 0.6]
    face = max(faces, key=lambda face: face[3], default=None)
    return None if face is None else (float(face[0] + face[2] / 2) / small.width, float(face[3]) / small.height, len(faces))


def _scene(name, time, picture, middle):
    """Keep a moment wide for the colours, and vertical for the captions, with what the engine sees in it."""
    import numpy
    from PIL import ImageOps

    from tools.decide.picture import brightness, edges, people

    key = hashlib.sha1(f"{name}|{time}".encode()).hexdigest()[:20]
    wide = picture.height * 9 / 16
    left = max(0, min(picture.width - wide, middle * picture.width - wide / 2))
    tall = picture.crop((round(left), 0, round(left + wide), picture.height)).convert("RGB")
    seen = numpy.asarray(tall.resize((270, 480)))[None]
    _save(ImageOps.fit(picture, (1280, 720)), f"{key}_wide", 86)
    _save(tall.resize((540, 960)), f"{key}_tall", 84)
    return {"id": key, "file": name, "time": round(time, 3), "size": picture.size, "wide": f"temp/app/{key}_wide.webp",
            "tall": f"temp/app/{key}_tall.webp", "subject": [(0.0, *next(people(seen)), brightness(seen[0]), edges(seen[0]))]}


def fonts():
    """Every font, by family, the heaviest first and the upright ones before the others."""
    from PIL import ImageFont

    from tools import caption_styles as drawing

    families = {}
    for path in sorted(drawing.FONTS.iterdir()):
        if path.suffix.lower() in (".ttf", ".otf"):
            try:
                family, style = ImageFont.truetype(str(path), 20).getname()
            except OSError:  # Not a font, or a damaged one.
                continue
            style = re.sub(r"^\d+ ", "", style or "Regular")
            family = re.sub(rf" {re.escape(style)}$", "", family or path.stem)
            families.setdefault(family, {}).setdefault(style, path.name)

    def weight(style):
        words = style.lower().split()
        return "italic" in words, next((rank for rank, name in enumerate(WEIGHTS) if name in words), WEIGHTS.index("regular"))

    return [{"family": family, "styles": [{"name": style, "file": f"assets/fonts/{files[style]}"} for style in sorted(files, key=weight)]}
            for family, files in sorted(families.items(), key=lambda item: item[0].lower())]


def sounds():
    """The sounds that a montage can place on a word, by the name that it uses."""
    from tools.engine import library

    library.sounds.cache_clear()  # The list can have changed since the service started.
    return [{"name": name, "file": f"assets/audio/{sound['file']}", "duration": sound["duration"], "hit": sound["hit"], "use": sound["use"],
             "wave": _heard(HOME / "assets" / "audio" / sound["file"])["wave"]}
            for name, sound in library.sounds().items() if (HOME / "assets" / "audio" / sound["file"]).is_file()]


def music():
    """The music of the user, with the use that its catalogue gives."""
    folder = HOME / "assets" / "music"
    try:
        with open(folder / "Catalogue.csv", encoding="utf-8-sig", newline="") as catalogue:
            uses = {row.get("Fichier"): row.get("Usage") or "" for row in csv.DictReader(catalogue, delimiter=";")}
    except OSError:
        uses = {}
    files = [file for file in sorted(folder.rglob("*")) if file.suffix.lower() in (".mp3", ".m4a", ".wav", ".flac", ".ogg")] if folder.is_dir() else []
    names = {file: file.relative_to(folder).as_posix() for file in files}
    return [{"name": file.stem, "file": f"assets/music/{name}", "uses": [use for use in uses.get(name, "").split(" / ") if use],
             **_heard(file, 150)} for file, name in names.items() if not name.startswith("references/")]


def _heard(file, bars=None):
    """Duration and shape of a sound."""
    _, known = _ready((*_state(file), "wave"), partial(_listen, file, bars))
    return known or {"duration": None, "wave": None}


def _listen(file, bars, key):
    """The peaks of a short sound. For music, the usual level: it shows the parts better."""
    import numpy

    from tools.ffmpeg import get_ffmpeg_exe

    heard = subprocess.run([get_ffmpeg_exe(), "-v", "error", "-nostdin", "-i", str(file), "-vn", "-ac", "1", "-ar", "8000", "-f", "s16le", "-"],
                           capture_output=True).stdout
    level = numpy.abs(numpy.frombuffer(heard or bytes(16000), "int16").astype("float32"))
    seconds = len(level) / 8000
    parts = numpy.array_split(level, bars or max(6, min(120, round(seconds * 40))))
    shape = numpy.array([(numpy.sqrt((part ** 2).mean()) if bars else part.max()) if len(part) else 0 for part in parts])
    shape = (shape / max(1.0, float(shape.max()))) ** (1.4 if bars else 0.7)
    _keep(key, {"duration": round(seconds, 2), "wave": [int(value * 99) for value in shape]})


def colours():
    """The ready looks of the engine, and every colour table of the folders of Shorty, applied to the scenes."""
    from tools.engine.capabilities.image_color import LOOKS

    shown = scenes()
    tables = sorted(file for folder in ("input", "assets", "campaigns") for file in (HOME / folder).rglob("*.cube"))
    found = [(name, {"look": name}, (values,)) for name, values in LOOKS.items()]
    found += [(file.stem, {"lut": file.relative_to(HOME).as_posix()}, _state(file)) for file in tables]
    looks = []
    for name, color, about in found:
        key, known = _ready(("colour", *about, *(scene["id"] for scene in shown)), partial(_colour, color, shown)) if shown else ("", None)
        looks.append({"name": name, "color": color, "problem": (known or {}).get("problem"),
                      "pictures": [f"temp/app/{key}_{rank}" for rank in range(len(shown))] if known and "problem" not in known else None})
    return {"scenes": shown, "looks": looks}


def _colour(color, shown, key):
    """The filters of the engine, on every scene at once: a table is long to read."""
    from PIL import Image

    from tools.decide.extras import colors
    from tools.engine.graph import Graph
    from tools.ffmpeg import run_ffmpeg

    with tempfile.TemporaryDirectory() as folder:
        before, after = Path(folder) / "before.png", Path(folder) / "after.png"
        pile = Image.new("RGB", (1280, 720 * len(shown)))
        for rank, scene in enumerate(shown):
            pile.paste(Image.open(HOME / scene["wide"]), (0, 720 * rank))
        pile.save(before)
        try:
            graph = Graph(before)
            graph.image("scale=out_color_matrix=bt709,format=yuv420p")  # As in a video.
            for effect in colors({**color, "lut": str(HOME / color["lut"])} if "lut" in color else color):
                effect.compile(graph)
            graph.image("scale=in_color_matrix=bt709,format=rgb24")
            result = graph.video
            run_ffmpeg(["-y", *graph.inputs, "-filter_complex", graph.picture_text, "-map", result, "-frames:v", "1", after])
        except (ValueError, RuntimeError) as error:  # A table that FFmpeg cannot read.
            return _keep(key, {"problem": str(error)})
        with Image.open(after) as painted:
            for rank in range(len(shown)):
                picture = painted.crop((0, 720 * rank, 1280, 720 * rank + 720))
                _save(picture, f"{key}_{rank}", 84)
                _save(picture.resize((400, 225)), f"{key}_{rank}_small")
    _keep(key, {"pictures": len(shown)})


def frames():
    """The windows of the engine, around the person of the first scene."""
    from tools.engine.windows import WINDOWS

    shown, found = scenes(), []
    for name, window in WINDOWS.items():
        key, known = _ready(("frame", name, window, shown[0]["id"]), partial(_window, name, shown[0])) if shown else ("", None)
        found.append({"name": name, "description": window.help, "picture": f"temp/app/{key}.webp" if known is not None else None})
    return found


def _window(name, scene, key):
    from PIL import Image

    from tools.decide import windows
    from tools.engine.montage import Montage
    from tools.render import preview

    source, start = str(HOME / scene["file"]), scene["time"]
    chosen, _ = windows.choose(name, source, start, start + 2, *scene["size"])
    with tempfile.TemporaryDirectory() as folder:
        drawn, = preview(Montage(source, start, 1.0, (chosen,)), Path(folder), (0.0,))
        with Image.open(drawn) as picture:
            _save(picture.resize((432, 768)), key, 84)
    _keep(key, {})


def add(kind, files):
    """Copy files of the person into Shorty, in the background. « added » follows the batch by its number."""
    from tools import library_files

    return library_files.start(kind, files, HOME)


def added(number):
    from tools import library_files

    return library_files.progress(number)


def campaigns():
    """The page « Campaigns »: the clips of each one, their posts and their links."""
    from tools import app_campaigns, publication_views

    return app_campaigns.campaigns(HOME, outputs(), publication_views.load(HOME))


_moves, _mover, _reader = [], ThreadPoolExecutor(1), ThreadPoolExecutor(1)  # Reading the views must not delay a post.


def rhythm(campaign, account, minutes):
    """The hours that a rhythm would give to what has not left. Nothing moves before « steer »."""
    from tools import app_campaigns, publication_steer

    return publication_steer.proposal(app_campaigns.folders(HOME)[campaign][1], account, minutes)


def after_pause(campaign, account=None):
    """The hours that would end a pause. Nothing moves before « resume »."""
    from tools import app_campaigns, publication_steer

    return publication_steer.after_pause(app_campaigns.folders(HOME)[campaign][1], account)


def _batch(campaign, name, *arguments):
    """Move posts in the background: Schedchie takes a few seconds for each. « steered » follows the batch by its number."""
    from tools import app_campaigns, publication_steer

    folder, batch = app_campaigns.folders(HOME)[campaign][1], {"done": [], "refused": [], "over": False}

    def run():
        try:
            batch["refused"] = getattr(publication_steer, name)(folder, *arguments, batch["done"].append)
        except Exception as error:  # The page must not wait for ever.
            batch["refused"] = [{"key": None, "why": "error", "message": f"{type(error).__name__} : {error}"}]
        batch["over"] = True

    _moves.append(batch)
    _mover.submit(run)
    return len(_moves) - 1


def steer(campaign, moves, rhythm=None):
    return _batch(campaign, "steer", moves, rhythm)


def pause(campaign, account=None):
    return _batch(campaign, "pause", account)


def resume(campaign, moves, account=None):
    return _batch(campaign, "resume", moves, account)


def views(campaign):
    """Read the views again if they are old enough. « steered » follows it by its number, and then says when to ask next."""
    from tools import app_campaigns, publication_send, publication_views, publication_watch
    from tools.publication import PlanError, read_registry

    folders, batch = app_campaigns.folders(HOME), {"next": None, "over": False}

    def posts(name):
        try:
            return read_registry(folders[name][1])
        except PlanError:  # The page says it.
            return []

    def run():
        try:
            batch["next"] = publication_views.read(HOME, posts(campaign), lambda account: publication_watch.expects_link(account, publication_send.now()),
                                                   [entry for name in folders for entry in posts(name)])
        except Exception:  # The page keeps the figures it has and asks again later.
            batch["next"] = 600
        batch["over"] = True

    _moves.append(batch)
    _reader.submit(run)
    return len(_moves) - 1


_rewards = ThreadPoolExecutor(3)  # A sign-in waits for the user: it must not hold the rest.


def _aside(work):
    """What asks Content Rewards. « steered » follows it by its number: {"result", "error", "over"}."""
    batch = {"result": None, "error": None, "over": False}

    def run():
        try:
            batch["result"] = work()
        except Exception as error:  # The page must not wait for ever.
            batch["error"] = str(error) or type(error).__name__
        batch["over"] = True

    _moves.append(batch)
    _rewards.submit(run)
    return len(_moves) - 1


def rewards_connect():
    """Open the page of Content Rewards. The user signs in there."""
    from tools import rewards_account

    return _aside(rewards_account.connect)


def rewards_disconnect():
    from tools import rewards_account

    return _aside(rewards_account.disconnect)


def rewards_choices(campaign):
    """The campaigns of Content Rewards where this one may be submitted."""
    from tools import app_campaigns, auto_submission

    name = app_campaigns.folders(HOME)[campaign][0]
    return _aside(lambda: auto_submission.choices(name))


def rewards_on(campaign, target):
    from tools import app_campaigns, auto_submission

    folder = app_campaigns.folders(HOME)[campaign][1]
    return _aside(lambda: auto_submission.turn_on(folder, target))


def rewards_off(campaign):
    from tools import app_campaigns, auto_submission

    return auto_submission.turn_off(app_campaigns.folders(HOME)[campaign][1])


def steered(number):
    return _moves[number]


REQUESTS = {"styles": styles, "captions": captions, "outputs": outputs, "sources": sources, "scenes": scenes, "fonts": fonts,
            "sounds": sounds, "music": music, "colours": colours, "frames": frames, "add": add, "added": added,
            "campaigns": campaigns, "rhythm": rhythm,
            "steer": steer, "pause": pause, "after_pause": after_pause, "resume": resume, "views": views, "steered": steered,
            "rewards_connect": rewards_connect, "rewards_disconnect": rewards_disconnect, "rewards_choices": rewards_choices, "rewards_on": rewards_on, "rewards_off": rewards_off}


def answer(line):
    try:
        request, _turn[0] = json.loads(line), _turn[0] + 1
        return {"resultat": REQUESTS[request.pop("demande")](**request)}
    except Exception as error:  # The application shows the reason, and the service stays open.
        return {"erreur": f"{type(error).__name__} : {error}"}


def main():
    os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")  # NumPy keeps a large buffer per thread: 258 MB instead of 32 for these small pictures.
    for stream in (sys.stdin, sys.stdout):
        stream.reconfigure(encoding="utf-8")
    answers, sys.stdout = sys.stdout, sys.stderr  # The engine sometimes prints what it does: only answers go to the application.
    for line in sys.stdin:
        print(json.dumps(answer(line), ensure_ascii=False), file=answers, flush=True)
    _workers.shutdown(cancel_futures=True)


if __name__ == "__main__":
    main()
