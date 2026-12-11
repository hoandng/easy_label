"""Multi-format image loading with 8/16-bit TIFF normalization and EXIF orientation handling.

Keep UI-agnostic (no PyQt6.QtWidgets imports).
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from pathlib import Path

from PIL import Image, ImageOps

SUPPORTED_IMAGE_EXTENSIONS: frozenset[str] = frozenset(
    {
        ".jpg",
        ".jpeg",
        ".png",
        ".bmp",
        ".webp",
        ".gif",
        ".tif",
        ".tiff",
        ".ppm",
        ".pgm",
    }
)

EXIF_ORIENTATION_TAG = 274  # 0x0112

EXIF_ORIENTATION_LABELS: dict[int, str] = {
    1: "Normal",
    2: "Mirrored horizontal",
    3: "Rotated 180°",
    4: "Mirrored vertical",
    5: "Mirrored horizontal & rotated 270° CW",
    6: "Rotated 90° CW",
    7: "Mirrored horizontal & rotated 90° CW",
    8: "Rotated 270° CW",
}

_SWAP_DIMENSIONS_ORIENTATIONS: frozenset[int] = frozenset({5, 6, 7, 8})
_NATURAL_SORT_RE = re.compile(r"(\d+)")


@dataclass(frozen=True)
class ImageMetadata:
    """Lightweight image metadata respecting EXIF orientation."""

    path: Path
    width: int
    height: int
    depth: int
    exif_orientation: int = 1
    exif_warning: str | None = None


@dataclass
class LoadedImage:
    """Decoded 8-bit RGBA image ready for display plus exact metadata."""

    path: Path
    width: int
    height: int
    depth: int
    exif_orientation: int
    exif_warning: str | None
    rgba_bytes: bytes
    pil_image: Image.Image


def is_supported_image(path: Path) -> bool:
    """Return True if `path` has a supported v1 image extension."""
    return path.is_file() and path.suffix.lower() in SUPPORTED_IMAGE_EXTENSIONS


def _natural_sort_key(path: Path) -> list[int | str]:
    parts = _NATURAL_SORT_RE.split(path.name.lower())
    return [int(p) if p.isdigit() else p for p in parts]


def scan_image_folder(folder: Path, *, recursive: bool = False) -> list[Path]:
    """Return naturally sorted list of supported image files inside `folder`."""
    if not folder.is_dir():
        return []
    iterator = folder.rglob("*") if recursive else folder.iterdir()
    files = [p for p in iterator if is_supported_image(p)]
    files.sort(key=_natural_sort_key)
    return files


def _read_exif_orientation(img: Image.Image) -> int:
    try:
        exif = img.getexif()
        if exif:
            raw = exif.get(EXIF_ORIENTATION_TAG, 1)
            return int(raw) if raw is not None else 1
    except Exception:
        return 1
    return 1


def _build_exif_warning(orientation: int) -> str | None:
    if orientation in (0, 1):
        return None
    desc = EXIF_ORIENTATION_LABELS.get(orientation, f"Tag {orientation}")
    return (
        f"Non-normal EXIF orientation detected ({orientation}: {desc}). "
        f"Image auto-transposed so coordinates match orientation-aware CV pipelines."
    )


def _mode_depth(mode: str) -> int:
    if mode in ("1", "L", "P", "I", "F") or mode.startswith("I;16"):
        return 1
    if mode in ("RGBA", "CMYK", "LA"):
        return 4
    return 3


def _normalize_high_bit_depth(img: Image.Image) -> Image.Image:
    """Normalize 16-bit integer or floating-point single-channel images cleanly to 8-bit 'L'."""
    mode = img.mode
    if mode.startswith("I;16") or mode in ("I", "F"):
        # Ensure we can compute extrema reliably.
        work = img if mode in ("I", "F") else img.convert("I")
        extrema = work.getextrema()
        if isinstance(extrema, tuple) and len(extrema) == 2:
            lo, hi = float(extrema[0]), float(extrema[1])
        else:
            lo, hi = 0.0, 65535.0

        if hi <= lo:
            return Image.new("L", work.size, color=0)

        # Pillow evaluates point() on 'I'/'F' images symbolically as an affine (scale, offset)
        # transform and clamps to [0, 255] natively in C.
        if lo >= 0.0 and hi <= 255.0:
            return work.point(lambda v: v, mode="L")

        scale = 255.0 / (hi - lo)
        return work.point(lambda v, _lo=lo, _scale=scale: (v - _lo) * _scale, mode="L")
    return img


def probe_image_metadata(path: Path) -> ImageMetadata:
    """Read image dimensions, channel depth, and EXIF orientation without decoding pixels."""
    with Image.open(path) as img:
        orientation = _read_exif_orientation(img)
        w, h = img.size
        if orientation in _SWAP_DIMENSIONS_ORIENTATIONS:
            w, h = h, w
        depth = _mode_depth(img.mode)
        return ImageMetadata(
            path=path,
            width=int(w),
            height=int(h),
            depth=depth,
            exif_orientation=orientation,
            exif_warning=_build_exif_warning(orientation),
        )


def load_image(path: Path) -> LoadedImage:
    """Load an image with EXIF transposition and 8/16-bit normalization to RGBA bytes."""
    with Image.open(path) as raw_img:
        orientation = _read_exif_orientation(raw_img)
        warning = _build_exif_warning(orientation)
        depth = _mode_depth(raw_img.mode)

        # Handle animated GIFs cleanly by taking the first frame.
        if getattr(raw_img, "is_animated", False):
            raw_img.seek(0)

        # Apply EXIF orientation before display conversion so dimensions & pixels match CV libs.
        transposed = ImageOps.exif_transpose(raw_img)
        normalized = _normalize_high_bit_depth(transposed)
        rgba = normalized.convert("RGBA")
        rgba.load()

        w, h = rgba.size
        return LoadedImage(
            path=path,
            width=int(w),
            height=int(h),
            depth=depth,
            exif_orientation=orientation,
            exif_warning=warning,
            rgba_bytes=rgba.tobytes("raw", "RGBA"),
            pil_image=rgba,
        )
