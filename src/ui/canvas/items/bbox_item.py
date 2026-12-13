"""High-precision 2D bounding box QGraphicsItem with center marker, label, WxH, and handles."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QFontMetricsF, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem, QWidget

from src.core.geometry import KPT_OCCLUDED, BBox2D, Geometry, Keypoint2D
from src.ui.canvas.items.base_item import BaseAnnotationItem
from src.ui.canvas.items.handle_item import HandlePosition, ResizeHandleItem
from src.ui.canvas.items.keypoint_item import KeypointHandleItem


class _LabelBadgeItem(QGraphicsItem):
    """Screen-space tag showing class name and/or WxH dimensions anchored above the box."""

    def __init__(self, parent: QGraphicsItem | None = None) -> None:
        super().__init__(parent)
        self._text: str = ""
        self._bg_color: QColor = QColor("#FF5252")
        self._font = QFont("Segoe UI", 9, QFont.Weight.DemiBold)
        self._rect = QRectF()
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setZValue(25.0)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def update_badge(self, text: str, bg_color: QColor) -> None:
        self.prepareGeometryChange()
        self._text = text
        self._bg_color = QColor(bg_color)
        if not text:
            self._rect = QRectF()
            self.setVisible(False)
            return
        fm = QFontMetricsF(self._font)
        text_w = fm.horizontalAdvance(text)
        text_h = fm.height()
        pad_x = 5.0
        pad_y = 2.0
        w = text_w + pad_x * 2.0
        h = text_h + pad_y * 2.0
        # Anchor bottom-left of badge at (0, -2) so it sits cleanly above the top edge.
        self._rect = QRectF(0.0, -h - 2.0, w, h)
        self.setVisible(True)
        self.update()

    def boundingRect(self) -> QRectF:
        return self._rect

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if painter is None or not self._text:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        bg = QColor(self._bg_color)
        bg.setAlpha(225)
        painter.setBrush(QBrush(bg))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(self._rect, 3.0, 3.0)

        # Pick high-contrast foreground text automatically based on background luminance.
        luma = 0.299 * bg.red() + 0.587 * bg.green() + 0.114 * bg.blue()
        fg = QColor("#111111") if luma > 155 else QColor("#FFFFFF")
        painter.setFont(self._font)
        painter.setPen(fg)
        painter.drawText(self._rect, Qt.AlignmentFlag.AlignCenter, self._text)


class _CenterMarkerItem(QGraphicsItem):
    """Scale-invariant center dot + mini crosshair rendered at exact `(cx, cy)`."""

    RADIUS = 3.0
    ARM = 7.0

    def __init__(self, color: QColor, parent: QGraphicsItem | None = None) -> None:
        super().__init__(parent)
        self._color: QColor = QColor(color)
        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setZValue(20.0)
        self.setAcceptedMouseButtons(Qt.MouseButton.NoButton)

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def boundingRect(self) -> QRectF:
        s = self.ARM + 2.0
        return QRectF(-s, -s, s * 2.0, s * 2.0)

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if painter is None:
            return
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        # Subtle dark halo so center marker stays visible on bright backgrounds.
        halo_pen = QPen(QColor(0, 0, 0, 180), 3.0)
        painter.setPen(halo_pen)
        painter.drawLine(QPointF(-self.ARM, 0.0), QPointF(self.ARM, 0.0))
        painter.drawLine(QPointF(0.0, -self.ARM), QPointF(0.0, self.ARM))

        pen = QPen(self._color, 1.5)
        painter.setPen(pen)
        painter.drawLine(QPointF(-self.ARM, 0.0), QPointF(self.ARM, 0.0))
        painter.drawLine(QPointF(0.0, -self.ARM), QPointF(0.0, self.ARM))

        painter.setBrush(QBrush(self._color))
        painter.setPen(QPen(QColor("#111111"), 1.0))
        painter.drawEllipse(QPointF(0.0, 0.0), self.RADIUS, self.RADIUS)


class BBoxItem(BaseAnnotationItem):
    """Canvas representation of a `BBox2D` with exact float64 geometry and cosmetic styling."""

    def __init__(
        self,
        annotation_id: str,
        class_id: int,
        bbox: BBox2D,
        *,
        keypoints: list[Keypoint2D] | None = None,
        skeleton: list[tuple[int, int]] | None = None,
        class_name: str = "",
        color: str = "#FF5252",
        show_center: bool = True,
        show_label: bool = True,
        show_dimensions: bool = True,
        show_keypoints: bool = True,
    ) -> None:
        super().__init__(annotation_id=annotation_id, class_id=class_id)
        self._bbox: BBox2D = bbox
        self._keypoints: list[Keypoint2D] = list(keypoints) if keypoints else []
        self._skeleton: list[tuple[int, int]] = list(skeleton) if skeleton else []
        self._class_name: str = class_name
        self._color: QColor = QColor(color)
        self._show_center: bool = show_center
        self._show_label: bool = show_label
        self._show_dimensions: bool = show_dimensions
        self._show_keypoints: bool = show_keypoints
        self._hovered: bool = False
        self._selected_state: bool = False

        self.setAcceptHoverEvents(True)
        self.setZValue(10.0)

        self._center_marker = _CenterMarkerItem(self._color, parent=self)
        self._badge = _LabelBadgeItem(parent=self)
        self._handles: dict[HandlePosition, ResizeHandleItem] = {
            pos: ResizeHandleItem(pos, self._color, parent=self)
            for pos in HandlePosition
        }
        self._keypoint_items: list[KeypointHandleItem] = []

        self._rebuild_keypoint_items()
        self._sync_children()
        self._update_handle_visibility()

    def geometry_model(self) -> BBox2D:
        return self._bbox

    def set_geometry_model(self, geometry: Geometry) -> None:
        if not isinstance(geometry, BBox2D):
            geometry = geometry.bounding_box()
        if geometry == self._bbox:
            return
        self.prepareGeometryChange()
        self._bbox = geometry
        self._sync_children()
        self.update()

    def rect_f(self) -> QRectF:
        return QRectF(
            self._bbox.xmin,
            self._bbox.ymin,
            self._bbox.width,
            self._bbox.height,
        )

    def set_selected_state(self, selected: bool) -> None:
        if self._selected_state == selected:
            return
        self._selected_state = selected
        self.setZValue(18.0 if selected else 10.0)
        self._update_handle_visibility()
        self.update()

    def is_selected_state(self) -> bool:
        return self._selected_state

    def handles(self) -> dict[HandlePosition, ResizeHandleItem]:
        return self._handles

    def keypoints_model(self) -> list[Keypoint2D]:
        return list(self._keypoints)

    def set_keypoints_model(
        self,
        keypoints: list[Keypoint2D],
        skeleton: list[tuple[int, int]] | None = None,
    ) -> None:
        self.prepareGeometryChange()
        self._keypoints = list(keypoints)
        if skeleton is not None:
            self._skeleton = list(skeleton)
        self._rebuild_keypoint_items()
        self.update()

    def keypoint_items(self) -> list[KeypointHandleItem]:
        return list(self._keypoint_items)

    def _rebuild_keypoint_items(self) -> None:
        scene = self.scene()
        for kp_item in self._keypoint_items:
            kp_item.setParentItem(None)
            if scene is not None:
                scene.removeItem(kp_item)
        self._keypoint_items.clear()

        for idx, kp in enumerate(self._keypoints):
            kp_item = KeypointHandleItem(idx, kp, parent=self)
            kp_item.setVisible(self._show_keypoints and kp.is_labeled)
            self._keypoint_items.append(kp_item)

    def update_appearance(
        self,
        *,
        class_name: str,
        color: str,
        show_center: bool,
        show_label: bool,
        show_dimensions: bool,
        show_keypoints: bool = True,
        skeleton: list[tuple[int, int]] | None = None,
    ) -> None:
        self._class_name = class_name
        self._color = QColor(color)
        self._show_center = show_center
        self._show_label = show_label
        self._show_dimensions = show_dimensions
        self._show_keypoints = show_keypoints
        if skeleton is not None:
            self._skeleton = list(skeleton)

        self._center_marker.set_color(self._color)
        for handle in self._handles.values():
            handle.set_color(self._color)
        for kp_item, kp in zip(self._keypoint_items, self._keypoints):
            kp_item.sync_keypoint(kp)
            kp_item.setVisible(self._show_keypoints and kp.is_labeled)

        self._sync_children()
        self.update()

    def _format_badge_text(self) -> str:
        parts: list[str] = []
        if self._show_label and self._class_name:
            parts.append(self._class_name)
        if self._show_dimensions:
            w = self._bbox.width
            h = self._bbox.height
            # Display clean decimals only when sub-pixel values exist.
            w_str = f"{w:.1f}" if abs(w - round(w)) > 1e-4 else f"{int(round(w))}"
            h_str = f"{h:.1f}" if abs(h - round(h)) > 1e-4 else f"{int(round(h))}"
            parts.append(f"{w_str}×{h_str}")
        return " · ".join(parts)

    def _sync_children(self) -> None:
        rect = self.rect_f()
        self._center_marker.setPos(QPointF(self._bbox.cx, self._bbox.cy))
        self._center_marker.setVisible(self._show_center)

        self._badge.setPos(QPointF(self._bbox.xmin, self._bbox.ymin))
        self._badge.update_badge(self._format_badge_text(), self._color)

        for handle in self._handles.values():
            handle.setPos(handle.anchor_point_for_rect(rect))

    def _update_handle_visibility(self) -> None:
        for handle in self._handles.values():
            handle.setVisible(self._selected_state)

    def boundingRect(self) -> QRectF:
        rect = self.rect_f()
        if self._show_keypoints and self._keypoints:
            xs = [rect.left(), rect.right()]
            ys = [rect.top(), rect.bottom()]
            for kp in self._keypoints:
                if kp.is_labeled:
                    xs.append(kp.x)
                    ys.append(kp.y)
            return QRectF(min(xs), min(ys), max(xs) - min(xs), max(ys) - min(ys))
        return rect

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if painter is None:
            return
        rect = self.rect_f()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        # Translucent fill stronger on selection/hover.
        fill_color = QColor(self._color)
        if self._selected_state:
            fill_color.setAlpha(58)
        elif self._hovered:
            fill_color.setAlpha(42)
        else:
            fill_color.setAlpha(22)
        painter.setBrush(QBrush(fill_color))

        # Cosmetic pen ensures constant crisp screen width at any zoom level.
        pen_width = 2.4 if self._selected_state else (2.0 if self._hovered else 1.6)
        pen = QPen(self._color, pen_width)
        pen.setCosmetic(True)
        painter.setPen(pen)
        painter.drawRect(rect)

        if self._selected_state:
            # Subtle inner highlight dashed border for unambiguous active selection.
            dash_pen = QPen(QColor("#FFFFFF"), 1.0, Qt.PenStyle.DashLine)
            dash_pen.setCosmetic(True)
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.setPen(dash_pen)
            painter.drawRect(rect)

        # Draw keypoint skeleton lines (e.g. 4-corner quad outline or pose limbs).
        if self._show_keypoints and self._keypoints and self._skeleton:
            painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
            n = len(self._keypoints)
            for a, b in self._skeleton:
                if not (0 <= a < n and 0 <= b < n):
                    continue
                kp_a = self._keypoints[a]
                kp_b = self._keypoints[b]
                if not (kp_a.is_labeled and kp_b.is_labeled):
                    continue
                style = (
                    Qt.PenStyle.DashLine
                    if (kp_a.visibility == KPT_OCCLUDED or kp_b.visibility == KPT_OCCLUDED)
                    else Qt.PenStyle.SolidLine
                )
                skel_color = QColor("#00E5FF") if self._selected_state else QColor(self._color)
                skel_pen = QPen(skel_color, 1.8, style)
                skel_pen.setCosmetic(True)
                painter.setPen(skel_pen)
                painter.drawLine(QPointF(kp_a.x, kp_a.y), QPointF(kp_b.x, kp_b.y))

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)
