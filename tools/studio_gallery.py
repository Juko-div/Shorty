"""Browse and review completed local exports through the studio."""

import hashlib
import json
from functools import lru_cache
from pathlib import Path
from tempfile import NamedTemporaryFile

from fastapi import HTTPException
from fastapi.responses import FileResponse, Response
from pydantic import BaseModel, Field
from typing import Literal

from tools.manifest import get_manifest_path


class GalleryReview(BaseModel):
    verdict: Literal["keep", "revise"]
    note: str = Field(default="", max_length=2000)
    at: float = Field(default=0, ge=0, allow_inf_nan=False)


def _read_json(path):
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
        return data if isinstance(data, dict) else {}
    except (OSError, ValueError):
        return {}


@lru_cache(maxsize=128)
def _poster(path, revision):
    import cv2

    cap = cv2.VideoCapture(str(path))
    try:
        cap.set(cv2.CAP_PROP_POS_MSEC, 550)
        ok, frame = cap.read()
        if ok:
            height, width = frame.shape[:2]
            scale = min(1, 270 / max(width, height))
            small = cv2.resize(frame, (max(1, round(width * scale)), max(1, round(height * scale))))
            encoded, jpg = cv2.imencode(".jpg", small)
            if encoded:
                return jpg.tobytes()
    finally:
        cap.release()
    return None


def install_gallery(app, production, previews, review_dir, source_catalog):
    folders = {"exports": Path(production).resolve(), "experiments": Path(previews).resolve()}
    review_dir = Path(review_dir).resolve()
    index = {}

    def refresh():
        nonlocal index
        items = {}
        for category, root in folders.items():
            for candidate in root.rglob("*.mp4"):
                if candidate.name.startswith(".") or any(p.startswith(".") for p in candidate.relative_to(root).parts):
                    continue
                try:
                    path = candidate.resolve(strict=True)
                    if not path.is_relative_to(root) or not path.is_file():
                        continue
                    stat = path.stat()
                except OSError:
                    continue
                key = hashlib.sha256(f"{category}/{candidate.relative_to(root).as_posix()}".encode()).hexdigest()[:24]
                manifest = _read_json(get_manifest_path(path, create=False))
                report = _read_json(path.parent / "report.json") if path.name == "preview.mp4" else {}
                if report and report.get("status") != "ready":
                    continue
                revision = hashlib.sha256(f"{key}/{stat.st_size}/{stat.st_mtime_ns}/{manifest.get('identity_hash')}".encode()).hexdigest()
                items[key] = (path, root, category, revision, stat.st_mtime, manifest, report)
        index = items
        return items

    def entry(key):
        if key not in index:
            refresh()
        item = index.get(key)
        if item is None or not item[0].is_file() or not item[0].resolve().is_relative_to(item[1]):
            raise HTTPException(404, "Export introuvable")
        return item

    def review_path(revision):
        return review_dir / f"{revision}.json"

    @app.get("/gallery", include_in_schema=False)
    def gallery():
        return FileResponse(Path(__file__).with_name("studio_gallery.html"))

    @app.get("/api/gallery")
    def list_gallery():
        sources = {v.resolve(): k for k, v in source_catalog().items()}
        result = []
        for key, (path, _, category, revision, modified, manifest, report) in refresh().items():
            clip = manifest.get("clip") or report
            raw_source = (manifest.get("source") or {}).get("path") or report.get("source_path") or report.get("source")
            source = Path(raw_source) if isinstance(raw_source, str) else None
            source_id = sources.get(source.resolve()) if source else None
            start, end = clip.get("start"), clip.get("end")
            duration = round(end - start, 2) if isinstance(start, (int, float)) and isinstance(end, (int, float)) else report.get("duration")
            title = clip.get("hook_title") or (manifest.get("metadata") or {}).get("title") or path.stem.replace("_", " ")
            result.append({
                "id": key, "revision": revision, "category": category, "modified": modified,
                "title": title, "duration": duration, "folder": path.parent.name,
                "source": source.stem.replace("_", " ") if source else None,
                "source_url": f"/api/sources/{source_id}/video" if source_id and start is not None else None,
                "start": start, "review": _read_json(review_path(revision)),
                "video_url": f"/api/gallery/{key}/video", "poster_url": f"/api/gallery/{key}/poster?rev={revision}",
            })
        return sorted(result, key=lambda row: row["modified"], reverse=True)

    @app.get("/api/gallery/{key}/video")
    def gallery_video(key: str):
        return FileResponse(entry(key)[0], media_type="video/mp4")

    @app.get("/api/gallery/{key}/poster")
    def gallery_poster(key: str):
        item = entry(key)
        result = _poster(item[0], item[3])
        if result is None:
            raise HTTPException(404, "Miniature indisponible")
        return Response(result, media_type="image/jpeg")

    @app.put("/api/gallery/{key}/review")
    def gallery_review(key: str, revision: str, review: GalleryReview):
        refresh()
        if entry(key)[3] != revision:
            raise HTTPException(409, "Le fichier a changé. Recharge la galerie avant de noter cette version.")
        review_dir.mkdir(parents=True, exist_ok=True)
        path = review_path(revision)
        data = review.model_dump()
        with NamedTemporaryFile(dir=review_dir, suffix=".part", delete=False, mode="w", encoding="utf-8") as handle:
            staged = Path(handle.name)
            try:
                json.dump(data, handle, ensure_ascii=False)
            except BaseException:
                handle.close()
                staged.unlink(missing_ok=True)
                raise
        try:
            staged.replace(path)
        finally:
            staged.unlink(missing_ok=True)
        return data
