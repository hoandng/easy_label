"""Tests for YOLO-Pose & COCO Keypoints I/O, < 1e-6 px roundtrip precision, and auto-discovery."""

from __future__ import annotations

from pathlib import Path

import pytest
from PIL import Image

from src.core import (
    KPT_NOT_LABELED,
    KPT_OCCLUDED,
    KPT_VISIBLE,
    BBox2D,
    BBoxAnnotation,
    ClassRegistry,
    Dataset,
    ImageRecord,
    Keypoint2D,
    KeypointSchema,
    bbox_from_keypoints,
)
from src.formats import (
    CocoFormat,
    ExportOptions,
    YoloPoseFormat,
    load_keypoint_schema_from_yaml,
)
from src.services import ConverterService, WorkspaceService


def test_keypoint2d_geometry_and_auto_bbox() -> None:
    kpts = [
        Keypoint2D(0.0, 0.0, KPT_VISIBLE, name="top_left"),
        Keypoint2D(640.0, 12.375, KPT_VISIBLE, name="top_right"),
        Keypoint2D(620.625, 480.0, KPT_OCCLUDED, name="bottom_right"),
        Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name="bottom_left"),
    ]
    bbox = bbox_from_keypoints(kpts, 640.0, 480.0)
    assert bbox == BBox2D(0.0, 0.0, 640.0, 480.0)

    # Opt-in snap_to_pixel
    assert kpts[1].snap_to_pixel() == Keypoint2D(640.0, 12.0, KPT_VISIBLE, name="top_right")
    # Sub-pixel YOLO roundtrip
    xn, yn, vis = kpts[2].to_yolo(640.0, 480.0)
    restored = Keypoint2D.from_yolo(xn, yn, vis, 640.0, 480.0, name="bottom_right")
    assert restored.x == pytest.approx(620.625, abs=1e-9)
    assert restored.y == pytest.approx(480.0, abs=1e-9)
    assert restored.visibility == KPT_OCCLUDED


def test_yolo_pose_3dim_and_2dim_roundtrip_precision(tmp_path: Path) -> None:
    """Internal -> YOLO-Pose -> Internal must preserve BBox & all 4 CCCD corners < 1e-6 px."""
    img_path = tmp_path / "cccd.png"
    Image.new("RGB", (800, 600)).save(img_path)

    schema = KeypointSchema.four_corners()
    classes = ClassRegistry()
    cccd = classes.add("cccd")

    kpts = [
        Keypoint2D(0.0, 0.0, KPT_VISIBLE, name="top_left"),
        Keypoint2D(712.375, 45.625, KPT_VISIBLE, name="top_right"),
        Keypoint2D(800.0, 600.0, KPT_OCCLUDED, name="bottom_right"),
        Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name="bottom_left"),
    ]
    bbox = bbox_from_keypoints(kpts, 800.0, 600.0)
    assert bbox is not None

    ds = Dataset(
        images=[
            ImageRecord(
                image_path=img_path,
                width=800,
                height=600,
                annotations=[BBoxAnnotation(class_id=cccd.id, geometry=bbox, keypoints=kpts)],
            )
        ],
        classes=classes,
        keypoint_schema=schema,
        root_dir=tmp_path,
    )

    fmt = YoloPoseFormat()
    out_3d = tmp_path / "pose_3d"
    fmt.save_dataset(ds, out_3d, options=ExportOptions(yolo_precision=10))

    # Verify data.yaml contains kpt_shape: [4, 3]
    yaml_schema = load_keypoint_schema_from_yaml(out_3d / "data.yaml")
    assert yaml_schema is not None
    assert yaml_schema.kpt_shape == [4, 3]
    assert yaml_schema.names == ["top_left", "top_right", "bottom_right", "bottom_left"]
    assert yaml_schema.skeleton == [(0, 1), (1, 2), (2, 3), (3, 0)]

    # Reload into fresh dataset & check < 1e-6 px accuracy
    reloaded = Dataset(
        images=[ImageRecord(image_path=img_path, width=800, height=600)],
        classes=ClassRegistry(),
        root_dir=tmp_path,
    )
    fmt.load_dataset(reloaded, out_3d)
    assert len(reloaded.images[0].annotations) == 1
    rel_ann = reloaded.images[0].annotations[0]
    assert isinstance(rel_ann, BBoxAnnotation)
    assert len(rel_ann.keypoints) == 4
    for orig_kp, rel_kp in zip(kpts, rel_ann.keypoints):
        assert rel_kp.visibility == orig_kp.visibility
        assert abs(rel_kp.x - orig_kp.x) < 1e-6
        assert abs(rel_kp.y - orig_kp.y) < 1e-6

    # Also test 2-dim kpt_shape [4, 2]
    ds_2d = Dataset(
        images=ds.images,
        classes=classes,
        keypoint_schema=KeypointSchema(
            names=schema.names, dim=2, skeleton=schema.skeleton
        ),
        root_dir=tmp_path,
    )
    out_2d = tmp_path / "pose_2d"
    fmt.save_dataset(ds_2d, out_2d, options=ExportOptions(yolo_precision=10))
    txt_tokens = (out_2d / "cccd.txt").read_text(encoding="utf-8").strip().split()
    assert len(txt_tokens) == 5 + 4 * 2

    reloaded_2d = Dataset(
        images=[ImageRecord(image_path=img_path, width=800, height=600)],
        classes=ClassRegistry(),
        root_dir=tmp_path,
    )
    fmt.load_dataset(reloaded_2d, out_2d)
    rel_2d_kpts = reloaded_2d.images[0].annotations[0].keypoints
    assert abs(rel_2d_kpts[1].x - 712.375) < 1e-6
    assert abs(rel_2d_kpts[1].y - 45.625) < 1e-6
    assert rel_2d_kpts[3].visibility == KPT_NOT_LABELED


def test_yolo_pose_coco_cross_format_roundtrip_and_auto_discovery(tmp_path: Path) -> None:
    """YOLO-Pose -> COCO Keypoints -> YOLO-Pose preserves keypoints < 1e-6 px & auto-discovers."""
    img_dir = tmp_path / "ds" / "images" / "train"
    lbl_dir = tmp_path / "ds" / "labels" / "train"
    img_dir.mkdir(parents=True)
    img_path = img_dir / "card_1.png"
    Image.new("RGB", (640, 480)).save(img_path)

    classes = ClassRegistry()
    cccd = classes.add("cccd")
    kpts = [
        Keypoint2D(100.125, 80.25, KPT_VISIBLE, name="top_left"),
        Keypoint2D(520.625, 95.5, KPT_VISIBLE, name="top_right"),
        Keypoint2D(510.875, 360.75, KPT_VISIBLE, name="bottom_right"),
        Keypoint2D(90.375, 345.125, KPT_OCCLUDED, name="bottom_left"),
    ]
    bbox = bbox_from_keypoints(kpts, 640.0, 480.0)
    assert bbox is not None

    ds = Dataset(
        images=[
            ImageRecord(
                image_path=img_path,
                width=640,
                height=480,
                annotations=[BBoxAnnotation(class_id=cccd.id, geometry=bbox, keypoints=kpts)],
            )
        ],
        classes=classes,
        keypoint_schema=KeypointSchema.four_corners(),
        root_dir=img_dir,
    )

    YoloPoseFormat().save_dataset(ds, lbl_dir)

    # Auto-discovery must identify this folder uniquely as `yolo_pose` (NOT conflicting with `yolo`)
    ws = WorkspaceService()
    sources = ws.discover_sources_for_folder(img_dir)
    assert len(sources) == 1
    assert sources[0].format_name == "yolo_pose"
    assert sources[0].label_target == lbl_dir.resolve()

    # Cross-format conversion: YOLO-Pose -> COCO Keypoints -> YOLO-Pose
    conv = ConverterService()
    coco_path = tmp_path / "coco" / "annotations.json"
    yolo_pose_out = tmp_path / "pose_back"
    conv.convert_on_disk(img_dir, "yolo_pose", lbl_dir, "coco", coco_path)
    conv.convert_on_disk(img_dir, "coco", coco_path, "yolo_pose", yolo_pose_out)

    reloaded = Dataset(
        images=[ImageRecord(image_path=img_path, width=640, height=480)],
        classes=ClassRegistry(),
        root_dir=img_dir,
    )
    YoloPoseFormat().load_dataset(reloaded, yolo_pose_out)
    rel_ann = reloaded.images[0].annotations[0]
    assert isinstance(rel_ann, BBoxAnnotation)
    assert len(rel_ann.keypoints) == 4
    for orig_kp, rel_kp in zip(kpts, rel_ann.keypoints):
        assert rel_kp.visibility == orig_kp.visibility
        assert abs(rel_kp.x - orig_kp.x) < 1e-6
        assert abs(rel_kp.y - orig_kp.y) < 1e-6
