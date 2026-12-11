"""Mandatory roundtrip coordinate precision tests (< 1e-6 px across YOLO, COCO, VOC)."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.core import ClassRegistry, Dataset, ImageRecord
from src.formats import CocoFormat, ExportOptions, PascalVocFormat, YoloFormat
from src.services import ConverterService


def _clone_empty_records(source: Dataset) -> Dataset:
    return Dataset(
        images=[
            ImageRecord(
                image_path=r.image_path,
                width=r.width,
                height=r.height,
                depth=r.depth,
            )
            for r in source.images
        ],
        classes=ClassRegistry(),
        root_dir=source.root_dir,
    )


def _assert_datasets_match(
    original: Dataset,
    reloaded: Dataset,
    *,
    tol_px: float,
) -> None:
    assert len(reloaded.images) == len(original.images)
    for orig_rec, rel_rec in zip(original.images, reloaded.images):
        assert len(rel_rec.annotations) == len(orig_rec.annotations)
        for orig_ann, rel_ann in zip(orig_rec.annotations, rel_rec.annotations):
            orig_cls = original.classes.get_by_id(orig_ann.class_id)
            rel_cls = reloaded.classes.get_by_id(rel_ann.class_id)
            assert orig_cls is not None and rel_cls is not None
            assert orig_cls.name == rel_cls.name

            ob = orig_ann.geometry.bounding_box()
            rb = rel_ann.geometry.bounding_box()
            assert abs(ob.xmin - rb.xmin) < tol_px
            assert abs(ob.ymin - rb.ymin) < tol_px
            assert abs(ob.xmax - rb.xmax) < tol_px
            assert abs(ob.ymax - rb.ymax) < tol_px


def test_roundtrip_yolo_precision(sample_dataset: Dataset, tmp_path: Path) -> None:
    fmt = YoloFormat()
    yolo_dir = tmp_path / "yolo_labels"
    fmt.save_dataset(sample_dataset, yolo_dir, options=ExportOptions(yolo_precision=10))

    reloaded = _clone_empty_records(sample_dataset)
    fmt.load_dataset(reloaded, yolo_dir)
    _assert_datasets_match(sample_dataset, reloaded, tol_px=1e-6)


def test_roundtrip_coco_precision(sample_dataset: Dataset, tmp_path: Path) -> None:
    fmt = CocoFormat()
    coco_json = tmp_path / "coco" / "annotations.json"
    fmt.save_dataset(sample_dataset, coco_json)

    reloaded = _clone_empty_records(sample_dataset)
    fmt.load_dataset(reloaded, coco_json)
    _assert_datasets_match(sample_dataset, reloaded, tol_px=1e-6)


def test_roundtrip_pascal_voc_float_precision(sample_dataset: Dataset, tmp_path: Path) -> None:
    fmt = PascalVocFormat()
    voc_dir = tmp_path / "voc_float"
    fmt.save_dataset(
        sample_dataset,
        voc_dir,
        options=ExportOptions(voc_float_mode=True, voc_precision=8),
    )

    reloaded = _clone_empty_records(sample_dataset)
    fmt.load_dataset(reloaded, voc_dir)
    _assert_datasets_match(sample_dataset, reloaded, tol_px=1e-6)


def test_roundtrip_pascal_voc_int_tolerance(sample_dataset: Dataset, tmp_path: Path) -> None:
    fmt = PascalVocFormat()
    voc_dir = tmp_path / "voc_int"
    fmt.save_dataset(sample_dataset, voc_dir, options=ExportOptions(voc_float_mode=False))

    reloaded = _clone_empty_records(sample_dataset)
    fmt.load_dataset(reloaded, voc_dir)
    _assert_datasets_match(sample_dataset, reloaded, tol_px=0.500001)


def test_cross_format_converter_chain_precision(sample_dataset: Dataset, tmp_path: Path) -> None:
    """Lossless chain: Internal -> YOLO -> COCO -> Pascal VOC (float) -> YOLO (< 1e-6 px)."""
    converter = ConverterService()
    opts = ExportOptions(yolo_precision=10, voc_float_mode=True, voc_precision=8)

    yolo_1 = tmp_path / "step1_yolo"
    coco_2 = tmp_path / "step2_coco" / "annotations.json"
    voc_3 = tmp_path / "step3_voc"
    yolo_4 = tmp_path / "step4_yolo"

    assert sample_dataset.root_dir is not None
    converter.export_dataset(sample_dataset, "yolo", yolo_1, options=opts)
    converter.convert_on_disk(sample_dataset.root_dir, "yolo", yolo_1, "coco", coco_2, options=opts)
    converter.convert_on_disk(sample_dataset.root_dir, "coco", coco_2, "pascal_voc", voc_3, options=opts)
    converter.convert_on_disk(sample_dataset.root_dir, "pascal_voc", voc_3, "yolo", yolo_4, options=opts)

    reloaded = _clone_empty_records(sample_dataset)
    YoloFormat().load_dataset(reloaded, yolo_4)
    _assert_datasets_match(sample_dataset, reloaded, tol_px=1e-6)
