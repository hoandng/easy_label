"""AnnotationView providing cursor-centered zoom, overlays, and tool state dispatch."""

from __future__ import annotations

from PyQt6.QtCore import QEvent, QPointF, QRectF, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QKeyEvent, QMouseEvent, QPainter, QResizeEvent, QTransform, QWheelEvent
from PyQt6.QtWidgets import QFrame, QGraphicsView

from src.core.geometry import BBox2D
from src.core.models import KeypointSchema
from src.ui.canvas.overlays.crosshair import CrosshairOverlay
from src.ui.canvas.overlays.loupe import LoupeOverlay
from src.ui.canvas.overlays.pixel_grid import PixelGridOverlay
from src.ui.canvas.scene import AnnotationScene
from src.ui.canvas.tools.base_tool import BaseTool
from src.ui.canvas.tools.draw_bbox_tool import DrawBBoxTool
from src.ui.canvas.tools.draw_keypoint_tool import DrawKeypointTool
from src.ui.canvas.tools.pan_tool import PanTool
from src.ui.canvas.tools.select_tool import SelectTool

MIN_ZOOM = 0.05
MAX_ZOOM = 64.0
OVERSCROLL_VIEWPORT_RATIO = 0.85
FIT_VIEW_MARGIN_PX = 16.0


class AnnotationView(QGraphicsView):
    """High-precision QGraphicsView coordinating zoom, overlays, and tools."""

    cursor_moved = pyqtSignal(float, float, bool)  # x, y, inside_image
    zoom_changed = pyqtSignal(float)  # scale factor (1.0 == 100%)
    tool_changed = pyqtSignal(str)
    selection_changed = pyqtSignal(object)  # annotation_id: str | None
    box_created = pyqtSignal(object)  # BBox2D
    keypoints_annotation_created = pyqtSignal(object, object)  # BBox2D, list[Keypoint2D]
    keypoint_placed_on_selected = pyqtSignal(str, int, object)  # annotation_id, kp_index, Keypoint2D
    keypoint_visibility_toggled = pyqtSignal(str, int, bool)  # annotation_id, kp_index, clear_to_zero
    geometry_preview_changed = pyqtSignal(str, object)  # annotation_id, BBox2D
    geometry_edit_finished = pyqtSignal(str, object, object)  # annotation_id, old_bbox, new_bbox
    annotation_edit_finished = pyqtSignal(
        str, object, object, object, object
    )  # annotation_id, old_bbox, new_bbox, old_kpts, new_kpts
    edit_class_requested = pyqtSignal(str)  # annotation_id
    tool_status_message = pyqtSignal(str)

    def __init__(self, scene: AnnotationScene, parent=None) -> None:
        super().__init__(scene, parent)
        self.annotation_scene: AnnotationScene = scene

        self.setFrameShape(QFrame.Shape.NoFrame)
        self.setMouseTracking(True)
        self.viewport().setMouseTracking(True)
        self.setRenderHints(QPainter.RenderHint.Antialiasing)
        self.setViewportUpdateMode(QGraphicsView.ViewportUpdateMode.FullViewportUpdate)
        self.setTransformationAnchor(QGraphicsView.ViewportAnchor.NoAnchor)
        self.setResizeAnchor(QGraphicsView.ViewportAnchor.AnchorViewCenter)
        self.setDragMode(QGraphicsView.DragMode.NoDrag)
        self.setBackgroundBrush(QColor("#14161A"))
        self.annotation_scene.sceneRectChanged.connect(self._on_scene_rect_changed)

        # Precision settings
        self.snap_to_pixel: bool = False
        self.active_class_color: str = "#FF5252"
        self.keypoint_schema: KeypointSchema = KeypointSchema.four_corners()

        # Overlays
        self.crosshair_overlay = CrosshairOverlay(enabled=True)
        self.pixel_grid_overlay = PixelGridOverlay(enabled=True, min_zoom=8.0)
        self.loupe_overlay = LoupeOverlay(enabled=False, magnification=4.0, size=160)

        # Cursor tracking
        self._cursor_viewport_pos: QPointF | None = None
        self._cursor_scene_pos: QPointF | None = None

        # Tools state machine
        self._tools: dict[str, BaseTool] = {
            "select": SelectTool(self),
            "draw_bbox": DrawBBoxTool(self),
            "draw_keypoint": DrawKeypointTool(self),
            "pan": PanTool(self),
        }
        self._active_tool_name: str = "select"
        self._pan_return_tool: str | None = None
        self._middle_panning: bool = False
        self._tools[self._active_tool_name].activate()

    @property
    def active_tool_name(self) -> str:
        return self._active_tool_name

    @property
    def active_tool(self) -> BaseTool:
        return self._tools[self._active_tool_name]

    @property
    def zoom_factor(self) -> float:
        return float(self.transform().m11())

    def set_tool(self, name: str) -> None:
        if name not in self._tools or name == self._active_tool_name:
            return
        self.active_tool.deactivate()
        self._active_tool_name = name
        self.active_tool.activate()
        self.tool_changed.emit(name)
        self.viewport().update()

    def set_canvas_background(self, color: str) -> None:
        self.setBackgroundBrush(QColor(color))

    def _on_scene_rect_changed(self, _rect: QRectF) -> None:
        self._update_scene_padding()

    def _update_scene_padding(self) -> None:
        """Pad the view's scrollable rect around `image_rect` so any edge can be centered & zoomed freely."""
        img_rect = self.annotation_scene.image_rect
        if img_rect.isEmpty():
            self.setSceneRect(QRectF())
            return

        zoom = max(self.zoom_factor, MIN_ZOOM)
        vp_w = max(1.0, float(self.viewport().width()))
        vp_h = max(1.0, float(self.viewport().height()))
        pad_x = (vp_w * OVERSCROLL_VIEWPORT_RATIO) / zoom
        pad_y = (vp_h * OVERSCROLL_VIEWPORT_RATIO) / zoom
        self.setSceneRect(img_rect.adjusted(-pad_x, -pad_y, pad_x, pad_y))

    def _viewport_center_in_scene(self) -> QPointF:
        vp_rect = self.viewport().rect()
        vp_center = QPointF(vp_rect.width() * 0.5, vp_rect.height() * 0.5)
        inv, ok = self.viewportTransform().inverted()
        if ok:
            return inv.map(vp_center)
        return self.annotation_scene.image_rect.center()

    def _apply_zoom(
        self,
        target_zoom: float,
        *,
        anchor_vp_pos: QPointF | None = None,
    ) -> None:
        cur = self.zoom_factor
        if cur <= 0.0:
            return
        new_zoom = min(max(float(target_zoom), MIN_ZOOM), MAX_ZOOM)
        if abs(new_zoom - cur) < 1e-12:
            return

        vp_w = float(self.viewport().width())
        vp_h = float(self.viewport().height())
        vp_center = QPointF(vp_w * 0.5, vp_h * 0.5)
        anchor_vp = anchor_vp_pos if anchor_vp_pos is not None else vp_center

        inv, ok = self.viewportTransform().inverted()
        anchor_scene = inv.map(anchor_vp) if ok else self.annotation_scene.image_rect.center()

        self.setTransform(QTransform.fromScale(new_zoom, new_zoom))
        self._update_scene_padding()

        if not self.annotation_scene.image_rect.isEmpty():
            vp_w = float(self.viewport().width())
            vp_h = float(self.viewport().height())
            vp_center = QPointF(vp_w * 0.5, vp_h * 0.5)
            target_center = QPointF(
                anchor_scene.x() + (vp_center.x() - anchor_vp.x()) / new_zoom,
                anchor_scene.y() + (vp_center.y() - anchor_vp.y()) / new_zoom,
            )
            self.centerOn(target_center)

        if anchor_vp_pos is not None:
            inv_after, ok_after = self.viewportTransform().inverted()
            if ok_after:
                self._update_cursor_tracking(anchor_vp_pos, inv_after.map(anchor_vp_pos))

        self.zoom_changed.emit(self.zoom_factor)
        self.viewport().update()

    def set_zoom(self, target_zoom: float, *, anchor_vp_pos: QPointF | None = None) -> None:
        self._apply_zoom(target_zoom, anchor_vp_pos=anchor_vp_pos)

    def zoom_in(self) -> None:
        self._apply_zoom(self.zoom_factor * 1.25, anchor_vp_pos=self._cursor_viewport_pos)

    def zoom_out(self) -> None:
        self._apply_zoom(self.zoom_factor / 1.25, anchor_vp_pos=self._cursor_viewport_pos)

    def zoom_actual(self) -> None:
        img_rect = self.annotation_scene.image_rect
        self.resetTransform()
        self._update_scene_padding()
        if not img_rect.isEmpty():
            self.centerOn(img_rect.center())
        self.zoom_changed.emit(self.zoom_factor)
        self.viewport().update()

    def fit_to_view(self) -> None:
        img_rect = self.annotation_scene.image_rect
        if img_rect.isEmpty():
            return
        vp_w = float(self.viewport().width())
        vp_h = float(self.viewport().height())
        if vp_w <= 1.0 or vp_h <= 1.0:
            self.fitInView(img_rect, Qt.AspectRatioMode.KeepAspectRatio)
            self._update_scene_padding()
            self.centerOn(img_rect.center())
            self.zoom_changed.emit(self.zoom_factor)
            self.viewport().update()
            return

        margin = (
            FIT_VIEW_MARGIN_PX
            if (vp_w > 4.0 * FIT_VIEW_MARGIN_PX and vp_h > 4.0 * FIT_VIEW_MARGIN_PX)
            else 0.0
        )
        avail_w = max(1.0, vp_w - 2.0 * margin)
        avail_h = max(1.0, vp_h - 2.0 * margin)
        scale = min(avail_w / img_rect.width(), avail_h / img_rect.height())
        scale = min(max(scale, MIN_ZOOM), MAX_ZOOM)

        self.setTransform(QTransform.fromScale(scale, scale))
        self._update_scene_padding()
        self.centerOn(img_rect.center())
        self.zoom_changed.emit(self.zoom_factor)
        self.viewport().update()

    def resizeEvent(self, event: QResizeEvent | None) -> None:
        center_before: QPointF | None = None
        if not self.annotation_scene.image_rect.isEmpty():
            center_before = self._viewport_center_in_scene()
        super().resizeEvent(event)
        if not self.annotation_scene.image_rect.isEmpty():
            self._update_scene_padding()
            if center_before is not None:
                self.centerOn(center_before)

    def wheelEvent(self, event: QWheelEvent | None) -> None:
        if event is None:
            return
        delta = event.angleDelta().y()
        if delta == 0:
            return
        steps = float(delta) / 120.0
        step_factor = 1.15 ** steps
        self._apply_zoom(self.zoom_factor * step_factor, anchor_vp_pos=event.position())
        event.accept()

    def mousePressEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        self.setFocus()
        vp_pos = event.position()
        # Keep true sub-pixel float64 precision using viewport transform inverse directly.
        scene_pos = self.viewportTransform().inverted()[0].map(vp_pos)
        self._update_cursor_tracking(vp_pos, scene_pos)

        if event.button() == Qt.MouseButton.MiddleButton:
            self._middle_panning = True
            self._tools["pan"].mouse_press(event, scene_pos)
            event.accept()
            return

        if self.active_tool.mouse_press(event, scene_pos):
            event.accept()
            self.viewport().update()
            return
        super().mousePressEvent(event)

    def mouseMoveEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        vp_pos = event.position()
        scene_pos = self.viewportTransform().inverted()[0].map(vp_pos)
        self._update_cursor_tracking(vp_pos, scene_pos)

        if self._middle_panning:
            self._tools["pan"].mouse_move(event, scene_pos)
            event.accept()
            self.viewport().update()
            return

        handled = self.active_tool.mouse_move(event, scene_pos)
        self.viewport().update()
        if handled:
            event.accept()
            return
        super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        vp_pos = event.position()
        scene_pos = self.viewportTransform().inverted()[0].map(vp_pos)
        self._update_cursor_tracking(vp_pos, scene_pos)

        if self._middle_panning and event.button() == Qt.MouseButton.MiddleButton:
            self._tools["pan"].mouse_release(event, scene_pos)
            self._middle_panning = False
            self.viewport().setCursor(self.active_tool.cursor())
            event.accept()
            self.viewport().update()
            return

        if self.active_tool.mouse_release(event, scene_pos):
            event.accept()
            self.viewport().update()
            return
        super().mouseReleaseEvent(event)

    def mouseDoubleClickEvent(self, event: QMouseEvent | None) -> None:
        if event is None:
            return
        vp_pos = event.position()
        scene_pos = self.viewportTransform().inverted()[0].map(vp_pos)
        if self.active_tool.mouse_double_click(event, scene_pos):
            event.accept()
            return
        super().mouseDoubleClickEvent(event)

    def keyPressEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            if self._active_tool_name != "pan":
                self._pan_return_tool = self._active_tool_name
                self.set_tool("pan")
                event.accept()
                return
        if self.active_tool.key_press(event):
            event.accept()
            return
        super().keyPressEvent(event)

    def keyReleaseEvent(self, event: QKeyEvent | None) -> None:
        if event is None:
            return
        if event.key() == Qt.Key.Key_Space and not event.isAutoRepeat():
            if self._pan_return_tool is not None:
                prev = self._pan_return_tool
                self._pan_return_tool = None
                self.set_tool(prev)
                event.accept()
                return
        if self.active_tool.key_release(event):
            event.accept()
            return
        super().keyReleaseEvent(event)

    def leaveEvent(self, event: QEvent | None) -> None:
        self._cursor_viewport_pos = None
        self._cursor_scene_pos = None
        self.cursor_moved.emit(0.0, 0.0, False)
        self.viewport().update()
        super().leaveEvent(event)

    def _update_cursor_tracking(self, vp_pos: QPointF, scene_pos: QPointF) -> None:
        self._cursor_viewport_pos = QPointF(vp_pos)
        self._cursor_scene_pos = QPointF(scene_pos)
        w = float(self.annotation_scene.image_width)
        h = float(self.annotation_scene.image_height)
        inside = w > 0.0 and h > 0.0 and 0.0 <= scene_pos.x() <= w and 0.0 <= scene_pos.y() <= h
        self.cursor_moved.emit(float(scene_pos.x()), float(scene_pos.y()), inside)

    def drawForeground(self, painter: QPainter | None, rect: QRectF) -> None:
        super().drawForeground(painter, rect)
        if painter is None:
            return

        # 1. Pixel grid in scene coordinates at high zoom.
        self.pixel_grid_overlay.draw(
            painter,
            rect,
            self.annotation_scene.image_width,
            self.annotation_scene.image_height,
            self.zoom_factor,
        )

        vp_rect = QRectF(self.viewport().rect())

        # 2. Full-canvas crosshair in viewport coordinates.
        self.crosshair_overlay.draw(painter, vp_rect, self._cursor_viewport_pos)

        # 3. Magnifier loupe in viewport coordinates.
        self.loupe_overlay.draw(
            painter,
            vp_rect,
            self._cursor_viewport_pos,
            self._cursor_scene_pos,
            self.annotation_scene.background_pixmap,
            self.zoom_factor,
        )
