"""Pure-Python core layer (geometry, models, classes, validation)."""

from __future__ import annotations

from src.core.classes import DEFAULT_COLOR_PALETTE, ClassRegistry, LabelClass
from src.core.geometry import (
    KPT_NOT_LABELED,
    KPT_OCCLUDED,
    KPT_VISIBLE,
    BBox2D,
    Geometry,
    Keypoint2D,
    bbox_from_keypoints,
    clamp_coord,
    snap_coord,
)
from src.core.models import (
    Annotation,
    BBoxAnnotation,
    Dataset,
    ImageRecord,
    KeypointSchema,
    new_annotation_id,
)
from src.core.validation import (
    MIN_BOX_SIZE_EPS,
    ValidationIssue,
    clamp_and_validate_bbox,
    validate_annotation,
    validate_bbox,
    validate_image_record,
)

__all__ = [
    "Annotation",
    "BBox2D",
    "BBoxAnnotation",
    "ClassRegistry",
    "DEFAULT_COLOR_PALETTE",
    "Dataset",
    "Geometry",
    "ImageRecord",
    "KPT_NOT_LABELED",
    "KPT_OCCLUDED",
    "KPT_VISIBLE",
    "Keypoint2D",
    "KeypointSchema",
    "LabelClass",
    "MIN_BOX_SIZE_EPS",
    "ValidationIssue",
    "bbox_from_keypoints",
    "clamp_and_validate_bbox",
    "clamp_coord",
    "new_annotation_id",
    "snap_coord",
    "validate_annotation",
    "validate_bbox",
    "validate_image_record",
]
