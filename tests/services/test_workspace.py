"""Tests for WorkspaceService folder scanning, saving, filtering, and format switching."""

from __future__ import annotations

from pathlib import Path

from src.core import BBox2D, BBoxAnnotation
from src.services import WorkspaceService


def test_workspace_open_save_and_filter(sample_image_dir: Path, tmp_path: Path) -> None:
    label_dir = tmp_path / "labels"
    ws = WorkspaceService()
    ws.open_folder(sample_image_dir, label_target=label_dir, format_name="yolo")

    assert len(ws.dataset.images) == 4
    cls = ws.dataset.classes.add("person")

    rec0 = ws.dataset.images[0]
    ws.ensure_record_loaded(rec0)
    assert (rec0.width, rec0.height) == (640, 480)

    rec0.add_annotation(BBoxAnnotation(class_id=cls.id, geometry=BBox2D(10.5, 20.5, 110.5, 220.5)))
    rec0.dirty = True

    out_path = ws.save_record(rec0)
    assert out_path.is_file()
    assert (label_dir / "classes.txt").is_file()
    assert rec0.dirty is False

    # Filtering
    assert ws.filtered_indices(filter_mode="all") == [0, 1, 2, 3]
    assert ws.filtered_indices(filter_mode="labeled") == [0]
    assert ws.filtered_indices(filter_mode="unlabeled") == [1, 2, 3]
    assert ws.filtered_indices(search_text="exif") == [2]

    # Reload in fresh WorkspaceService to verify persistence
    ws2 = WorkspaceService()
    ws2.open_folder(sample_image_dir, label_target=label_dir, format_name="yolo")
    assert ws2.dataset.classes.names() == ["person"]
    assert len(ws2.dataset.images[0].annotations) == 1
    assert ws2.dataset.images[0].annotations[0].geometry.bounding_box().xmin == 10.5


def test_workspace_coco_dataset_save_and_reload(sample_image_dir: Path, tmp_path: Path) -> None:
    coco_file = tmp_path / "dataset.json"
    ws = WorkspaceService()
    ws.open_folder(sample_image_dir, label_target=coco_file, format_name="coco")
    cls = ws.dataset.classes.add("widget")

    rec = ws.dataset.images[0]
    ws.ensure_record_loaded(rec)
    rec.add_annotation(BBoxAnnotation(class_id=cls.id, geometry=BBox2D(5.25, 6.75, 55.25, 66.75)))
    saved = ws.save_record(rec)
    assert saved == coco_file
    assert coco_file.is_file()

    ws_reload = WorkspaceService()
    ws_reload.open_folder(sample_image_dir, label_target=coco_file, format_name="coco")
    assert ws_reload.dataset.classes.names() == ["widget"]
    assert len(ws_reload.dataset.images[0].annotations) == 1
