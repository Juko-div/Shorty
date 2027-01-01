"""Lire, vérifier et corriger un clip déjà rendu. Les mêmes actions servent la CLI et le serveur MCP."""
from dataclasses import replace
import hashlib
import json
import re
import shutil
import sys
import time
import traceback
from contextlib import redirect_stdout
from functools import cached_property
from pathlib import Path
from uuid import uuid4

from filelock import FileLock

from config import DEFAULT_TEMP_DIR
from tools.decide.widen import widen
from tools.decide.picture import complete
from tools.engine.capabilities import files_of
from tools.engine.corrections import PASSAGES, correct, named, settings_of
from tools.engine.errors import EngineError
from tools.engine.pieces import pauses
from tools.engine.settings import finite
from tools.manifest import get_cached_file_digest, get_manifest_path, get_montage_path, load_montage, save_montage, write_export_manifest, write_json

FOLDER = "corrections"  # À côté du clip : la campagne et son contrôle ne lisent que le dossier des clips.
MOST_PICTURES = 8
CUTS = (*PASSAGES, "move-cut")


def show(clip):
    """Montage d'un clip : mots, effets, réglages. Les temps des mots sont ceux de la vidéo source."""
    montage, _ = load_montage(clip)
    title = next((item.text for item in montage.nodes if item.type == "overlay.title"), None)
    heard = {word["id"] for word in montage.clock.words} if montage.pieces else {
        word["id"] for word in montage.words if word["end"] >= montage.start and word["start"] <= montage.end}
    return {
        "clip": str(Path(clip).resolve()), "source": montage.source, "start": montage.start, "end": montage.end,
        "duration": round(montage.duration, 3), "analysed": list(montage.known) if montage.known else None, "title": title,
        **({"pieces": [list(piece) for piece in montage.pieces]} if montage.pieces else {}), "pauses": pauses(montage),
        "effects": [{"effect": name, "settings": _readable(item)} for name, item in named(montage).items()],
        "words": {"columns": ["id", "text", "start", "end", "in_clip"],
                  "rows": [[word["id"], word["text"], word["start"], word["end"], word["id"] in heard] for word in montage.words]},
        "clock": "start, end, pieces and words: seconds of the source. Moments, pauses, excerpts and instants: seconds of the clip.",
        "versions": [str(path) for path in _versions(clip)],
    }


def _readable(effect):
    """Réglages d'un effet, sans recopier les mots, déjà listés avec leur identifiant."""
    return settings_of(effect)


def preview(clip, edits=None, start=None, duration=None, at=None, source=None):
    """Images aux moments touchés par les corrections, ou court extrait avec le son. Ne crée aucune version.

    « source » met à côté l'image d'origine avec le cadre dessiné. C'est le cas d'office pour un « reframe ».
    """
    from tools.render import preview as draw

    montage, choices = load_montage(clip)
    result, _ = _corrected(montage, choices, edits) if edits else (None, None)
    if result:
        montage = result.montage
    _files_exist(montage)
    excerpt, moments = None, ()
    if start is not None or duration is not None:
        begin = 0.0 if start is None else start
        length = min(4.0 if duration is None else duration, montage.duration - begin)
        if begin < 0 or length <= 0:
            raise EngineError("invalid_cut", f"L'extrait sort du clip, qui dure {montage.duration:.3f} s", allowed=[0, montage.duration])
        excerpt = (begin, length)
    else:
        moments = result.moments if result else ()
        if at is not None:
            if not isinstance(at, (list, tuple)) or not at or not all(finite(time) and 0 <= time < montage.duration for time in at):
                raise EngineError("invalid_cut", f"« at » : liste d'instants entre 0 et {montage.duration:.3f} s", allowed=[0, montage.duration])
            moments = tuple(sorted({round(min(time, max(0.0, montage.duration - 0.1)), 2) for time in at}))
        moments = moments or tuple(round(montage.duration * part, 2) for part in (0.1, 0.5, 0.9))
        if len(moments) > MOST_PICTURES:
            step = (len(moments) - 1) / (MOST_PICTURES - 1)
            moments = tuple(moments[round(index * step)] for index in range(MOST_PICTURES))
    if source is None:
        source = any(isinstance(item, dict) and item.get("action") == "reframe" for item in edits or ())
    folder = DEFAULT_TEMP_DIR / "clip_previews" / uuid4().hex[:12]
    folder.mkdir(parents=True)
    try:
        files = draw(montage, folder, moments, excerpt)
        if source and not excerpt:
            from tools import source_view

            files = source_view.draw(montage, files, moments)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return {"clip": str(Path(clip).resolve()), "duration": round(montage.duration, 3), "files": [str(path.resolve()) for path in files],
            **({"excerpt": list(excerpt)} if excerpt else {"moments": list(moments)}), **_notes(result)}


def edit(clip, edits):
    """Rend une nouvelle version corrigée. L'ancien clip reste en place."""
    from tools.render import render

    began, clip = time.perf_counter(), Path(clip).resolve()
    montage, choices = load_montage(clip)
    result, choices = _corrected(montage, choices, edits)
    _files_exist(result.montage)
    output, claim = _next_version(clip)
    try:
        render(result.montage, output, DEFAULT_TEMP_DIR)
        save_montage(output, result.montage, choices)
        warnings = _write_manifest(clip, output, result.montage, edits)
    except BaseException:
        for path in (output, get_montage_path(output), get_manifest_path(output)):
            path.unlink(missing_ok=True)
        raise
    finally:
        claim.unlink(missing_ok=True)
    return {"clip": str(output), "corrects": str(clip), "start": result.montage.start, "end": result.montage.end,
            "duration": round(result.montage.duration, 3), "moments": list(result.moments), **_notes(result, warnings),
            "seconds": round(time.perf_counter() - began, 1)}


class _Camera:
    """The source, opened only for a correction that asks for it."""

    def __init__(self, montage, choices):
        self.montage, self.choices = montage, choices

    @cached_property
    def _camera(self):
        from tools.decide.framing import Camera
        from tools.ffmpeg import get_video_metadata

        size = get_video_metadata(self.montage.source)
        return Camera(self.montage.source, (size["width"], size["height"]), self.choices["mode"])

    @property
    def size(self):
        return self._camera.size

    def choose(self, start, end):
        return self._camera.choose(start, end)


def _corrected(montage, choices, edits):
    kept = [choices]

    def longer(before, start, end):
        wider, kept[0], warnings = widen(before, start, end, kept[0])
        return wider, warnings

    result = correct(montage, _numbered(montage, edits), longer, _Camera(montage, choices))
    return replace(result, montage=complete(result.montage)), kept[0]


def _numbered(montage, edits):
    """Remplace le numéro d'un plan par ses instants. Les numéros sont ceux du clip donné, même après une autre correction."""
    from tools.source_view import spans

    if not isinstance(edits, list) or not any(isinstance(item, dict) and ("shot" in item or _at_a_shot(item)) for item in edits):
        return edits
    limits, edits = spans(montage), _shots_first(edits)
    return [_timed(item, limits) if isinstance(item, dict) else item for item in edits]


def _shots_first(edits):
    """Un plan se recadre avant toute coupe, et se retire avec les autres passages : son numéro désigne toujours le bon plan."""
    def action(item):
        return item.get("action") if isinstance(item, dict) else None

    first = next((index for index, item in enumerate(edits) if action(item) in CUTS), len(edits))
    early = [item for item in edits[first:] if action(item) == "reframe" and "shot" in item]
    found = [*edits[:first], *early, *(item for item in edits[first:] if item not in early)]
    cut = broken = False
    for item in found:
        broken |= cut and action(item) not in PASSAGES or action(item) == "move-cut"
        cut |= action(item) in CUTS
        if broken and action(item) in PASSAGES and ("shot" in item or _at_a_shot(item)):
            raise EngineError("invalid_edit", "Un numéro de plan se compte sur le clip donné : mettre ces passages à la suite, avant les autres corrections")
    return found


def _at_a_shot(item):
    return isinstance(item.get("at"), dict) and set(item["at"]) == {"shot"}


def _timed(item, limits):
    def moments(asked):
        numbers = asked if isinstance(asked, list) and item["action"] != "reframe" else [asked]
        if not numbers or any(type(number) is not int or not 1 <= number <= len(limits) for number in numbers):
            raise EngineError("invalid_edit", f"{item['action']} : « shot » va de 1 à {len(limits)}", allowed=[1, len(limits)])
        return {"start": limits[min(numbers) - 1][0], "end": limits[max(numbers) - 1][1]}

    if item.get("action") == "place-passage" and _at_a_shot(item):
        item = {**item, "at": moments(item["at"]["shot"])["start"]}
    if item.get("action") not in ("reframe", *PASSAGES) or "shot" not in item:
        return item
    if {"start", "end", "pause", "source"} & set(item):
        raise EngineError("invalid_edit", f"{item['action']} : « shot » va seul, sans start ni end")
    return {**{key: value for key, value in item.items() if key != "shot"}, **moments(item["shot"])}


def board(clip):
    """Une seule image pour tous les plans, le cadre dessiné sur la source, et l'essentiel du clip en quelques lignes."""
    from tools import source_view

    montage, _ = load_montage(clip)
    path = DEFAULT_TEMP_DIR / "clip_boards" / f"{Path(clip).stem}_{uuid4().hex[:6]}.jpg"
    path.parent.mkdir(parents=True, exist_ok=True)
    source_view.board(montage, path)
    said, last, placed = [], None, montage.placed()
    for word in placed.words:
        if word["end"] < placed.start or word["start"] > placed.start + placed.duration:
            continue
        moment = max(0.0, word["start"] - placed.start)
        if last is None or moment - last >= 2:  # Un repère de temps toutes les deux secondes suffit.
            said.append(f"[{moment:.1f} {word['id']}]")
            last = moment
        said.append(word["text"])
    title = next((item.text for item in montage.nodes if item.type == "overlay.title"), None)
    effects = ", ".join(name for name in named(montage) if not name.startswith("frame."))
    return "\n".join((f"clip : {Path(clip).resolve()}", f"durée : {montage.duration:.1f} s, source " + " + ".join(f"{start:.2f} à {end:.2f}" for start, end in montage.pieces or ((montage.start, montage.end),)),
                      f"titre : {title or 'aucun'}", f"effets : {effects or 'aucun'}", f"planche : {path.resolve()}",
                      "silences : " + (", ".join(f"{one['seconds']:.1f} s à {one['at']:.1f} après {one['after']}" for one in pauses(montage)) or "aucun"),
                      "texte : " + (" ".join(said) or "non écouté")))


def _notes(result, more=()):
    """Ce que l'auteur doit savoir. Rien quand tout est simple."""
    lost, warnings = ([dict(item) for item in result.lost], [*result.warnings, *more]) if result else ([], [])
    return {**({"lost": lost} if lost else {}), **({"warnings": warnings} if warnings else {})}


def _files_exist(montage):
    for name, item in named(montage).items():
        for file in files_of(item):
            if not Path(file).exists():
                raise EngineError("missing_file", f"{name} : fichier introuvable : {file}", effect=name, file=file)


def _family(clip):
    """Dossier des corrections et nom du clip d'origine. Corriger une correction reste dans la même série."""
    clip = Path(clip).resolve()
    numbered = re.fullmatch(r"(.+)_v\d+", clip.stem)
    if clip.parent.name == FOLDER and numbered:
        return clip.parent, numbered[1]
    return clip.parent / FOLDER, clip.stem


def _versions(clip):
    folder, stem = _family(clip)
    numbers = {int(found[1]): path for path in folder.glob("*.mp4")
               if (found := re.fullmatch(re.escape(stem) + r"_v(\d+)", path.stem))}
    return [numbers[number] for number in sorted(numbers)]


def _next_version(clip):
    """Réserve un nom libre, même si deux corrections partent en même temps."""
    folder, stem = _family(clip)
    (folder / ".manifests").mkdir(parents=True, exist_ok=True)
    number = 2
    while True:
        output = folder / f"{stem}_v{number}.mp4"
        claim = folder / ".manifests" / f"{output.name}.claim"
        number += 1
        if output.exists():
            continue
        try:
            claim.touch(exist_ok=False)
        except FileExistsError:
            continue
        if not output.exists():
            return output, claim
        claim.unlink()


def _write_manifest(clip, output, montage, edits):
    """Manifeste et légende de la version, repris de ceux du clip d'origine. Retourne ce qui reste à vérifier."""
    path = get_manifest_path(clip, create=False)
    parent = json.loads(path.read_text(encoding="utf-8")) if path.is_file() else {}
    source = json.loads(get_montage_path(output).read_text(encoding="utf-8"))["source"]
    title = next((item.text for item in montage.nodes if item.type == "overlay.title"), None)
    # A colour table or a logo can change under the same name.
    files = sorted({file for item in named(montage).values() for file in files_of(item) if Path(file).is_file()})
    text = montage.to_json() + "".join(get_cached_file_digest(file) for file in files)
    identity = {
        "identity_hash": hashlib.sha256((source["sha256"] + text).encode("utf-8")).hexdigest(), "source": source,
        "clip": {**parent.get("clip", {}), "start": round(montage.start, 3), "end": round(montage.end, 3), "hook_title": title or ""},
        "render_params": parent.get("render_params", {}), "assets": parent.get("assets", {})}
    metadata = {key: value for key, value in parent.get("metadata", {}).items() if key not in ("preparation_hash", "request_hash")}
    old, metadata = metadata.get("title"), {**metadata, "slug": output.stem, "title": title or metadata.get("title")}
    write_export_manifest(output, identity, {**metadata, "corrects": clip.name, "edits": edits})
    if not metadata.get("caption"):
        return []
    # Le contrôle qualité et la publication lisent les légendes d'un dossier dans ce fichier.
    listed = output.parent / ".manifests" / "captions_ready_to_post.json"
    entry = {"index": metadata.get("index"), "slug": output.stem, "title": metadata["title"], "file": str(output),
             "caption": metadata["caption"]}
    try:
        with FileLock(str(listed.with_suffix(".lock")), timeout=30):  # Deux corrections peuvent finir ensemble.
            entries = json.loads(listed.read_text(encoding="utf-8")) if listed.is_file() else []
            write_json(listed, [*(item for item in entries if item.get("slug") != output.stem), entry])
    except (OSError, ValueError) as error:  # Le clip est bon : il reste.
        return [f"The caption was not listed in {listed.name}: {error}"]
    if title and old and title != old and old.casefold() in metadata["caption"].casefold():
        return ["The caption to publish still holds the old title: " + metadata["caption"]]
    return []


def answer(action, *args, **options):
    """Réponse de la CLI et du serveur MCP. Les messages du rendu partent sur la sortie d'erreur."""
    try:
        with redirect_stdout(sys.stderr):
            return action(*args, **options), False
    except EngineError as error:
        return {"error": error.to_dict()}, True
    except (RuntimeError, OSError, ValueError) as error:
        return {"error": {"code": "render_failed", "message": str(error)}}, True
    except Exception as error:
        traceback.print_exc()
        return {"error": {"code": "internal_error", "message": f"{type(error).__name__}: {error}"}}, True


def _asked(args):
    """Corrections données en options, puis la coupe en dernier."""
    edits = []
    if args.edits:
        text = args.edits if args.edits.lstrip().startswith("[") else Path(args.edits).read_text(encoding="utf-8-sig")
        listed = _json(text, "--edits")
        if not isinstance(listed, (list, dict)):
            raise EngineError("invalid_edit", "--edits attend une liste de corrections")
        edits += [listed] if isinstance(listed, dict) else listed
    if args.title is not None:
        edits.append({"action": "set-title", "text": args.title})
    for item in args.word:
        word, text = _pair(item, "--word", "w12=texte")
        edits.append({"action": "set-word", "word": word, "text": text})
    for item in args.set:
        name, value = _pair(item, "--set", "audio.bleep.sound=sine")
        effect, _, setting = name.rpartition(".")
        edits.append({"action": "set-effect", "effect": effect, "settings": {setting: _value(value)}})
    edits += [{"action": "add-effect", "effect": _json(item, "--add")} for item in args.add]
    edits += [{"action": "remove-effect", "effect": item} for item in args.remove]
    cut = {key: value for key, value in (("start", args.start), ("end", args.end)) if value is not None}
    return edits + [_passage(item) for item in args.reframe] + [_dropped(item) for item in args.drop] + [
        _placed(item, move) for items, move in ((args.copy, False), (args.move, True)) for item in items] + ([{"action": "move-cut", **cut}] if cut else [])


def _dropped(text):
    """« #5 » ou « #5-#6 » pour des plans, « w12-w20 » pour des mots, « 6.2-9 » en secondes du clip, « pause:w11 » pour un silence."""
    if text.startswith("pause:"):
        return {"action": "remove-passage", "pause": text.removeprefix("pause:")}
    return {"action": "remove-passage", **_bounds(text, "--drop")}


def _placed(text, move):
    """« #7 at=0 », « w12-w20 at=w3 », « 6.2-9 at=#4 », ou « source:1230.5-1234 at=end » pour un passage hors du clip."""
    passage, *settings = text.split()
    given = {name: value for name, value in (_pair(item, "--move" if move else "--copy", "at=0") for item in settings)}
    at = given.get("at", "")
    if set(given) != {"at"} or not at:
        raise EngineError("invalid_edit", "--copy et --move attendent un passage puis sa nouvelle place, comme « #7 at=0 » ou « w12-w20 at=w3 »")
    found = {"source": [_value(part) for part in passage.removeprefix("source:").split("-")]} if passage.startswith("source:") else _bounds(passage, "--copy")
    return {"action": "place-passage", **found, **({"move": True} if move else {}),
            "at": {"word": at} if at.startswith("w") else {"shot": _value(at[1:])} if at.startswith("#") else _value(at)}


def _bounds(text, option):
    start, dash, end = text.partition("-")
    if text.startswith("#"):
        numbers = [_value(part.removeprefix("#")) for part in text.split("-")]
        return {"shot": numbers if len(numbers) > 1 else numbers[0]}
    if not dash:
        raise EngineError("invalid_edit", f"{option} attend « #5 », « #5-#6 », « w12-w20 » ou « 6.2-9 »")
    return {name: {"word": value} if value.startswith("w") else _value(value) for name, value in (("start", start), ("end", end)) if value}


def _passage(text):
    """« #7 x=0.66 » pour un plan de la planche, « 6-9 move=0.1 zoom=1.3 », ou « w12-w20 frame=split x=0.3 second_x=0.7 »."""
    first, *settings = text.split()
    if first.startswith("#"):
        return {"action": "reframe", "shot": _value(first[1:]), **_settings(settings)}
    start, dash, end = first.partition("-")
    if not dash:
        raise EngineError("invalid_edit", "--reframe attend un passage puis des réglages, comme « 6-9 move=0.1 » ou « w12-w20 frame=wide »")
    edit = {"action": "reframe"}
    for name, value in (("start", start), ("end", end)):
        if value:
            edit[name] = {"word": value} if value.startswith("w") else _value(value)
    return {**edit, **_settings(settings)}


def _settings(items):
    return {name: _value(value) for name, value in (_pair(item, "--reframe", "zoom=1.3") for item in items)}


def _value(text):
    try:
        return json.loads(text)
    except ValueError:
        return text  # Un texte simple.


def _pair(text, option, example):
    left, equal, right = text.partition("=")
    if not equal:
        raise EngineError("invalid_edit", f"{option} attend une valeur comme {example}")
    return left.strip(), right


def _json(text, option):
    try:
        return json.loads(text)
    except ValueError as error:
        raise EngineError("invalid_edit", f"{option} : JSON illisible ({error})") from None


def cmd_clip(args):
    """Une seule réponse JSON, avec un code d'erreur stable."""
    def run():
        if args.action == "show":
            return show(args.clip)
        edits = _asked(args)
        if args.action == "edit":
            return edit(args.clip, edits)
        start, duration = args.excerpt or (None, None)
        return preview(args.clip, edits, start, duration, args.at, args.source or None)

    if args.action == "board":
        failed = False
        for clip in args.clip:
            data, wrong = answer(board, clip)
            print(json.dumps(data, ensure_ascii=False) if wrong else data)
            failed |= wrong
        if failed:
            sys.exit(2)
        return
    data, failed = answer(run)
    print(json.dumps(data, ensure_ascii=False, indent=None if args.action == "show" else 2))
    if failed:
        sys.exit(2)


def add_parser(subparsers):
    from argparse import RawDescriptionHelpFormatter

    from tools.engine.corrections import ACTIONS

    parser = subparsers.add_parser("clip", help="Lit, vérifie ou corrige un clip déjà rendu, sans refaire son analyse.")
    actions = parser.add_subparsers(dest="action", required=True)
    shown = actions.add_parser("show", help="Montage du clip en JSON : mots avec leur identifiant, effets et réglages.")
    shown.add_argument("clip", help="Fichier MP4 du clip")
    sheet = actions.add_parser("board", help="Une image par clip, avec tous ses plans et le cadre dessiné, et son texte. Pour relire beaucoup de clips.")
    sheet.add_argument("clip", nargs="+", help="Fichiers MP4 des clips")
    lines = [f"  {name:14} {text}\n" + "".join(f"  {'':14}   {key.rstrip('*')}{' (facultatif)' if key.endswith('*') else ''}: {what}\n"
                                               for key, what in fields.items()) for name, (fields, text) in ACTIONS.items()]
    note = ("Corrections de --edits, une liste JSON appliquée dans l'ordre :\n" + "".join(lines) +
            "\nLes options passent après --edits, dans cet ordre : titre, mots, réglages, ajouts, retraits, recadrages, passages retirés, copiés ou déplacés, coupe.\n"
            '\nExemples :\n  --set overlay.title.end=4 --set audio.bleep.sound=sine --word w12=texte\n'
            '  --add \'{"type": "image.exposure", "stops": 0.2}\'\n  --add \'{"type": "image.color", "look": "warm"}\'\n'
            '  --add \'{"type": "audio.sfx", "sound": "cha_ching", "times": [{"word": "w12"}]}\'\n  --edits FICHIER.json contenant [{"action": "set-title", "text": "Nouveau titre"}, {"action": "move-cut", "end": 42.5}]\n'
            "Les effets et leurs réglages : shorty.py effects [NOM] --json. Les sons : shorty.py sounds. L'ancien clip n'est jamais modifié.")
    for name, text in (("preview", "Images aux moments touchés, ou extrait avec le son, sans créer de version."),
                       ("edit", f"Rend une nouvelle version corrigée dans le sous-dossier {FOLDER}/.")):
        child = actions.add_parser(name, help=text, description=text, epilog=note, formatter_class=RawDescriptionHelpFormatter)
        child.add_argument("clip", help="Fichier MP4 du clip, ou d'une version déjà corrigée")
        child.add_argument("--title", help="Nouveau titre")
        child.add_argument("--word", action="append", default=[], metavar="ID=TEXTE", help="Corrige un mot des sous-titres. Répétable, comme --set, --add et --remove")
        child.add_argument("--set", action="append", default=[], metavar="EFFET.REGLAGE=VALEUR", help="Change un réglage. Valeur en JSON ou texte simple")
        child.add_argument("--add", action="append", default=[], metavar="JSON", help="Ajoute un effet")
        child.add_argument("--remove", action="append", default=[], metavar="EFFET", help="Retire un effet")
        child.add_argument("--drop", action="append", default=[], metavar="PASSAGE",
                           help="Retire un passage au milieu du clip : « #5 » ou « #5-#6 » pour des plans de la planche, « w12-w20 », « 6.2-9 » en secondes du clip, ou « pause:w11 » pour resserrer le silence après un mot")
        child.add_argument("--copy", action="append", default=[], metavar="'PASSAGE at=PLACE'",
                           help="Copie un passage à un autre moment du clip, il passe alors deux fois : '#7 at=0', 'w12-w20 at=w3', ou 'source:1230.5-1234 at=end' pour un passage hors du clip")
        child.add_argument("--move", action="append", default=[], metavar="'PASSAGE at=PLACE'", help="Comme --copy, mais le passage quitte sa première place")
        child.add_argument("--reframe", action="append", default=[], metavar="'PASSAGE REGLAGES'",
                           help="Recadre un passage, par le numéro d'un plan, en secondes ou par des mots : '#7 x=0.66', '6-9 move=0.1 zoom=1.3', 'w12-w20 frame=wide', '6-9 frame=auto'")
        child.add_argument("--start", type=float, help="Nouveau début, en secondes de la vidéo source")
        child.add_argument("--end", type=float, help="Nouvelle fin, en secondes de la vidéo source")
        child.add_argument("--edits", help="Fichier JSON, ou texte JSON, avec une liste de corrections")
        if name == "preview":
            child.add_argument("--at", nargs="+", type=float, metavar="INSTANT", help="Instants des images, en secondes du clip")
            child.add_argument("--source", action="store_true", help="Met à côté l'image d'origine, le cadre dessiné et des repères de 0 à 1")
            child.add_argument("--excerpt", nargs=2, type=float, metavar=("DEBUT", "DUREE"),
                               help="Extrait vidéo avec le son, en secondes du clip, au lieu des images")
    parser.set_defaults(func=cmd_clip)
