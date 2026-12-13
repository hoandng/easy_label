"""Unit tests for Pascal VOC XML adapter (float mode & rounded int mode)."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path

import pytest

from src.core import BBox2D, BBoxAnnotation, ClassRegistry, ImageRecord
from src.formats import ExportOptions, PascalVocFormat


def test_pascal_voc_float_and_int_modes(tmp_path: Path) -> None:
    reg = ClassRegistry()
    c0 = reg.add("car")
    rec = ImageRecord(
        image_path=tmp_path / "frame.png",
        width=640,
        height=480,
        depth=3,
        annotations=[
            BBoxAnnotation(
                class_id=c0.id,
                geometry=BBox2D(12.375, 24.625, 199.875, 300.125),
                difficult=True,
                truncated=True,
                pose="Frontal",
            )
        ],
    )
    fmt = PascalVocFormat()

    # Exact float mode
    float_xml = tmp_path / "frame_float.xml"
    fmt.save_image(rec, float_xml, reg, options=ExportOptions(voc_float_mode=True, voc_precision=8))
    root = ET.parse(float_xml).getroot()
    bnd = root.find("./object/bndbox")
    assert bnd is not None
    assert bnd.findtext("xmin") == "12.375"
    assert bnd.findtext("ymin") == "24.625"

    reloaded_float = fmt.load_image(rec, float_xml, ClassRegistry())
    assert len(reloaded_float) == 1
    assert reloaded_float[0].difficult is True
    assert reloaded_float[0].truncated is True
    assert reloaded_float[0].pose == "Frontal"
    assert reloaded_float[0].bbox.xmin == pytest.approx(12.375, abs=1e-9)

    # Standard rounded int mode
    int_xml = tmp_path / "frame_int.xml"
    fmt.save_image(rec, int_xml, reg, options=ExportOptions(voc_float_mode=False))
    root_int = ET.parse(int_xml).getroot()
    bnd_int = root_int.find("./object/bndbox")
    assert bnd_int is not None
    assert bnd_int.findtext("xmin") == "12"
    assert bnd_int.findtext("ymin") == "25"
    assert bnd_int.findtext("xmax") == "200"
    assert bnd_int.findtext("ymax") == "300"
