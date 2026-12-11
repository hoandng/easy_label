"""Select, move, and precision-resize tool operating strictly in float64 image space."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QMouseEvent

from src.core.geometry import BBox2D, clamp_coord, snap_coord
from src.ui.canvas.items.bbox_item import BBoxItem
from src.ui.canvas.items.handle_item import HandlePosition, ResizeHandleItem
from src.ui.canvas.tools.base_tool import BaseTool

MIN_INTERACTIVE_BOX_SIZE = 1e-3


class SelectTool(BaseTool):
    """Handles selecting, dragging, and 8-handle resizing of BBoxItems."""

    name = "select"

    def __init__(self, view) -> None:
        super().__init__(view)
        self._mode: str = "idle"  # "idle" | "move" | "resize"
        self._active_item: BBoxItem | None = None
        self._active_handle: HandlePosition | None = None
        self._press_scene_pos: QPointF = QPointF()
        self._start_bbox: BBox2D | None = None

    def cancel(self) -> None:
        if self._active_item is not None and self._start_bbox is not None:
            self._active_item.set_geometry_model(self._start_bbox)
            self.view.geometry_preview_changed.emit(
                self._active_item.annotation_id, self._start_bbox
            )
        self._mode = "idle"
        self._active_item = None
        self._active_handle = None
        self._start_bbox = None

    def _hit_test(self, event: QMouseEvent) -> tuple[BBoxItem | None, HandlePosition | None]:
        """Find topmost ResizeHandleItem or BBoxItem under the viewport click position."""
        vp_pt = event.position().toPoint()
        items = self.view.items(vp_pt)
        for item in items:
            if isinstance(item, ResizeHandleItem) and item.isVisible():
                parent = item.parentItem()
                if isinstance(parent, BBoxItem) and parent.isVisible():
                    return parent, item.handle_position
        for item in items:
            if isinstance(item, BBoxItem) and item.isVisible():
                return item, None
        return None, None

    def mouse_press(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        item, handle_pos = self._hit_test(event)
        scene = self.view.annotation_scene

        if item is None:
            scene.set_selected_id(None)
            self.view.selection_changed.emit(None)
            return True

        scene.set_selected_id(item.annotation_id)
        self.view.selection_changed.emit(item.annotation_id)

        self._active_item = item
        self._start_bbox = item.geometry_model()
        self._press_scene_pos = QPointF(scene_pos)

        if handle_pos is not None:
            self._mode = "resize"
            self._active_handle = handle_pos
        else:
            self._mode = "move"
            self._active_handle = None
        return True

    def mouse_move(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if self._mode == "idle" or self._active_item is None or self._start_bbox is None:
            return False

        img_w = float(self.view.annotation_scene.image_width)
        img_h = float(self.view.annotation_scene.image_height)
        if img_w <= 0.0 or img_h <= 0.0:
            return False

        snap = self.view.snap_to_pixel

        if self._mode == "move":
            dx = float(scene_pos.x() - self._press_scene_pos.x())
            dy = float(scene_pos.y() - self._press_scene_pos.y())
            moved = self._start_bbox.translated_clamped(dx, dy, img_w, img_h)
            if snap:
                snapped_xmin = clamp_coord(snap_coord(moved.xmin, True), max(0.0, img_w - moved.width))
                snapped_ymin = clamp_coord(snap_coord(moved.ymin, True), max(0.0, img_h - moved.height))
                moved = BBox2D(
                    snapped_xmin,
                    snapped_ymin,
                    min(snapped_xmin + moved.width, img_w),
                    min(snapped_ymin + moved.height, img_h),
                )
            self._active_item.set_geometry_model(moved)
            self.view.geometry_preview_changed.emit(self._active_item.annotation_id, moved)
            return True

        if self._mode == "resize" and self._active_handle is not None:
            cx = clamp_coord(snap_coord(float(scene_pos.x()), snap), img_w)
            cy = clamp_coord(snap_coord(float(scene_pos.y()), snap), img_h)
            resized = self._compute_resized_bbox(self._start_bbox, self._active_handle, cx, cy, img_w, img_h)
            if resized is not None:
                self._active_item.set_geometry_model(resized)
                self.view.geometry_preview_changed.emit(self._active_item.annotation_id, resized)
            return True

        return False

    def mouse_release(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if event.button() != Qt.MouseButton.LeftButton or self._mode == "idle":
            return False

        item = self._active_item
        old_bbox = self._start_bbox
        self._mode = "idle"
        self._active_item = None
        self._active_handle = None
        self._start_bbox = None

        if item is not None and old_bbox is not None:
            new_bbox = item.geometry_model()
            if new_bbox != old_bbox:
                self.view.geometry_edit_finished.emit(item.annotation_id, old_bbox, new_bbox)
        return True

    def mouse_double_click(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if event.button() != Qt.MouseButton.LeftButton:
            return False
        item, handle_pos = self._hit_test(event)
        if item is not None and handle_pos is None:
            self.view.edit_class_requested.emit(item.annotation_id)
            return True
        return False

    @staticmethod
    def _compute_resized_bbox(
        start: BBox2D,
        handle: HandlePosition,
        x: float,
        y: float,
        img_w: float,
        img_h: float,
    ) -> BBox2D | None:
        xmin, ymin, xmax, ymax = start.to_xyxy()

        if handle in (HandlePosition.TOP_LEFT, HandlePosition.LEFT, HandlePosition.BOTTOM_LEFT):
            xmin = x
        if handle in (HandlePosition.TOP_RIGHT, HandlePosition.RIGHT, HandlePosition.BOTTOM_RIGHT):
            xmax = x
        if handle in (HandlePosition.TOP_LEFT, HandlePosition.TOP, HandlePosition.TOP_RIGHT):
            ymin = y
        if handle in (HandlePosition.BOTTOM_LEFT, HandlePosition.BOTTOM, HandlePosition.BOTTOM_RIGHT):
            ymax = y

        # Normalize if user dragged a handle across the opposite edge.
        bbox = BBox2D.from_points(xmin, ymin, xmax, ymax).clamp(img_w, img_h)
        if not bbox.is_valid(min_size=MIN_INTERACTIVE_BOX_SIZE):
            return None
        return bbox
