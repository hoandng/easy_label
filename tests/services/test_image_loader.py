"""Tests for multi-format image loading, EXIF orientation transposition, and 16-bit TIFF."""

from __future__ import annotations

from pathlib import Path

from PIL import Image

from src.services.image_loader import (
    load_image,
    probe_image_metadata,
    scan_image_folder,
)


def test_exif_rotated_image_transposed_and_warns(sample_image_dir: Path) -> None:
    """Raw 200x100 JPEG with EXIF Orientation=6 must report 100x200 and emit a warning."""
    exif_path = sample_image_dir / "img_3_exif.jpg"

    meta = probe_image_metadata(exif_path)
    assert meta.exif_orientation == 6
    assert (meta.width, meta.height) == (100, 200)
    assert meta.exif_warning is not None

    loaded = load_image(exif_path)
    assert loaded.exif_orientation == 6
    assert (loaded.width, loaded.height) == (100, 200)
    assert loaded.exif_warning is not None
    assert len(loaded.rgba_bytes) == 100 * 200 * 4


def test_16bit_tiff_loading_preserves_dimensions_and_normalizes(sample_image_dir: Path) -> None:
    tiff_path = sample_image_dir / "img_10_16bit.tif"

    meta = probe_image_metadata(tiff_path)
    assert (meta.width, meta.height) == (128, 96)
    assert meta.depth == 1
    assert meta.exif_warning is None

    loaded = load_image(tiff_path)
    assert (loaded.width, loaded.height) == (128, 96)
    assert len(loaded.rgba_bytes) == 128 * 96 * 4
    # Left edge should be dark (~0), right edge bright (~255)
    assert loaded.pil_image.getpixel((0, 0))[0] == 0
    assert loaded.pil_image.getpixel((127, 0))[0] == 255


def test_multi_format_raster_loading(tmp_path: Path) -> None:
    """Verify BMP, WEBP, GIF, PPM, PGM, and 8-bit TIFF all load cleanly."""
    formats = [
        ("a.bmp", "RGB", "BMP"),
        ("b.webp", "RGB", "WEBP"),
        ("c.gif", "P", "GIF"),
        ("d.ppm", "RGB", "PPM"),
        ("e.pgm", "L", "PPM"),
        ("f.tiff", "RGB", "TIFF"),
    ]
    for name, mode, pil_fmt in formats:
        p = tmp_path / name
        Image.new(mode, (32, 24)).save(p, format=pil_fmt)
        loaded = load_image(p)
        assert (loaded.width, loaded.height) == (32, 24)
        assert len(loaded.rgba_bytes) == 32 * 24 * 4


def test_natural_sort_scan_image_folder(sample_image_dir: Path) -> None:
    files = scan_image_folder(sample_image_dir)
    names = [p.name for p in files]
    assert names == ["img_1.png", "img_2.jpg", "img_3_exif.jpg", "img_10_16bit.tif"]
