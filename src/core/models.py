"""Core domain models for Easy Label (pure Python, PyQt6-free)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.core.classes import ClassRegistry
from src.core.geometry import BBox2D, Geometry


def new_annotation_id() -> str:
    """Generate a unique string identifier for an annotation."""
    return uuid4().hex


@dataclass
class Annotation:
    """Base annotation model extensible to future geometries (OBB, Polygon, Keypoint)."""

    class_id: int
    geometry: Geometry
    id: str = field(default_factory=new_annotation_id)
    visible: bool = True
    difficult: bool = False
    truncated: bool = False
    pose: str = "Unspecified"
    attributes: dict[str, Any] = field(default_factory=dict)

    @property
    def geometry_type(self) -> str:
        return self.geometry.geometry_type

    def clone(self, *, keep_id: bool = True) -> Annotation:
        return Annotation(
            class_id=self.class_id,
            geometry=self.geometry,
            id=self.id if keep_id else new_annotation_id(),
            visible=self.visible,
            difficult=self.difficult,
            truncated=self.truncated,
            pose=self.pose,
            attributes=dict(self.attributes),
        )


@dataclass
class BBoxAnnotation(Annotation):
    """Concrete 2D axis-aligned bounding box annotation."""

    geometry: BBox2D = field(default_factory=lambda: BBox2D(0.0, 0.0, 1.0, 1.0))

    @property
    def bbox(self) -> BBox2D:
        return self.geometry

    @bbox.setter
    def bbox(self, value: BBox2D) -> None:
        self.geometry = value

    def clone(self, *, keep_id: bool = True) -> BBoxAnnotation:
        return BBoxAnnotation(
            class_id=self.class_id,
            geometry=self.geometry,
            id=self.id if keep_id else new_annotation_id(),
            visible=self.visible,
            difficult=self.difficult,
            truncated=self.truncated,
            pose=self.pose,
            attributes=dict(self.attributes),
        )


@dataclass
class ImageRecord:
    """Metadata and annotations associated with a single image in a dataset."""

    image_path: Path
    width: int = 0
    height: int = 0
    depth: int = 3
    annotations: list[Annotation] = field(default_factory=list)
    exif_orientation: int = 1
    dirty: bool = False
    label_path: Path | None = None
    image_id: int | None = None

    @property
    def filename(self) -> str:
        return self.image_path.name

    @property
    def stem(self) -> str:
        return self.image_path.stem

    @property
    def has_annotations(self) -> bool:
        return len(self.annotations) > 0

    @property
    def has_non_normal_exif(self) -> bool:
        return self.exif_orientation not in (0, 1)

    def get_annotation(self, annotation_id: str) -> Annotation | None:
        for ann in self.annotations:
            if ann.id == annotation_id:
                return ann
        return None

    def index_of(self, annotation_id: str) -> int | None:
        for idx, ann in enumerate(self.annotations):
            if ann.id == annotation_id:
                return idx
        return None

    def add_annotation(self, annotation: Annotation, index: int | None = None) -> None:
        if index is None or index >= len(self.annotations):
            self.annotations.append(annotation)
        else:
            self.annotations.insert(max(0, index), annotation)

    def remove_annotation(self, annotation_id: str) -> tuple[int, Annotation] | None:
        for idx, ann in enumerate(self.annotations):
            if ann.id == annotation_id:
                return idx, self.annotations.pop(idx)
        return None

    def bbox_annotations(self) -> list[BBoxAnnotation]:
        """Return all annotations that carry a BBox2D geometry."""
        result: list[BBoxAnnotation] = []
        for ann in self.annotations:
            if isinstance(ann, BBoxAnnotation):
                result.append(ann)
            elif isinstance(ann.geometry, BBox2D):
                result.append(
                    BBoxAnnotation(
                        class_id=ann.class_id,
                        geometry=ann.geometry,
                        id=ann.id,
                        visible=ann.visible,
                        difficult=ann.difficult,
                        truncated=ann.truncated,
                        pose=ann.pose,
                        attributes=dict(ann.attributes),
                    )
                )
        return result


@dataclass
class Dataset:
    """In-memory collection of images and their shared class registry."""

    images: list[ImageRecord] = field(default_factory=list)
    classes: ClassRegistry = field(default_factory=ClassRegistry)
    root_dir: Path | None = None
    label_dir: Path | None = None

    def find_by_filename(self, filename: str) -> ImageRecord | None:
        for rec in self.images:
            if rec.filename == filename:
                return rec
        return None

    def find_by_path(self, path: Path) -> ImageRecord | None:
        target = path.resolve()
        for rec in self.images:
            if rec.image_path.resolve() == target:
                return rec
        return None
