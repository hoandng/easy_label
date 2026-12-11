"""Shared pytest fixtures for Easy Label unit and UI tests."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from src.core import BBox2D, BBoxAnnotation, ClassRegistry, Dataset, ImageRecord
from src.services.image_loader import EXIF_ORIENTATION_TAG


@pytest.fixture
def sample_image_dir(tmp_path: Path) -> Path:
    """Create a temporary folder with RGB PNG, normal JPEG, EXIF-rotated JPEG, and 16-bit TIFF."""
    img_dir = tmp_path / "images"
    img_dir.mkdir()

    # 1. Standard 640x480 PNG
    png_img = Image.new("RGB", (640, 480), color=(40, 80, 120))
    png_img.save(img_dir / "img_1.png")

    # 2. Standard 320x240 JPEG
    jpg_img = Image.new("RGB", (320, 240), color=(180, 60, 60))
    jpg_img.save(img_dir / "img_2.jpg", format="JPEG")

    # 3. EXIF-rotated JPEG: raw 200x100 with Orientation=6 (90 deg CW) -> displayed 100x200
    exif_img = Image.new("RGB", (200, 100), color=(30, 180, 90))
    exif = exif_img.getexif()
    exif[EXIF_ORIENTATION_TAG] = 6
    exif_img.save(img_dir / "img_3_exif.jpg", format="JPEG", exif=exif.tobytes())

    # 4. 16-bit grayscale TIFF (128x96)
    tiff_16 = Image.new("I;16", (128, 96))
    for y in range(96):
        for x in range(128):
            tiff_16.putpixel((x, y), int((x / 127.0) * 65535))
    tiff_16.save(img_dir / "img_10_16bit.tif", format="TIFF")

    return img_dir


@pytest.fixture
def sample_dataset(sample_image_dir: Path) -> Dataset:
    """Create a Dataset with edge-case and sub-pixel bounding boxes."""
    classes = ClassRegistry()
    cat = classes.add("cat")
    dog = classes.add("dog")
    person = classes.add("person")

    rec1 = ImageRecord(
        image_path=sample_image_dir / "img_1.png",
        width=640,
        height=480,
        depth=3,
        annotations=[
            # Sub-pixel coordinates
            BBoxAnnotation(class_id=cat.id, geometry=BBox2D(12.375, 24.625, 198.875, 255.125)),
            # Full-image boundary box [0.0, 0.0, W, H] — tests zero off-by-one drift
            BBoxAnnotation(class_id=dog.id, geometry=BBox2D(0.0, 0.0, 640.0, 480.0)),
            # Touching top-left origin [0.0, 0.0]
            BBoxAnnotation(class_id=person.id, geometry=BBox2D(0.0, 0.0, 45.25, 80.75)),
            # Touching bottom-right corner [W, H]
            BBoxAnnotation(class_id=cat.id, geometry=BBox2D(510.125, 390.5, 640.0, 480.0)),
        ],
    )
    rec2 = ImageRecord(
        image_path=sample_image_dir / "img_2.jpg",
        width=320,
        height=240,
        depth=3,
        annotations=[
            BBoxAnnotation(class_id=dog.id, geometry=BBox2D(10.125, 15.875, 309.75, 224.25)),
        ],
    )
    return Dataset(images=[rec1, rec2], classes=classes, root_dir=sample_image_dir)
