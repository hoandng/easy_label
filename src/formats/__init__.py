"""Annotation format adapters and default FormatRegistry."""

from __future__ import annotations

from src.formats.base import (
    AnnotationFormat,
    ExportOptions,
    FormatKind,
    FormatRegistry,
    format_decimal,
)
from src.formats.coco import CocoFormat
from src.formats.pascal_voc import PascalVocFormat
from src.formats.yolo import (
    YoloFormat,
    discover_and_load_yolo_classes,
    find_yolo_classes_file,
    load_classes_txt,
    load_data_yaml,
    save_classes_txt,
    save_data_yaml,
)
from src.formats.yolo_pose import (
    YoloPoseFormat,
    is_yolo_pose_label_file,
    load_keypoint_schema_from_yaml,
    save_pose_data_yaml,
)


def create_default_registry() -> FormatRegistry:
    """Create a FormatRegistry pre-populated with YOLO, YOLO-Pose, Pascal VOC, and COCO."""
    registry = FormatRegistry()
    registry.register(YoloFormat())
    registry.register(YoloPoseFormat())
    registry.register(PascalVocFormat())
    registry.register(CocoFormat())
    return registry


__all__ = [
    "AnnotationFormat",
    "CocoFormat",
    "ExportOptions",
    "FormatKind",
    "FormatRegistry",
    "PascalVocFormat",
    "YoloFormat",
    "YoloPoseFormat",
    "create_default_registry",
    "discover_and_load_yolo_classes",
    "find_yolo_classes_file",
    "format_decimal",
    "is_yolo_pose_label_file",
    "load_classes_txt",
    "load_data_yaml",
    "load_keypoint_schema_from_yaml",
    "save_classes_txt",
    "save_data_yaml",
    "save_pose_data_yaml",
]
