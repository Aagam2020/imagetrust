from __future__ import annotations

from io import BytesIO
from math import isclose

import exifread
from PIL import Image, UnidentifiedImageError

from app.schemas import Heuristics, Metadata


class InvalidImageError(ValueError):
    pass


def analyze_image(image_bytes: bytes) -> tuple[Heuristics, Metadata]:
    try:
        with Image.open(BytesIO(image_bytes)) as image:
            width, height = image.size
    except UnidentifiedImageError as exc:
        raise InvalidImageError("The provided file is not a valid image.") from exc

    file_size_bytes = len(image_bytes)
    file_size_kb = round(file_size_bytes / 1024, 2)

    tags = exifread.process_file(BytesIO(image_bytes), details=False)
    camera_model = _read_tag(tags, "Image Model") or _read_tag(tags, "EXIF LensModel")
    software = _read_tag(tags, "Image Software")
    exif_present = bool(tags)
    metadata_missing = not exif_present

    heuristics = Heuristics(
        width=width,
        height=height,
        resolution=f"{width}x{height}",
        file_size_bytes=file_size_bytes,
        file_size_kb=file_size_kb,
        metadata_missing=metadata_missing,
        resembles_screen=_resembles_screen(width, height),
        low_resolution=_is_low_resolution(width, height),
        low_file_size=_is_low_file_size(file_size_kb),
    )
    metadata = Metadata(
        exif_present=exif_present,
        camera_model=camera_model,
        software=software,
        tags_found=sorted(list(tags.keys()))[:20],
    )
    return heuristics, metadata


def _read_tag(tags: dict, key: str) -> str | None:
    value = tags.get(key)
    if value is None:
        return None
    return str(value).strip() or None


def _resembles_screen(width: int, height: int) -> bool:
    common_screen_edges = {
        720,
        750,
        768,
        800,
        828,
        900,
        1080,
        1125,
        1170,
        1179,
        1200,
        1242,
        1280,
        1290,
        1334,
        1366,
        1440,
        1536,
        1600,
        1620,
        1668,
        1792,
        1920,
        2048,
        2160,
        2224,
        2340,
        2388,
        2400,
        2436,
        2532,
        2556,
        2560,
        2688,
        2732,
        2880,
        2960,
        3024,
        3072,
        3200,
        3840,
    }
    aspect_ratio = width / height if height else 0
    target_ratios = (
        16 / 9,
        16 / 10,
        21 / 9,
        9 / 16,
        9 / 19.5,
        9 / 20,
        9 / 21,
        10 / 19.5,
    )
    ratio_match = any(isclose(aspect_ratio, ratio, abs_tol=0.04) for ratio in target_ratios)
    edge_match = width in common_screen_edges or height in common_screen_edges
    return ratio_match and edge_match


def _is_low_resolution(width: int, height: int) -> bool:
    pixel_count = width * height
    shortest_edge = min(width, height)
    return shortest_edge < 720 or pixel_count < 500_000


def _is_low_file_size(file_size_kb: float) -> bool:
    return file_size_kb < 150
