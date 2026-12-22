"""Validate v1 project documents and describe media checks without opening files."""

import math
import re
from dataclasses import dataclass

from .framing import validate as validate_framing
from .subtitles import validate_subtitles


SCHEMA = "shorty.project/v1"
FULL_TITLE_CANVAS = (1080, 1920)
FULL_TITLE_OVERRIDES = frozenset({
    "x", "y", "width", "height", "position", "move", "style",
    "font", "font_size", "color", "fade_in", "fade_out",
})


def valid_title_text(text):
    return isinstance(text, str) and bool(text.strip()) and len(text) <= 2000


@dataclass(frozen=True)
class MediaReference:
    id: object
    path: str
    sha256: str | None


@dataclass(frozen=True)
class MediaUse:
    id: object
    stream: str
    source_end: float
    audio: bool


@dataclass(frozen=True)
class DocumentValidation:
    errors: tuple[str, ...]
    duration: float
    media: tuple[MediaReference, ...] = ()
    media_uses: tuple[MediaUse, ...] = ()


def _validate(document):
    errors = []
    duration = 0
    out = document.get("output", {})
    dims = [out.get(x) for x in ("width", "height", "fps")]
    if document.get("schema") != SCHEMA:
        errors.append("Version de projet inconnue")
    if not all(
        isinstance(x, int) and (not isinstance(x, bool)) and (x > 0) for x in dims
    ):
        errors.append("Dimensions ou cadence invalides")
    elif dims[0] % 2 or dims[1] % 2:
        errors.append("Dimensions impaires")
    tracks = document.get("tracks", [])
    if any(track.get("type") == "subtitles" for track in tracks):
        validate_subtitles(document)
    media = {}
    media_uses = []
    for m in document.get("media", []):
        ident = m.get("id")
        if not ident or ident in media:
            errors.append("Identifiant média absent ou dupliqué")
            continue
        media[ident] = MediaReference(ident, m.get("path", ""), m.get("sha256"))
    for track in tracks:
        for item in track.get("items", []):
            kind = item.get("type")
            if "title_layout" in item:
                if kind != "text" or item["title_layout"] != "full":
                    errors.append("Disposition de titre inconnue ou appliquée à un autre calque")
                else:
                    if tuple(dims[:2]) != FULL_TITLE_CANVAS:
                        errors.append("Le titre plein écran requiert un canevas 1080 × 1920")
                    if overrides := FULL_TITLE_OVERRIDES.intersection(item):
                        fields = ", ".join(sorted(overrides))
                        errors.append(f"Propriétés incompatibles avec le titre plein écran : {fields}")
                    if not valid_title_text(item.get("text")):
                        errors.append("Le titre plein écran requiert de 1 à 2 000 caractères")
            if kind == "framed_video":
                validate_framing(item)
                kind = "video"
            elif "framing" in item:
                errors.append("Cadrage réservé aux vidéos suivies")
            if kind == "subtitle":
                if track.get("type") != "subtitles":
                    errors.append("Un sous-titre doit appartenir à la piste de sous-titres")
                continue
            if kind not in ("video", "audio", "image", "text", "shape"):
                errors.append(f"Type inconnu : {kind}")
                continue
            try:
                a = float(item.get("start", 0))
                d = float(item["duration"])
                s = float(item.get("source_start", 0))
                if (
                    not all(math.isfinite(x) for x in (a, d, s))
                    or a < 0
                    or d <= 0
                    or (s < 0)
                ):
                    raise ValueError()
                duration = max(duration, a + d)
            except (ValueError, TypeError, KeyError):
                errors.append("Intervalle invalide")
                continue
            color = item.get("color", "white")
            if kind in ("shape", "text") and (
                not isinstance(color, str)
                or not re.fullmatch(
                    r"(?:[A-Za-z]+|0x[0-9A-Fa-f]{6}(?:[0-9A-Fa-f]{2})?)", color
                )
            ):
                errors.append("Couleur invalide")
            try:
                for key in (
                    "x",
                    "y",
                    "width",
                    "height",
                    "volume",
                    "fade_in",
                    "fade_out",
                ):
                    if key in item and not math.isfinite(float(item[key])):
                        raise ValueError()
                if any(float(item.get(k, 0)) < 0 for k in ("fade_in", "fade_out")):
                    raise ValueError()
                for key in ("width", "height"):
                    if key in item and float(item[key]) <= 0:
                        raise ValueError()
                if float(item.get("volume", 1)) < 0:
                    raise ValueError()
                if "move" in item:
                    move = item["move"]
                    if (
                        not isinstance(move, dict)
                        or float(move.get("duration", d)) <= 0
                        or not all(
                            math.isfinite(float(move.get(k, item.get(k, 0))))
                            for k in ("x", "y", "duration")
                        )
                    ):
                        raise ValueError()
            except (TypeError, ValueError):
                errors.append("Paramètres de calque invalides")
            if kind in ("video", "audio", "image") and item.get("media") not in media:
                errors.append(f"Média non référencé : {item.get('media')}")
                continue
            if kind in ("video", "audio"):
                media_uses.append(MediaUse(
                    item["media"], kind, s + d, bool(item.get("audio", False)),
                ))
    limit = document.get("brief", {}).get("max_duration")
    if limit is not None and (
        not math.isfinite(float(limit)) or duration > float(limit) + 1e-8
    ):
        errors.append("La durée dépasse la limite du brief")
    if duration <= 0:
        errors.append("Aucun élément sur la timeline")
    return DocumentValidation(tuple(errors), duration, tuple(media.values()), tuple(media_uses))


def validate_document(document):
    """Return the document diagnostics and the resource checks it requires."""
    try:
        return _validate(document)
    except (TypeError, ValueError, KeyError, AttributeError, OverflowError) as exc:
        return DocumentValidation((f"Projet mal formé : {exc}",), 0)
