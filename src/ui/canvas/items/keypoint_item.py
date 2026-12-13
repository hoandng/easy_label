"""Scale-invariant interactive keypoint handle item rendered at exact float64 `(x, y)`."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem, QWidget

from src.core.geometry import KPT_NOT_LABELED, KPT_OCCLUDED, KPT_VISIBLE, Keypoint2D

KEYPOINT_COLORS: tuple[str, ...] = (
    "#00E5FF",  # 1: Cyan (e.g. top_left)
    "#FFD740",  # 2: Gold (e.g. top_right)
    "#69F0AE",  # 3: Mint (e.g. bottom_right)
    "#FF4081",  # 4: Pink (e.g. bottom_left)
    "#E040FB",  # 5: Purple
    "#FF6E40",  # 6: Deep Orange
    "#448AFF",  # 7: Royal Blue
    "#B2FF59",  # 8: Lime
    "#FFFF00",  # 9: Yellow
    "#64FFDA",  # 10: Teal
)


def keypoint_color_for_index(index: int) -> QColor:
    return QColor(KEYPOINT_COLORS[index % len(KEYPOINT_COLORS)])


class KeypointHandleItem(QGraphicsItem):
    """Crisp screen-space circular marker with index label for a single Keypoint2D."""

    RADIUS = 5.0

    def __init__(
        self,
        keypoint_index: int,
        keypoint: Keypoint2D,
        parent: QGraphicsItem | None = None,
    ) -> None:
        super().__init__(parent)
        self.keypoint_index: int = keypoint_index
        self._keypoint: Keypoint2D = keypoint
        self._color: QColor = keypoint_color_for_index(keypoint_index)
        self._hovered: bool = False
        self._font = QFont("Segoe UI", 8, QFont.Weight.Bold)

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(35.0)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.sync_keypoint(keypoint)

    @property
    def keypoint(self) -> Keypoint2D:
        return self._keypoint

    def sync_keypoint(self, keypoint: Keypoint2D) -> None:
        self._keypoint = keypoint
        if keypoint.visibility == KPT_NOT_LABELED:
            self.setVisible(False)
            return
        self.setPos(QPointF(keypoint.x, keypoint.y))
        vis_str = "Visible (2)" if keypoint.visibility == KPT_VISIBLE else "Occluded (1)"
        label = keypoint.name or f"kp_{self.keypoint_index + 1}"
        self.setToolTip(
            f"#{self.keypoint_index + 1} {label}\n"
            f"({keypoint.x:.2f}, {keypoint.y:.2f}) — {vis_str}\n"
            f"Drag to move · Right-click to toggle Visible/Occluded"
        )
        self.update()

    def boundingRect(self) -> QRectF:
        # Include space for the small index badge to the top-right.
        return QRectF(-10.0, -16.0, 32.0, 26.0)

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if painter is None or self._keypoint.visibility == KPT_NOT_LABELED:
            return

        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        r = self.RADIUS + (1.5 if self._hovered else 0.0)

        if self._keypoint.visibility == KPT_OCCLUDED:
            # Hollow ring + X mark for occluded keypoints (v=1).
            painter.setBrush(QBrush(QColor(20, 22, 26, 200)))
            painter.setPen(QPen(self._color, 2.0, Qt.PenStyle.DashLine))
            painter.drawEllipse(QPointF(0.0, 0.0), r, r)
            painter.setPen(QPen(self._color, 1.4))
            d = r * 0.55
            painter.drawLine(QPointF(-d, -d), QPointF(d, d))
            painter.drawLine(QPointF(-d, d), QPointF(d, -d))
        else:
            # Solid dot with crisp dark ring for visible keypoints (v=2).
            painter.setBrush(QBrush(self._color))
            painter.setPen(QPen(QColor("#111111"), 1.6))
            painter.drawEllipse(QPointF(0.0, 0.0), r, r)

        # Crisp 1-based index number tag next to the point.
        tag = str(self.keypoint_index + 1)
        tag_rect = QRectF(r + 2.0, -r - 8.0, 16.0, 14.0)
        bg = QColor(15, 17, 22, 210)
        painter.setBrush(QBrush(bg))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(tag_rect, 3.0, 3.0)
        painter.setFont(self._font)
        painter.setPen(self._color)
        painter.drawText(tag_rect, Qt.AlignmentFlag.AlignCenter, tag)

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)
