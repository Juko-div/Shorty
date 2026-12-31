"""
Gestion des manifestes de rendu et empreintes cryptographiques d'export.

Garantit la reproductibilité absolue des exports (source, plan, style, options, assets)
et permet une réactivation sécurisée de l'option `--skip-existing`.
"""

import os
import json
import ctypes
import ast
import hashlib
import os
import time
from datetime import datetime, timezone
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile
from typing import Dict, Any, Tuple, Optional, Union

from config import VERSION, CANVAS_WIDTH, CANVAS_HEIGHT

MANIFEST_SCHEMA_VERSION = "shorty.manifest/v1"
MONTAGE_SCHEMA_VERSION = "shorty.montage/v1"

# Cache mémoire pour éviter de recalculer le SHA-256 de grosses vidéos sources plusieurs fois
_SOURCE_DIGEST_CACHE: Dict[Tuple, str] = {}
# Partagé entre les commandes. Reconstructible, réservé aux fichiers longs à relire.
DIGEST_CACHE_DIR = Path(__file__).resolve().parents[1] / "temp" / "digests"
DIGEST_CACHE_MIN_BYTES = 8 << 20
# Une écriture toute récente peut être suivie d'une autre à la même date.
DIGEST_SETTLE_NS = 2 * 10**9


def compute_file_digest(file_path: Union[str, Path], chunk_size: int = 1048576) -> str:
    """Calcule le hash SHA-256 d'un fichier par blocs (efficace en mémoire)."""
    p = Path(file_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Fichier introuvable pour calcul de hash : {p}")
    hasher = hashlib.sha256()
    with open(p, "rb") as f:
        while True:
            chunk = f.read(chunk_size)
            if not chunk:
                break
            hasher.update(chunk)
    return hasher.hexdigest()


def _change_time_ns(path: Path, stat: os.stat_result) -> int:
    """Date du dernier changement tenue par le système, qu'une copie ne peut pas antidater."""
    if os.name != "nt":
        return stat.st_ctime_ns
    import msvcrt

    info = (ctypes.c_longlong * 5)()  # FILE_BASIC_INFO. ChangeTime est le quatrième champ.
    descriptor = os.open(path, os.O_RDONLY | os.O_BINARY)
    try:
        handle = ctypes.c_void_p(msvcrt.get_osfhandle(descriptor))
        if not ctypes.windll.kernel32.GetFileInformationByHandleEx(handle, 0, info, ctypes.sizeof(info)):
            return time.time_ns()  # Date inconnue : ne pas garder l'empreinte.
    finally:
        os.close(descriptor)
    return (info[3] - 116444736000000000) * 100


def _file_stamp(path: Path) -> Tuple:
    """Change dès que le fichier est modifié ou remplacé, même à taille et date égales."""
    stat = path.stat()
    return str(path), stat.st_size, stat.st_mtime_ns, _change_time_ns(path, stat), stat.st_ino


def get_cached_file_digest(file_path: Union[str, Path]) -> str:
    """SHA-256 du fichier, recalculé seulement si le fichier a changé."""
    p = Path(file_path).resolve()
    stamp = _file_stamp(p)
    if stamp in _SOURCE_DIGEST_CACHE:
        return _SOURCE_DIGEST_CACHE[stamp]
    entry = None
    if stamp[1] >= DIGEST_CACHE_MIN_BYTES:
        entry = DIGEST_CACHE_DIR / (hashlib.sha256(stamp[0].encode("utf-8")).hexdigest() + ".json")
        try:
            saved = json.loads(entry.read_text(encoding="utf-8"))
            if saved["stamp"] == list(stamp) and len(saved["sha256"]) == 64:
                _SOURCE_DIGEST_CACHE[stamp] = saved["sha256"]
                return saved["sha256"]
        except (OSError, ValueError, KeyError, TypeError):
            pass
    digest = compute_file_digest(p)
    if _file_stamp(p) != stamp or time.time_ns() - max(stamp[2], stamp[3]) < DIGEST_SETTLE_NS:
        return digest  # Fichier modifié pendant la lecture ou juste avant.
    _SOURCE_DIGEST_CACHE[stamp] = digest
    if entry is not None:
        _save_digest(entry, {"stamp": stamp, "sha256": digest})
    return digest


def _save_digest(entry: Path, data: Dict[str, Any]) -> None:
    staging = None
    try:
        entry.parent.mkdir(parents=True, exist_ok=True)
        with NamedTemporaryFile("w", dir=entry.parent, encoding="utf-8", delete=False) as stream:
            staging = Path(stream.name)
            json.dump(data, stream)
        staging.replace(entry)
    except OSError:
        if staging is not None:
            staging.unlink(missing_ok=True)


RENDERERS = ("cutter", "duo_revision", "decide/passage")   # What makes a clip: everything they import counts.
LOADED_BY_NAME = ("engine", "caption_styles", "decide")    # Folders whose modules are found while running.


@lru_cache(maxsize=1)
def rendering_code() -> tuple:
    """Files of Shorty that can change a picture or a sound. Publishing and the application are not among them."""
    tools = Path(__file__).resolve().parent
    found, waiting = set(), [tools / f"{name}.py" for name in RENDERERS] + [path for name in LOADED_BY_NAME for path in (tools / name).rglob("*.py")]
    while waiting:
        path = waiting.pop()
        if path in found or not path.is_file():
            continue
        found.add(path)
        for item in ast.walk(ast.parse(path.read_text(encoding="utf-8"))):
            names = [alias.name for alias in item.names] if isinstance(item, ast.Import) else (
                [item.module, *(f"{item.module}.{alias.name}" for alias in item.names)] if isinstance(item, ast.ImportFrom) and item.module and not item.level else ())
            for name in names:
                if name.startswith("tools."):
                    place = tools.joinpath(*name.split(".")[1:])
                    waiting += [place.with_suffix(".py"), place / "__init__.py"]
    return tuple(sorted(found))


def render_library_digest() -> str:
    """Fingerprint renderer code and the default assets resolved from the worktree."""
    root = Path(__file__).resolve().parents[1]
    paths = [root / "config.py", root / "formats_spec.json", *rendering_code()]
    for folder in ("styles", "assets/fonts", "assets/audio", "models/podcast"):
        paths.extend(path for path in Path(folder).rglob("*") if path.is_file() and path.suffix != ".bz2")
    paths.extend(path for path in Path("models").glob("*.onnx") if path.is_file())
    configured_model = os.environ.get("SHORTY_DIARIZATION_MODEL")
    if configured_model and Path(configured_model).is_dir():
        paths.extend(path for path in Path(configured_model).rglob("*") if path.is_file())
    digest = hashlib.sha256()
    digest.update((configured_model or "").encode("utf-8"))
    for path in sorted(paths):
        digest.update(str(path).encode("utf-8"))
        digest.update(get_cached_file_digest(path).encode("ascii"))
    return digest.hexdigest()


def get_manifest_path(export_path: Union[str, Path], *, create=True) -> Path:
    """Retourne le chemin canonique du fichier manifeste associé à un export."""
    p = Path(export_path).resolve()
    manifest_dir = p.parent / ".manifests"
    legacy_path = p.with_name(f"{p.name}.manifest.json")
    if legacy_path.exists() and not (manifest_dir / f"{p.name}.manifest.json").exists():
        return legacy_path
    if create:
        manifest_dir.mkdir(parents=True, exist_ok=True)
    return manifest_dir / f"{p.name}.manifest.json"


_IDENTITY_OPTIONS = frozenset({
    "mode", "sub_template", "duo_mode", "framing_focus", "enable_subtitles", "enable_title",
    "title_duration", "watermark_path", "watermark_config", "guest_name", "bleep", "bleep_sound",
    "money_sfx", "podcast_sfx", "title_alone", "intro", "intro_sound", "text_sfx", "encoder", "exposure", "sharpen",
    "video_filter", "square_bg", "end_cta", "title_font", "loudnorm", "title_keywords",
    "transcript_sha256", "preparation", "render_library_sha256", "sfx", "color", "windows", "caption_choices",
})


def _sharpen_identity(value: Any) -> Union[bool, float]:
    """Garde vrai et faux tels quels pour les manifestes existants, et la force sinon."""
    return float(value) if value and not isinstance(value, bool) else bool(value)


def build_clip_identity(
    video_path: Union[str, Path],
    start: float,
    end: float,
    hook_title: Optional[str],
    render_params: Dict[str, Any],
    editorial_plan: Optional[Dict[str, Any]] = None,
    style_guide_path: Optional[Union[str, Path]] = None,
    extra_assets: Optional[Dict[str, Union[str, Path]]] = None,
    edit_plan: Optional[Dict[str, Any]] = None,
) -> Dict[str, Any]:
    """
    Construit la structure d'identité complète d'un clip et calcule son identity_hash.
    """
    unknown = sorted(set(render_params) - _IDENTITY_OPTIONS)
    if unknown:
        raise ValueError(f"Options absentes de l'identité du clip : {', '.join(unknown)}")
    src_path = Path(video_path).resolve()
    if src_path.is_file():
        src_stat = src_path.stat()
        src_size = src_stat.st_size
        src_digest = get_cached_file_digest(src_path)
    else:
        src_size = 0
        src_digest = hashlib.sha256(str(src_path).encode("utf-8")).hexdigest()

    editorial_plan_hash = None
    if editorial_plan is not None:
        plan_str = json.dumps(editorial_plan, sort_keys=True, ensure_ascii=False)
        editorial_plan_hash = hashlib.sha256(plan_str.encode("utf-8")).hexdigest()

    style_guide_hash = None
    sub_t = str(render_params.get("sub_template", "")).lower()
    if sub_t.startswith(("kinetic", "belmar")):
        default_sg = "styles/kinetic.json"
    elif sub_t in ("motion", "motion_broll", "broll", "typo_broll"):
        default_sg = "styles/motion.json"
    else:
        default_sg = "styles/editorial.json"
    sg_p = Path(style_guide_path or default_sg)
    if sg_p.is_file():
        style_guide_hash = get_cached_file_digest(sg_p)

    assets_hashes = {}
    if extra_assets:
        for k, v in sorted(extra_assets.items()):
            ap = Path(v)
            if ap.is_file():
                assets_hashes[k] = get_cached_file_digest(ap)

    cta = render_params.get("end_cta")
    configurable_assets = {
        "title_font": render_params.get("title_font"),
        "watermark": render_params.get("watermark_path"),
        "end_cta": cta.get("file") if isinstance(cta, dict) else cta,
    }
    for name, filename in configurable_assets.items():
        if filename and Path(filename).is_file():
            assets_hashes[name] = get_cached_file_digest(filename)

    lut = (render_params.get("color") or {}).get("lut")
    if lut:
        assets_hashes["color_lut"] = get_cached_file_digest(lut)

    # Paramètres de rendu normalisés
    sanitized_params = {
        "mode": render_params.get("mode"),
        "sub_template": render_params.get("sub_template"),
        "duo_mode": render_params.get("duo_mode"),
        "framing_focus": render_params.get("framing_focus"),
        "enable_subtitles": bool(render_params.get("enable_subtitles", True)),
        "enable_title": bool(render_params.get("enable_title", True)),
        "title_duration": render_params.get("title_duration"),
        "watermark": str(render_params.get("watermark_path")) if render_params.get("watermark_path") else None,
        "guest_name": render_params.get("guest_name"),
        "bleep": bool(render_params.get("bleep", False)),
        "bleep_sound": render_params.get("bleep_sound"),
        "money_sfx": bool(render_params.get("money_sfx", False)),
        "podcast_sfx": bool(render_params.get("podcast_sfx", False)),
        **({"intro_version": 4 if render_params.get("intro") == "flash" else 3} if render_params.get("intro", "none") != "none" else {}),
        **({key: render_params.get(key) for key in ("intro", "intro_sound", "text_sfx")}
           if render_params.get("intro", "none") != "none" or render_params.get("text_sfx", "none") != "none" else {}),
        "encoder": render_params.get("encoder"),
        "exposure": render_params.get("exposure"),
        "sharpen": _sharpen_identity(render_params.get("sharpen", False)),
        "video_filter": render_params.get("video_filter"),
        "square_bg": render_params.get("square_bg", "blur"),
        "end_cta": render_params.get("end_cta"),
        "title_font": render_params.get("title_font"),
        "loudnorm": render_params.get("loudnorm", True),
        "title_keywords": render_params.get("title_keywords"),
        "watermark_config": render_params.get("watermark_config"),
        "transcript_sha256": render_params.get("transcript_sha256"),
        "preparation": render_params.get("preparation"),
        "render_library_sha256": render_params.get("render_library_sha256"),
        "canvas_size": [CANVAS_WIDTH, CANVAS_HEIGHT],
        # Absents quand ils ne servent pas : l'identité des clips existants ne change pas.
        **{key: render_params[key] for key in ("sfx", "color", "windows", "caption_choices") if render_params.get(key)},
    }

    identity_core = {
        "source": {
            "path": str(src_path),
            "size_bytes": src_size,
            "sha256": src_digest,
        },
        "clip": {
            "start": round(float(start), 3),
            "end": round(float(end), 3),
            "hook_title": str(hook_title or "").strip(),
            "editorial_plan_hash": editorial_plan_hash,
        },
        "render_params": sanitized_params,
        "assets": {
            "style_guide_hash": style_guide_hash,
            "extra_assets": assets_hashes,
        },
    }
    if edit_plan:
        identity_core["clip"]["edit_plan"] = edit_plan
        for index, interval in enumerate(edit_plan["intervals"]):
            if interval["frame"] == "broll":
                assets_hashes[f"broll_{index}"] = get_cached_file_digest(interval["media"])

    # Calcul de l'identity_hash déterministe
    canonical_json = json.dumps(identity_core, sort_keys=True, ensure_ascii=False)
    identity_hash = hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()

    return {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "engine_version": VERSION,
        "identity_hash": identity_hash,
        **identity_core,
    }


def file_identity(path: Union[str, Path]) -> Dict[str, Any]:
    """Chemin, taille et empreinte d'un fichier, pour le reconnaître plus tard."""
    p = Path(path).resolve()
    return {"path": str(p), "size_bytes": p.stat().st_size, "sha256": get_cached_file_digest(p)}


def get_montage_path(export_path: Union[str, Path]) -> Path:
    """Montage gardé à côté du manifeste d'un clip."""
    p = Path(export_path).resolve()
    return p.parent / ".manifests" / f"{p.name}.montage.json"


def save_montage(export_path: Union[str, Path], montage, choices: Dict[str, Any]) -> Path:
    """
    Garde les décisions d'un clip rendu. `choices` contient les options d'analyse, réutilisées si on le rallonge.
    L'empreinte du clip évite de lire le montage d'un ancien rendu.
    """
    path = get_montage_path(export_path)
    data = {"schema_version": MONTAGE_SCHEMA_VERSION, "clip": file_identity(export_path),
            "source": file_identity(montage.source), "choices": choices, "montage": json.loads(montage.to_json())}
    path.parent.mkdir(parents=True, exist_ok=True)
    write_json(path, data)
    return path


def load_montage(export_path: Union[str, Path]):
    """Relit le montage d'un clip et ses choix d'analyse. Refuse si le clip ou la vidéo source a changé."""
    from tools.engine.errors import EngineError
    from tools.engine.montage import Montage

    clip, path = Path(export_path).resolve(), get_montage_path(export_path)
    if not clip.is_file():
        raise EngineError("no_clip", f"Clip introuvable : {clip}", clip=str(clip))
    again = "Le rendre à nouveau avec la commande qui l'a créé (campaign run, batch ou cut) gardera son montage."
    if not path.is_file():
        raise EngineError("no_montage", f"{clip.name} n'a pas de montage : il a été rendu avant les corrections ou "
                          f"par un autre outil. {again}", clip=str(clip))
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        saved, source, choices, montage = (data[key] for key in ("clip", "source", "choices", "montage"))
        known = data["schema_version"] == MONTAGE_SCHEMA_VERSION
        same = file_identity(clip)["sha256"] == saved["sha256"]
        video = Path(source["path"])
    except (ValueError, KeyError, TypeError) as error:
        raise EngineError("no_montage", f"Montage illisible : {path} ({error}). {again}", clip=str(clip)) from None
    if not known or not same:
        raise EngineError("no_montage", f"Le montage gardé n'est pas celui de {clip.name}, qui a changé depuis. {again}",
                          clip=str(clip))
    if not video.is_file():
        raise EngineError("source_missing", f"Vidéo source introuvable : {video}. La remettre à cet endroit.",
                          source=str(video))
    if video.stat().st_size != source["size_bytes"] or get_cached_file_digest(video) != source["sha256"]:
        raise EngineError("source_changed", f"La vidéo source a changé depuis le rendu : {video}. {again}", source=str(video))
    return Montage.from_json(json.dumps(montage)), choices


def write_json(path: Path, data: Any) -> None:
    """Écrit le fichier en entier ou pas du tout."""
    with NamedTemporaryFile(mode="w", dir=path.parent, encoding="utf-8", delete=False) as stream:
        staging = Path(stream.name)
        try:
            json.dump(data, stream, indent=2, ensure_ascii=False)
            stream.close()
            staging.replace(path)
        finally:
            staging.unlink(missing_ok=True)


def write_export_manifest(
    export_path: Union[str, Path],
    identity: Dict[str, Any],
    extra_meta: Optional[Dict[str, Any]] = None,
) -> Path:
    """
    Écrit le manifeste à côté du fichier exporté après un rendu réussi.
    """
    p = Path(export_path).resolve()
    if not p.is_file():
        raise FileNotFoundError(f"Export introuvable pour écriture du manifeste : {p}")

    export_stat = p.stat()
    if export_stat.st_size == 0:
        raise ValueError(f"Fichier export vide (0 octets), manifeste refusé : {p}")

    export_digest = compute_file_digest(p)
    manifest_data = {
        "schema_version": MANIFEST_SCHEMA_VERSION,
        "engine_version": VERSION,
        "created_at": datetime.now(timezone.utc).isoformat(),
        "export": {
            "filename": p.name,
            "size_bytes": export_stat.st_size,
            "sha256": export_digest,
        },
        "identity_hash": identity["identity_hash"],
        "source": identity["source"],
        "clip": identity["clip"],
        "render_params": identity["render_params"],
        "assets": identity["assets"],
    }
    if extra_meta:
        manifest_data["metadata"] = extra_meta

    manifest_file = get_manifest_path(p)
    write_json(manifest_file, manifest_data)
    return manifest_file


def verify_export_manifest(
    export_path: Union[str, Path],
    expected_identity: Dict[str, Any],
    verify_export_bytes: bool = True,
) -> Tuple[bool, str]:
    """
    Vérifie si un export existant correspond exactement au manifeste et à l'identité attendue.

    Retourne:
        (True, "OK") si tout concorde.
        (False, "<raison>") en cas de non-concordance ou fichier manquant.
    """
    p = Path(export_path).resolve()
    if not p.exists():
        return False, "Fichier vidéo absent"

    if p.stat().st_size == 0:
        return False, "Fichier vidéo corrompu ou vide (0 octets)"

    manifest_file = get_manifest_path(p)
    if not manifest_file.exists():
        return False, "Manifeste manquant (.manifest.json)"

    try:
        manifest = json.loads(manifest_file.read_text(encoding="utf-8"))
    except Exception as e:
        return False, f"Manifeste corrompu ou illisible : {e}"

    if manifest.get("schema_version") != MANIFEST_SCHEMA_VERSION:
        return False, f"Version de schéma de manifeste inconnue : {manifest.get('schema_version')}"

    if manifest.get("identity_hash") != expected_identity.get("identity_hash"):
        return False, "Empreinte d'identité différente (source, bornes, titre, style ou options modifiés)"

    if verify_export_bytes:
        exp_meta = manifest.get("export", {})
        expected_size = exp_meta.get("size_bytes")
        if expected_size is not None and p.stat().st_size != expected_size:
            return False, f"Taille du fichier modifiée ({p.stat().st_size} octets vs {expected_size} au manifeste)"
        expected_digest = exp_meta.get("sha256")
        if not expected_digest or expected_size is None:
            return False, "Empreinte ou taille vidéo manquante au manifeste"
        if compute_file_digest(p) != expected_digest:
            return False, "Fichier vidéo modifié après génération du manifeste"

    return True, "Manifeste et export conformes"
