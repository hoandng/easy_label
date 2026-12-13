"""Unit tests for dataset-level COCO JSON adapter."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from src.core import ClassRegistry, Dataset
from src.formats import CocoFormat


def test_coco_save_and_load_dataset(sample_dataset: Dataset, tmp_path: Path) -> None:
    fmt = CocoFormat()
    json_path = tmp_path / "annotations.json"
    out = fmt.save_dataset(sample_dataset, json_path)
    assert out == json_path

    payload = json.loads(json_path.read_text(encoding="utf-8"))
    assert len(payload["images"]) == 2
    assert len(payload["categories"]) == 3
    assert len(payload["annotations"]) == 5

    # Reload into a fresh Dataset pointing to the same image root
    fresh = Dataset(classes=ClassRegistry(), root_dir=sample_dataset.root_dir)
    fmt.load_dataset(fresh, json_path)
    assert len(fresh.images) == 2
    assert fresh.classes.names() == sample_dataset.classes.names()
    assert len(fresh.images[0].annotations) == 4
    assert fresh.images[0].annotations[0].geometry.bounding_box().xmin == pytest.approx(12.375, abs=1e-9)
