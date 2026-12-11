"""Validation helpers for bounding boxes, annotations, and image records."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Literal

from src.core.classes import ClassRegistry
from src.core.geometry import BBox2D
from src.core.models import Annotation, ImageRecord

MIN_BOX_SIZE_EPS = 1e-6


@dataclass(frozen=True, slots=True)
class ValidationIssue:
    """Single validation diagnostic on a box, annotation, or image record."""

    level: Literal["error", "warning"]
    code: str
    message: str
    annotation_id: str | None = None


def validate_bbox(
    bbox: BBox2D,
    image_width: float,
    image_height: float,
    *,
    min_size: float = MIN_BOX_SIZE_EPS,
    annotation_id: str | None = None,
) -> list[ValidationIssue]:
    """Validate a BBox2D against image dimensions `[0.0, W] x [0.0, H]`."""
    issues: list[ValidationIssue] = []
    coords = (bbox.xmin, bbox.ymin, bbox.xmax, bbox.ymax)
    if not all(math.isfinite(c) for c in coords):
        issues.append(
            ValidationIssue(
                level="error",
                code="non_finite_coordinate",
                message="Bounding box contains NaN or infinite coordinates.",
                annotation_id=annotation_id,
            )
        )
        return issues

    if bbox.xmin >= bbox.xmax or bbox.ymin >= bbox.ymax:
        issues.append(
            ValidationIssue(
                level="error",
                code="inverted_or_zero_area",
                message=(
                    f"Bounding box has non-positive extent: "
                    f"({bbox.xmin}, {bbox.ymin}, {bbox.xmax}, {bbox.ymax})."
                ),
                annotation_id=annotation_id,
            )
        )
    elif bbox.width < min_size or bbox.height < min_size:
        issues.append(
            ValidationIssue(
                level="error",
                code="degenerate_size",
                message=(
                    f"Bounding box size ({bbox.width:.6f} x {bbox.height:.6f}) "
                    f"is smaller than minimum threshold ({min_size})."
                ),
                annotation_id=annotation_id,
            )
        )

    iw = float(image_width)
    ih = float(image_height)
    if iw > 0.0 and ih > 0.0:
        if bbox.xmin < 0.0 or bbox.ymin < 0.0 or bbox.xmax > iw or bbox.ymax > ih:
            issues.append(
                ValidationIssue(
                    level="warning",
                    code="out_of_bounds",
                    message=(
                        f"Bounding box ({bbox.xmin:.4f}, {bbox.ymin:.4f}, "
                        f"{bbox.xmax:.4f}, {bbox.ymax:.4f}) exceeds image bounds "
                        f"[0.0, {iw}] x [0.0, {ih}]."
                    ),
                    annotation_id=annotation_id,
                )
            )
    return issues


def clamp_and_validate_bbox(
    bbox: BBox2D,
    image_width: float,
    image_height: float,
    *,
    min_size: float = MIN_BOX_SIZE_EPS,
) -> BBox2D | None:
    """Clamp `bbox` to `[0.0, W] x [0.0, H]` and return it if valid, else `None`."""
    coords = (bbox.xmin, bbox.ymin, bbox.xmax, bbox.ymax)
    if not all(math.isfinite(c) for c in coords):
        return None
    if image_width <= 0.0 or image_height <= 0.0:
        return None
    clamped = bbox.clamp(image_width, image_height)
    if not clamped.is_valid(min_size=min_size):
        return None
    return clamped


def validate_annotation(
    annotation: Annotation,
    image_width: float,
    image_height: float,
    classes: ClassRegistry | None = None,
    *,
    min_size: float = MIN_BOX_SIZE_EPS,
) -> list[ValidationIssue]:
    """Validate an annotation's geometry and class membership."""
    issues = validate_bbox(
        annotation.geometry.bounding_box(),
        image_width,
        image_height,
        min_size=min_size,
        annotation_id=annotation.id,
    )
    if classes is not None and classes.get_by_id(annotation.class_id) is None:
        issues.append(
            ValidationIssue(
                level="error",
                code="unknown_class",
                message=f"Annotation references unknown class ID {annotation.class_id}.",
                annotation_id=annotation.id,
            )
        )
    return issues


def validate_image_record(
    record: ImageRecord,
    classes: ClassRegistry | None = None,
    *,
    min_size: float = MIN_BOX_SIZE_EPS,
) -> list[ValidationIssue]:
    """Validate all annotations on an ImageRecord."""
    issues: list[ValidationIssue] = []
    if record.width <= 0 or record.height <= 0:
        issues.append(
            ValidationIssue(
                level="error",
                code="invalid_image_dimensions",
                message=f"Invalid image dimensions: {record.width}x{record.height}.",
            )
        )
        return issues

    seen_ids: set[str] = set()
    for ann in record.annotations:
        if ann.id in seen_ids:
            issues.append(
                ValidationIssue(
                    level="error",
                    code="duplicate_annotation_id",
                    message=f"Duplicate annotation ID '{ann.id}'.",
                    annotation_id=ann.id,
                )
            )
        seen_ids.add(ann.id)
        issues.extend(
            validate_annotation(
                ann,
                record.width,
                record.height,
                classes=classes,
                min_size=min_size,
            )
        )
    return issues
