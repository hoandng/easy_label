"""Interactive Keypoint creation tool optimized for multi-point objects (e.g., 4-corner CCCD, Pose)."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QKeyEvent, QMouseEvent, QPen
from PyQt6.QtWidgets import QGraphicsEllipseItem, QGraphicsLineItem, QGraphicsRectItem

from src.core.geometry import (
    KPT_NOT_LABELED,
    KPT_OCCLUDED,
    KPT_VISIBLE,
    Keypoint2D,
    bbox_from_keypoints,
    clamp_coord,
    snap_coord,
)
from src.ui.canvas.items.keypoint_item import keypoint_color_for_index
from src.ui.canvas.tools.base_tool import BaseTool


class DrawKeypointTool(BaseTool):
    """Places ordered keypoints (Left=Visible, Shift+Left=Occluded, Right=Skip).

    Workflows supported seamlessly:
    1. Standalone sequence (fastest for 4-corner CCCD): click N corners directly on the image;
       on the N-th point (or Enter), auto-computes a tight float64 BBox2D + all keypoints.
    2. Attach to selected BBox: if a selected BBox has fewer than N labeled keypoints,
       clicks populate its next unlabeled keypoint slot directly.
    """

    name = "draw_keypoint"

    def __init__(self, view) -> None:
        super().__init__(view)
        self._points: list[Keypoint2D] = []
        self._preview_items: list[object] = []

    def cursor(self) -> Qt.CursorShape:
        return Qt.CursorShape.CrossCursor

    def activate(self) -> None:
        super().activate()
        self._emit_prompt_hint()

    def cancel(self) -> None:
        self._clear_preview()
        self._points.clear()
        self._emit_prompt_hint()

    def _clamped_point(self, scene_pos: QPointF) -> tuple[float, float]:
        img_w = float(self.view.annotation_scene.image_width)
        img_h = float(self.view.annotation_scene.image_height)
        snap = self.view.snap_to_pixel
        x = clamp_coord(snap_coord(float(scene_pos.x()), snap), img_w)
        y = clamp_coord(snap_coord(float(scene_pos.y()), snap), img_h)
        return (x, y)

    def _next_slot_on_selected_bbox(self) -> tuple[str, int] | None:
        """If a selected BBox has an unlabeled slot (< schema.num_keypoints), return (ann_id, idx)."""
        if self._points:
            return None
        sel_id = self.view.annotation_scene.selected_id
        if sel_id is None:
            return None
        item = self.view.annotation_scene.get_item(sel_id)
        if item is None:
            return None
        schema = self.view.keypoint_schema
        existing = item.keypoints_model()
        for idx in range(schema.num_keypoints):
            if idx >= len(existing) or not existing[idx].is_labeled:
                return (sel_id, idx)
        return None

    def _emit_prompt_hint(self) -> None:
        schema = self.view.keypoint_schema
        total = max(1, schema.num_keypoints)
        attach = self._next_slot_on_selected_bbox()
        if attach is not None:
            _, idx = attach
            kp_name = schema.name_for(idx)
            self.view.tool_status_message.emit(
                f"Attach Keypoint {idx + 1}/{total}: {kp_name} "
                "(Click=Visible · Shift+Click=Occluded · Right-Click=Skip)"
            )
            return

        next_idx = len(self._points)
        if next_idx < total:
            kp_name = schema.name_for(next_idx)
            self.view.tool_status_message.emit(
                f"Keypoint {next_idx + 1}/{total}: {kp_name} "
                "(Click=Visible · Shift+Click=Occluded · Right-Click=Skip · Backspace=Undo · Enter=Finish)"
            )

    def _clear_preview(self) -> None:
        scene = self.view.annotation_scene
        for item in self._preview_items:
            if item.scene() is not None:  # type: ignore[attr-defined]
                scene.removeItem(item)
        self._preview_items.clear()

    def _rebuild_preview(self, cursor_scene_pos: QPointF | None = None) -> None:
        self._clear_preview()
        if not self._points:
            return

        scene = self.view.annotation_scene
        schema = self.view.keypoint_schema
        img_w = float(scene.image_width)
        img_h = float(scene.image_height)

        # 1. Preview tight bounding envelope
        bbox = bbox_from_keypoints(self._points, img_w, img_h)
        if bbox is not None:
            rect_item = QGraphicsRectItem(QRectF(bbox.xmin, bbox.ymin, bbox.width, bbox.height))
            pen = QPen(QColor(self.view.active_class_color), 1.5, Qt.PenStyle.DashLine)
            pen.setCosmetic(True)
            fill = QColor(self.view.active_class_color)
            fill.setAlpha(30)
            rect_item.setPen(pen)
            rect_item.setBrush(QBrush(fill))
            rect_item.setZValue(38.0)
            scene.addItem(rect_item)
            self._preview_items.append(rect_item)

        # 2. Preview skeleton edges between already-placed points
        n = len(self._points)
        for a, b in schema.skeleton:
            if a < n and b < n and self._points[a].is_labeled and self._points[b].is_labeled:
                line = QGraphicsLineItem(
                    self._points[a].x,
                    self._points[a].y,
                    self._points[b].x,
                    self._points[b].y,
                )
                lpen = QPen(QColor("#00E5FF"), 1.8)
                lpen.setCosmetic(True)
                line.setPen(lpen)
                line.setZValue(39.0)
                scene.addItem(line)
                self._preview_items.append(line)

        # Rubber-band guide line from last labeled point to live cursor
        if cursor_scene_pos is not None:
            last_labeled = next((p for p in reversed(self._points) if p.is_labeled), None)
            if last_labeled is not None:
                cx, cy = self._clamped_point(cursor_scene_pos)
                guide = QGraphicsLineItem(last_labeled.x, last_labeled.y, cx, cy)
                gpen = QPen(QColor(0, 229, 255, 160), 1.2, Qt.PenStyle.DotLine)
                gpen.setCosmetic(True)
                guide.setPen(gpen)
                guide.setZValue(39.0)
                scene.addItem(guide)
                self._preview_items.append(guide)

        # 3. Preview point markers (scale-invariant)
        for idx, kp in enumerate(self._points):
            if not kp.is_labeled:
                continue
            r = 5.0
            dot = QGraphicsEllipseItem(-r, -r, r * 2.0, r * 2.0)
            dot.setPos(QPointF(kp.x, kp.y))
            dot.setFlag(dot.GraphicsItemFlag.ItemIgnoresTransformations, True)
            color = keypoint_color_for_index(idx)
            if kp.visibility == KPT_OCCLUDED:
                dot.setBrush(QBrush(QColor(20, 22, 26, 200)))
                dot.setPen(QPen(color, 2.0, Qt.PenStyle.DashLine))
            else:
                dot.setBrush(QBrush(color))
                dot.setPen(QPen(QColor("#111111"), 1.5))
            dot.setZValue(42.0)
            scene.addItem(dot)
            self._preview_items.append(dot)

    def _finalize_sequence(self) -> None:
        if not self._points:
            return
        scene = self.view.annotation_scene
        schema = self.view.keypoint_schema
        img_w = float(scene.image_width)
        img_h = float(scene.image_height)

        points = list(self._points)
        # Pad remaining slots as Not Labeled (v=0) so every object matches schema length.
        while len(points) < schema.num_keypoints:
            idx = len(points)
            points.append(Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name=schema.name_for(idx)))

        self._clear_preview()
        self._points.clear()

        bbox = bbox_from_keypoints(points, img_w, img_h)
        if bbox is not None:
            self.view.keypoints_annotation_created.emit(bbox, points)
        self._emit_prompt_hint()

    def mouse_press(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        scene = self.view.annotation_scene
        if scene.image_width <= 0 or scene.image_height <= 0:
            return False

        is_left = event.button() == Qt.MouseButton.LeftButton
        is_right = event.button() == Qt.MouseButton.RightButton
        if not (is_left or is_right):
            return False

        schema = self.view.keypoint_schema
        total = max(1, schema.num_keypoints)

        # Mode 1: Attach keypoint into currently selected BBox if it still has unlabeled slots.
        attach = self._next_slot_on_selected_bbox()
        if attach is not None:
            ann_id, slot_idx = attach
            kp_name = schema.name_for(slot_idx)
            if is_right:
                kp = Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name=kp_name)
            else:
                x, y = self._clamped_point(scene_pos)
                vis = (
                    KPT_OCCLUDED
                    if bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                    else KPT_VISIBLE
                )
                kp = Keypoint2D(x, y, vis, name=kp_name)
            self.view.keypoint_placed_on_selected.emit(ann_id, slot_idx, kp)
            self._emit_prompt_hint()
            return True

        # Mode 2: Standalone sequence (click N points -> auto-BBox + N keypoints).
        idx = len(self._points)
        kp_name = schema.name_for(idx)
        if is_right:
            if not self._points:
                return True
            kp = Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name=kp_name)
        else:
            x, y = self._clamped_point(scene_pos)
            vis = (
                KPT_OCCLUDED
                if bool(event.modifiers() & Qt.KeyboardModifier.ShiftModifier)
                else KPT_VISIBLE
            )
            kp = Keypoint2D(x, y, vis, name=kp_name)

        self._points.append(kp)
        if len(self._points) >= total:
            self._finalize_sequence()
        else:
            self._rebuild_preview(scene_pos)
            self._emit_prompt_hint()
        return True

    def mouse_move(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if self._points:
            self._rebuild_preview(scene_pos)
            return True
        return False

    def key_press(self, event: QKeyEvent) -> bool:
        key = event.key()
        if key == Qt.Key.Key_Escape:
            if self._points:
                self.cancel()
            else:
                self.view.set_tool("select")
            return True
        if key in (Qt.Key.Key_Return, Qt.Key.Key_Enter):
            if self._points:
                self._finalize_sequence()
                return True
        if key == Qt.Key.Key_Backspace and self._points:
            self._points.pop()
            self._rebuild_preview()
            self._emit_prompt_hint()
            return True
        return False
