"""Unit tests for YOLO format adapter (.txt + classes.txt / data.yaml)."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core import BBox2D, BBoxAnnotation, ClassRegistry, ImageRecord
from src.formats import (
    ExportOptions,
    YoloFormat,
    load_classes_txt,
    load_data_yaml,
    save_classes_txt,
    save_data_yaml,
)


def test_yolo_classes_txt_and_data_yaml(tmp_path: Path) -> None:
    reg = ClassRegistry()
    reg.add("cat")
    reg.add("dog")
    reg.add("bird")

    txt_path = save_classes_txt(tmp_path / "classes.txt", reg)
    loaded_txt = load_classes_txt(txt_path)
    assert loaded_txt.names() == ["cat", "dog", "bird"]

    yaml_path = save_data_yaml(tmp_path / "data.yaml", reg, dataset_root=tmp_path)
    loaded_yaml = load_data_yaml(yaml_path)
    assert loaded_yaml.names() == ["cat", "dog", "bird"]

    # Also test list-style `names` in data.yaml
    list_yaml = tmp_path / "list_data.yaml"
    list_yaml.write_text("names:\n  - alpha\n  - beta\n", encoding="utf-8")
    assert load_data_yaml(list_yaml).names() == ["alpha", "beta"]


def test_yolo_no_scientific_notation_and_edge_cases(tmp_path: Path) -> None:
    reg = ClassRegistry()
    c0 = reg.add("tiny")
    rec = ImageRecord(
        image_path=tmp_path / "a.png",
        width=10000,
        height=10000,
        annotations=[
            BBoxAnnotation(class_id=c0.id, geometry=BBox2D(0.0, 0.0, 0.5, 0.5)),
            BBoxAnnotation(class_id=c0.id, geometry=BBox2D(0.0, 0.0, 10000.0, 10000.0)),
        ],
    )
    fmt = YoloFormat()
    lbl_path = tmp_path / "a.txt"
    fmt.save_image(rec, lbl_path, reg, options=ExportOptions(yolo_precision=10))

    raw = lbl_path.read_text(encoding="utf-8")
    assert "e-" not in raw.lower()

    loaded = fmt.load_image(rec, lbl_path, reg)
    assert len(loaded) == 2
    assert loaded[0].bbox.xmin == pytest.approx(0.0, abs=1e-6)
    assert loaded[0].bbox.xmax == pytest.approx(0.5, abs=1e-6)
    assert loaded[1].bbox == BBox2D(0.0, 0.0, 10000.0, 10000.0)
