"""QUndoCommand implementations ensuring single source of truth across UI views."""

from __future__ import annotations

from collections.abc import Callable

from PyQt6.QtGui import QUndoCommand

from src.core.geometry import BBox2D, Keypoint2D
from src.core.models import Annotation, BBoxAnnotation, ImageRecord

SyncCallback = Callable[[str | None], None]


class AddAnnotationCommand(QUndoCommand):
    """Undoable command to add a new annotation to an ImageRecord."""

    def __init__(
        self,
        record: ImageRecord,
        annotation: Annotation,
        on_sync: SyncCallback,
        text: str = "Add Bounding Box",
    ) -> None:
        super().__init__(text)
        self._record = record
        self._annotation = annotation
        self._on_sync = on_sync

    def redo(self) -> None:
        if self._record.get_annotation(self._annotation.id) is None:
            self._record.add_annotation(self._annotation)
        self._record.dirty = True
        self._on_sync(self._annotation.id)

    def undo(self) -> None:
        self._record.remove_annotation(self._annotation.id)
        self._record.dirty = True
        self._on_sync(None)


class DeleteAnnotationCommand(QUndoCommand):
    """Undoable command to remove an annotation from an ImageRecord."""

    def __init__(
        self,
        record: ImageRecord,
        annotation_id: str,
        on_sync: SyncCallback,
        text: str = "Delete Bounding Box",
    ) -> None:
        super().__init__(text)
        self._record = record
        self._annotation_id = annotation_id
        self._on_sync = on_sync
        self._removed_index: int | None = None
        self._removed_annotation: Annotation | None = None

    def redo(self) -> None:
        removed = self._record.remove_annotation(self._annotation_id)
        if removed is not None:
            self._removed_index, self._removed_annotation = removed
        self._record.dirty = True
        self._on_sync(None)

    def undo(self) -> None:
        if self._removed_annotation is not None:
            self._record.add_annotation(self._removed_annotation, index=self._removed_index)
            self._record.dirty = True
            self._on_sync(self._removed_annotation.id)


class UpdateGeometryCommand(QUndoCommand):
    """Undoable command to update a BBoxAnnotation's float64 geometry."""

    def __init__(
        self,
        record: ImageRecord,
        annotation_id: str,
        old_bbox: BBox2D,
        new_bbox: BBox2D,
        on_sync: SyncCallback,
        text: str = "Edit Bounding Box Geometry",
    ) -> None:
        super().__init__(text)
        self._record = record
        self._annotation_id = annotation_id
        self._old_bbox = old_bbox
        self._new_bbox = new_bbox
        self._on_sync = on_sync

    def _apply(self, bbox: BBox2D) -> None:
        ann = self._record.get_annotation(self._annotation_id)
        if ann is not None:
            if isinstance(ann, BBoxAnnotation):
                ann.bbox = bbox
            else:
                ann.geometry = bbox
            self._record.dirty = True
        self._on_sync(self._annotation_id)

    def redo(self) -> None:
        self._apply(self._new_bbox)

    def undo(self) -> None:
        self._apply(self._old_bbox)


class ChangeClassCommand(QUndoCommand):
    """Undoable command to change an annotation's assigned class ID."""

    def __init__(
        self,
        record: ImageRecord,
        annotation_id: str,
        old_class_id: int,
        new_class_id: int,
        on_sync: SyncCallback,
        text: str = "Change Annotation Class",
    ) -> None:
        super().__init__(text)
        self._record = record
        self._annotation_id = annotation_id
        self._old_class_id = old_class_id
        self._new_class_id = new_class_id
        self._on_sync = on_sync

    def _apply(self, class_id: int) -> None:
        ann = self._record.get_annotation(self._annotation_id)
        if ann is not None:
            ann.class_id = class_id
            self._record.dirty = True
        self._on_sync(self._annotation_id)

    def redo(self) -> None:
        self._apply(self._new_class_id)

    def undo(self) -> None:
        self._apply(self._old_class_id)


class UpdateKeypointsCommand(QUndoCommand):
    """Undoable command to update an annotation's keypoints (and optional enclosing BBox)."""

    def __init__(
        self,
        record: ImageRecord,
        annotation_id: str,
        old_bbox: BBox2D,
        new_bbox: BBox2D,
        old_keypoints: list[Keypoint2D],
        new_keypoints: list[Keypoint2D],
        on_sync: SyncCallback,
        text: str = "Edit Keypoints",
    ) -> None:
        super().__init__(text)
        self._record = record
        self._annotation_id = annotation_id
        self._old_bbox = old_bbox
        self._new_bbox = new_bbox
        self._old_keypoints = list(old_keypoints)
        self._new_keypoints = list(new_keypoints)
        self._on_sync = on_sync

    def _apply(self, bbox: BBox2D, keypoints: list[Keypoint2D]) -> None:
        ann = self._record.get_annotation(self._annotation_id)
        if ann is not None:
            if isinstance(ann, BBoxAnnotation):
                ann.bbox = bbox
                ann.keypoints = list(keypoints)
            else:
                ann.geometry = bbox
            self._record.dirty = True
        self._on_sync(self._annotation_id)

    def redo(self) -> None:
        self._apply(self._new_bbox, self._new_keypoints)

    def undo(self) -> None:
        self._apply(self._old_bbox, self._old_keypoints)
