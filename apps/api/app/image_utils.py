"""Server-side image validation and re-encoding (EXIF stripped)."""

from __future__ import annotations

import io
from pathlib import Path
from typing import Any

from PIL import Image, ImageOps, UnidentifiedImageError

from app.config import Settings
from app.errors import AppError
from app.utils import new_id

MAX_IMAGE_PIXELS = 24_000_000
Image.MAX_IMAGE_PIXELS = MAX_IMAGE_PIXELS
THUMB_MAX_EDGE = 320
ALLOWED_FORMATS = {"JPEG", "PNG", "WEBP"}


def sniff_format(data: bytes) -> str | None:
    if data.startswith(b"\xff\xd8\xff"):
        return "JPEG"
    if data.startswith(b"\x89PNG\r\n\x1a\n"):
        return "PNG"
    if len(data) >= 12 and data[:4] == b"RIFF" and data[8:12] == b"WEBP":
        return "WEBP"
    return None


def _safe_id(prefix: str) -> str:
    return new_id(prefix)


def _resize(img: Image.Image, max_edge: int) -> Image.Image:
    width, height = img.size
    if max(width, height) <= max_edge:
        return img.copy()
    scale = max_edge / float(max(width, height))
    return img.resize((max(1, int(width * scale)), max(1, int(height * scale))), Image.LANCZOS)


def _flatten(img: Image.Image) -> Image.Image:
    if img.mode in {"RGBA", "LA"} or (img.mode == "P" and "transparency" in img.info):
        rgba = img.convert("RGBA")
        background = Image.new("RGB", rgba.size, (255, 255, 255))
        background.paste(rgba, mask=rgba.split()[-1])
        return background
    if img.mode != "RGB":
        return img.convert("RGB")
    return img


def _encode_jpeg(img: Image.Image, quality: float) -> bytes:
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG", quality=max(1, min(95, int(quality * 100))), optimize=True)
    return buffer.getvalue()


def store_photos(
    settings: Settings,
    *,
    user_id: str,
    meal_id: str,
    uploads: list[tuple[bytes, str]],
) -> list[dict[str, Any]]:
    if not uploads:
        raise AppError("bad_request", "At least one photo is required.", status_code=400)
    max_bytes = settings.max_upload_mb * 1024 * 1024
    folder = settings.photo_storage_dir / user_id / meal_id
    folder.mkdir(parents=True, exist_ok=True)
    data_root = settings.data_dir.resolve()
    try:
        relative_dir: Path = folder.resolve().relative_to(data_root)
    except ValueError:
        relative_dir = folder.resolve()
    stored: list[dict[str, Any]] = []
    for data, role in uploads:
        if len(data) > max_bytes:
            raise AppError(
                "payload_too_large",
                f"Each photo must be at most {settings.max_upload_mb} MB.",
                status_code=413,
            )
        if not data:
            raise AppError("bad_request", "Empty photo upload.", status_code=400)
        sniffed = sniff_format(data)
        if sniffed is None:
            raise AppError(
                "bad_request",
                "Photos must be JPEG, PNG, or WebP.",
                status_code=400,
            )
        try:
            with Image.open(io.BytesIO(data)) as opened:
                if opened.format not in ALLOWED_FORMATS:
                    raise AppError(
                        "bad_request", "Unsupported photo format.", status_code=400
                    )
                width, height = opened.size
                if width * height > MAX_IMAGE_PIXELS:
                    raise AppError(
                        "bad_request",
                        "That photo has too many pixels. Use a smaller resolution.",
                        status_code=400,
                    )
                opened.load()
                oriented = ImageOps.exif_transpose(opened)
                rgb = _flatten(oriented)
        except AppError:
            raise
        except (UnidentifiedImageError, OSError, ValueError, Image.DecompressionBombError) as exc:
            raise AppError("bad_request", "Photo could not be decoded.", status_code=400) from exc

        edge = (
            settings.label_max_edge if role in {"label", "scale"} else settings.image_max_edge
        )
        main = _resize(rgb, edge)
        thumb = _resize(rgb, THUMB_MAX_EDGE)
        photo_id = _safe_id("ph")
        main_name = f"{photo_id}.jpg"
        thumb_name = f"thumb_{photo_id}.jpg"
        (folder / main_name).write_bytes(_encode_jpeg(main, settings.image_quality))
        (folder / thumb_name).write_bytes(_encode_jpeg(thumb, settings.image_quality))
        stored.append(
            {
                "id": photo_id,
                "role": role,
                "path": str(relative_dir / main_name),
                "thumb_path": str(relative_dir / thumb_name),
                "width": main.width,
                "height": main.height,
            }
        )
    return stored


def resolve_photo_path(settings: Settings, path: str) -> Path:
    relative = Path(path)
    if relative.is_absolute():
        resolved = relative.resolve()
    else:
        resolved = (settings.data_dir / relative).resolve()
    allowed_roots = {
        settings.data_dir.resolve(),
        settings.photo_storage_dir.resolve(),
    }
    if not any(
        resolved == root or root in resolved.parents for root in allowed_roots
    ):
        raise AppError("not_found", "Photo not found.", status_code=404)
    return resolved


def delete_photo_files(settings: Settings, photos: list[dict[str, Any]]) -> None:
    for photo in photos:
        for key in ("path", "thumb_path"):
            value = photo.get(key)
            if not value:
                continue
            try:
                resolve_photo_path(settings, value).unlink(missing_ok=True)
            except (AppError, OSError, ValueError):
                continue
    meal_dirs = {
        Path(photo["path"]).parent for photo in photos if photo.get("path")
    }
    for relative in meal_dirs:
        folder = (settings.data_dir / relative).resolve()
        try:
            if folder.is_dir():
                for child in folder.iterdir():
                    child.unlink(missing_ok=True)
                folder.rmdir()
        except OSError:
            continue


def delete_meal_folder(settings: Settings, user_id: str, meal_id: str) -> None:
    folder = (settings.photo_storage_dir / user_id / meal_id).resolve()
    root = settings.photo_storage_dir.resolve()
    if root not in folder.parents:
        return
    if folder.is_dir():
        for child in folder.iterdir():
            if child.is_file():
                child.unlink(missing_ok=True)
        try:
            folder.rmdir()
        except OSError:
            pass
