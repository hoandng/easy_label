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


def create_default_registry() -> FormatRegistry:
    """Create a FormatRegistry pre-populated with v1 formats (YOLO, Pascal VOC, COCO)."""
    registry = FormatRegistry()
    registry.register(YoloFormat())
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
    "create_default_registry",
    "discover_and_load_yolo_classes",
    "find_yolo_classes_file",
    "format_decimal",
    "load_classes_txt",
    "load_data_yaml",
    "save_classes_txt",
    "save_data_yaml",
]
