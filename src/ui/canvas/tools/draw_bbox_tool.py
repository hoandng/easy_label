"""Dual-mode bounding box creation tool supporting both Click-Drag and 2-Click."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPoint, QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QKeyEvent, QMouseEvent, QPen
from PyQt6.QtWidgets import QGraphicsRectItem

from src.core.geometry import BBox2D, clamp_coord, snap_coord
from src.ui.canvas.tools.base_tool import BaseTool

CLICK_DRAG_THRESHOLD_PX = 5.0
MIN_DRAWN_BOX_SIZE = 1e-3


class DrawBBoxTool(BaseTool):
    """Creates a `BBox2D` seamlessly via either Click-Drag or 2-Click interaction."""

    name = "draw_bbox"

    def __init__(self, view) -> None:
        super().__init__(view)
        self._state: str = "idle"  # "idle" | "pressed_first" | "awaiting_second_click"
        self._anchor_scene: QPointF | None = None
        self._press_viewport: QPoint | None = None
        self._preview_item: QGraphicsRectItem | None = None

    def cursor(self) -> Qt.CursorShape:
        return Qt.CursorShape.CrossCursor

    def _clamped_point(self, scene_pos: QPointF) -> QPointF:
        img_w = float(self.view.annotation_scene.image_width)
        img_h = float(self.view.annotation_scene.image_height)
        snap = self.view.snap_to_pixel
        x = clamp_coord(snap_coord(float(scene_pos.x()), snap), img_w)
        y = clamp_coord(snap_coord(float(scene_pos.y()), snap), img_h)
        return QPointF(x, y)

    def _ensure_preview(self, anchor: QPointF) -> None:
        if self._preview_item is None:
            item = QGraphicsRectItem(QRectF(anchor, anchor))
            color = QColor(self.view.active_class_color)
            pen = QPen(color, 1.8, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            fill = QColor(color)
            fill.setAlpha(45)
            item.setPen(pen)
            item.setBrush(QBrush(fill))
            item.setZValue(40.0)
            self.view.annotation_scene.addItem(item)
            self._preview_item = item
        else:
            self._preview_item.setRect(QRectF(anchor, anchor))

    def _update_preview(self, current: QPointF) -> None:
        if self._preview_item is None or self._anchor_scene is None:
            return
        bbox = BBox2D.from_points(
            self._anchor_scene.x(),
            self._anchor_scene.y(),
            current.x(),
            current.y(),
        )
        self._preview_item.setRect(QRectF(bbox.xmin, bbox.ymin, bbox.width, bbox.height))

    def _clear_preview(self) -> None:
        if self._preview_item is not None:
            scene = self._preview_item.scene()
            if scene is not None:
                scene.removeItem(self._preview_item)
            self._preview_item = None
        self._anchor_scene = None
        self._press_viewport = None
        self._state = "idle"

    def cancel(self) -> None:
        self._clear_preview()

    def _finalize(self, second_point: QPointF) -> None:
        if self._anchor_scene is None:
            self._clear_preview()
            return
        img_w = float(self.view.annotation_scene.image_width)
        img_h = float(self.view.annotation_scene.image_height)
        bbox = BBox2D.from_points(
            self._anchor_scene.x(),
            self._anchor_scene.y(),
            second_point.x(),
            second_point.y(),
        ).clamp(img_w, img_h)
        self._clear_preview()
        if bbox.is_valid(min_size=MIN_DRAWN_BOX_SIZE):
            self.view.box_created.emit(bbox)

    def mouse_press(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if event.button() == Qt.MouseButton.RightButton:
            self.cancel()
            return True
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        if self.view.annotation_scene.image_width <= 0 or self.view.annotation_scene.image_height <= 0:
            return False

        pt = self._clamped_point(scene_pos)

        if self._state == "idle":
            self._anchor_scene = pt
            self._press_viewport = event.position().toPoint()
            self._state = "pressed_first"
            self._ensure_preview(pt)
            return True

        if self._state == "awaiting_second_click":
            self._finalize(pt)
            return True

        return False

    def mouse_move(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if self._state in ("pressed_first", "awaiting_second_click"):
            pt = self._clamped_point(scene_pos)
            self._update_preview(pt)
            return True
        return False

    def mouse_release(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if event.button() != Qt.MouseButton.LeftButton:
            return False

        if self._state == "pressed_first" and self._press_viewport is not None:
            release_vp = event.position().toPoint()
            dist = math.hypot(
                release_vp.x() - self._press_viewport.x(),
                release_vp.y() - self._press_viewport.y(),
            )
            pt = self._clamped_point(scene_pos)
            if dist >= CLICK_DRAG_THRESHOLD_PX:
                # Click-Drag gesture completed.
                self._finalize(pt)
            else:
                # Short click -> transition seamlessly to 2-Click mode.
                self._state = "awaiting_second_click"
                self._update_preview(pt)
            return True

        return False

    def key_press(self, event: QKeyEvent) -> bool:
        if event.key() == Qt.Key.Key_Escape:
            if self._state != "idle":
                self.cancel()
            else:
                self.view.set_tool("select")
            return True
        return False
