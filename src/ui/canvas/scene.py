"""AnnotationScene managing the background pixmap and float64 annotation items."""

from __future__ import annotations

from PyQt6.QtCore import QRectF
from PyQt6.QtGui import QPixmap
from PyQt6.QtWidgets import QGraphicsPixmapItem, QGraphicsScene

from src.core.classes import ClassRegistry
from src.core.geometry import BBox2D
from src.core.models import Annotation, BBoxAnnotation
from src.ui.canvas.items.bbox_item import BBoxItem


class AnnotationScene(QGraphicsScene):
    """QGraphicsScene whose scene coordinate system equals original image pixels `[0, W] x [0, H]`."""

    def __init__(self, parent=None) -> None:
        super().__init__(parent)
        self._pixmap_item: QGraphicsPixmapItem = QGraphicsPixmapItem()
        self._pixmap_item.setZValue(0.0)
        self.addItem(self._pixmap_item)

        self._items_by_id: dict[str, BBoxItem] = {}
        self._selected_id: str | None = None

        self.image_width: int = 0
        self.image_height: int = 0

        self.show_center: bool = True
        self.show_labels: bool = True
        self.show_dimensions: bool = True
        self.show_keypoints: bool = True
        self.keypoint_skeleton: list[tuple[int, int]] = [(0, 1), (1, 2), (2, 3), (3, 0)]

    @property
    def background_pixmap(self) -> QPixmap:
        return self._pixmap_item.pixmap()

    @property
    def selected_id(self) -> str | None:
        return self._selected_id

    @property
    def image_rect(self) -> QRectF:
        """Exact image extent `[0, W] x [0, H]` in float64 image pixel coordinates."""
        if self.image_width <= 0 or self.image_height <= 0:
            return QRectF()
        return QRectF(0.0, 0.0, float(self.image_width), float(self.image_height))

    def set_image(self, pixmap: QPixmap) -> None:
        """Replace background image and clear existing annotation items."""
        self.clear_annotations()
        self._pixmap_item.setPixmap(pixmap)
        self._pixmap_item.setPos(0.0, 0.0)
        self.image_width = pixmap.width()
        self.image_height = pixmap.height()
        self.setSceneRect(QRectF(0.0, 0.0, float(self.image_width), float(self.image_height)))

    def clear_image(self) -> None:
        self.clear_annotations()
        self._pixmap_item.setPixmap(QPixmap())
        self.image_width = 0
        self.image_height = 0
        self.setSceneRect(QRectF())

    def clear_annotations(self) -> None:
        for item in list(self._items_by_id.values()):
            self.removeItem(item)
        self._items_by_id.clear()
        self._selected_id = None

    def get_item(self, annotation_id: str) -> BBoxItem | None:
        return self._items_by_id.get(annotation_id)

    def all_items(self) -> list[BBoxItem]:
        return list(self._items_by_id.values())

    def sync_annotations(
        self,
        annotations: list[Annotation],
        classes: ClassRegistry,
        *,
        preserve_selection: bool = True,
    ) -> None:
        """Synchronize scene items cleanly against the authoritative `ImageRecord.annotations`."""
        prev_selected = self._selected_id if preserve_selection else None
        self.clear_annotations()

        for ann in annotations:
            self.add_annotation_item(ann, classes)

        if prev_selected is not None and prev_selected in self._items_by_id:
            self.set_selected_id(prev_selected)

    def add_annotation_item(self, ann: Annotation, classes: ClassRegistry) -> BBoxItem:
        cls_item = classes.get_by_id(ann.class_id)
        cls_name = cls_item.name if cls_item is not None else f"class_{ann.class_id}"
        color = cls_item.color if cls_item is not None else "#FF5252"
        cls_visible = cls_item.visible if cls_item is not None else True

        bbox = ann.bbox if isinstance(ann, BBoxAnnotation) else ann.geometry.bounding_box()
        keypoints = list(ann.keypoints) if isinstance(ann, BBoxAnnotation) else []
        item = BBoxItem(
            annotation_id=ann.id,
            class_id=ann.class_id,
            bbox=bbox,
            keypoints=keypoints,
            skeleton=self.keypoint_skeleton,
            class_name=cls_name,
            color=color,
            show_center=self.show_center,
            show_label=self.show_labels,
            show_dimensions=self.show_dimensions,
            show_keypoints=self.show_keypoints,
        )
        item.setVisible(ann.visible and cls_visible)
        self.addItem(item)
        self._items_by_id[ann.id] = item
        return item

    def remove_annotation_item(self, annotation_id: str) -> None:
        item = self._items_by_id.pop(annotation_id, None)
        if item is not None:
            self.removeItem(item)
        if self._selected_id == annotation_id:
            self._selected_id = None

    def update_annotation_geometry(self, annotation_id: str, bbox: BBox2D) -> None:
        item = self._items_by_id.get(annotation_id)
        if item is not None:
            item.set_geometry_model(bbox)

    def refresh_styles(self, annotations: list[Annotation], classes: ClassRegistry) -> None:
        """Refresh overlay toggles, colors, class names, and visibility flags without recreating items."""
        ann_map = {a.id: a for a in annotations}
        for ann_id, item in self._items_by_id.items():
            ann = ann_map.get(ann_id)
            if ann is None:
                continue
            cls_item = classes.get_by_id(ann.class_id)
            cls_name = cls_item.name if cls_item is not None else f"class_{ann.class_id}"
            color = cls_item.color if cls_item is not None else "#FF5252"
            cls_visible = cls_item.visible if cls_item is not None else True
            item.class_id = ann.class_id
            item.update_appearance(
                class_name=cls_name,
                color=color,
                show_center=self.show_center,
                show_label=self.show_labels,
                show_dimensions=self.show_dimensions,
                show_keypoints=self.show_keypoints,
                skeleton=self.keypoint_skeleton,
            )
            item.setVisible(ann.visible and cls_visible)
            if not item.isVisible() and self._selected_id == ann_id:
                self.set_selected_id(None)

    def set_selected_id(self, annotation_id: str | None) -> None:
        if self._selected_id == annotation_id:
            return
        if self._selected_id is not None:
            prev = self._items_by_id.get(self._selected_id)
            if prev is not None:
                prev.set_selected_state(False)
        self._selected_id = annotation_id
        if annotation_id is not None:
            cur = self._items_by_id.get(annotation_id)
            if cur is not None:
                cur.set_selected_state(True)
            else:
                self._selected_id = None
