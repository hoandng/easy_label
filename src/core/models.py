"""Core domain models for Easy Label (pure Python, PyQt6-free)."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from uuid import uuid4

from src.core.classes import ClassRegistry
from src.core.geometry import BBox2D, Geometry, Keypoint2D


@dataclass
class KeypointSchema:
    """Defines ordered keypoint names, dimensionality (2 or 3), and skeleton links."""

    names: list[str] = field(
        default_factory=lambda: ["top_left", "top_right", "bottom_right", "bottom_left"]
    )
    dim: int = 3  # 3 = (x, y, visibility), 2 = (x, y)
    skeleton: list[tuple[int, int]] = field(
        default_factory=lambda: [(0, 1), (1, 2), (2, 3), (3, 0)]
    )

    @property
    def num_keypoints(self) -> int:
        return len(self.names)

    @property
    def kpt_shape(self) -> list[int]:
        return [len(self.names), 2 if int(self.dim) == 2 else 3]

    def name_for(self, index: int) -> str:
        if 0 <= index < len(self.names):
            return self.names[index]
        return f"kp_{index + 1}"

    def clone(self) -> KeypointSchema:
        return KeypointSchema(
            names=list(self.names),
            dim=self.dim,
            skeleton=[(int(a), int(b)) for a, b in self.skeleton],
        )

    @classmethod
    def four_corners(cls) -> KeypointSchema:
        """Preset for 4-corner objects (CCCD / ID cards, documents, license plates)."""
        return cls(
            names=["top_left", "top_right", "bottom_right", "bottom_left"],
            dim=3,
            skeleton=[(0, 1), (1, 2), (2, 3), (3, 0)],
        )

    @classmethod
    def coco_pose_17(cls) -> KeypointSchema:
        """Preset for standard COCO 17-keypoint human pose."""
        return cls(
            names=[
                "nose",
                "left_eye",
                "right_eye",
                "left_ear",
                "right_ear",
                "left_shoulder",
                "right_shoulder",
                "left_elbow",
                "right_elbow",
                "left_wrist",
                "right_wrist",
                "left_hip",
                "right_hip",
                "left_knee",
                "right_knee",
                "left_ankle",
                "right_ankle",
            ],
            dim=3,
            skeleton=[
                (0, 1), (0, 2), (1, 3), (2, 4),
                (5, 6), (5, 7), (7, 9), (6, 8), (8, 10),
                (5, 11), (6, 12), (11, 12),
                (11, 13), (13, 15), (12, 14), (14, 16),
            ],
        )

    @classmethod
    def custom(cls, count: int, *, dim: int = 3, closed_loop: bool = False) -> KeypointSchema:
        n = max(1, int(count))
        names = [f"kp_{i + 1}" for i in range(n)]
        skeleton = [(i, i + 1) for i in range(n - 1)]
        if closed_loop and n >= 3:
            skeleton.append((n - 1, 0))
        return cls(names=names, dim=2 if int(dim) == 2 else 3, skeleton=skeleton)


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
    """Concrete 2D axis-aligned bounding box annotation with optional ordered keypoints."""

    geometry: BBox2D = field(default_factory=lambda: BBox2D(0.0, 0.0, 1.0, 1.0))
    keypoints: list[Keypoint2D] = field(default_factory=list)

    @property
    def bbox(self) -> BBox2D:
        return self.geometry

    @bbox.setter
    def bbox(self, value: BBox2D) -> None:
        self.geometry = value

    @property
    def has_keypoints(self) -> bool:
        return len(self.keypoints) > 0

    def clone(self, *, keep_id: bool = True) -> BBoxAnnotation:
        return BBoxAnnotation(
            class_id=self.class_id,
            geometry=self.geometry,
            keypoints=list(self.keypoints),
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
    """In-memory collection of images, shared class registry, and keypoint schema."""

    images: list[ImageRecord] = field(default_factory=list)
    classes: ClassRegistry = field(default_factory=ClassRegistry)
    keypoint_schema: KeypointSchema = field(default_factory=KeypointSchema.four_corners)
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
