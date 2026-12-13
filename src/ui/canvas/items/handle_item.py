"""Scale-invariant resize handle items for precision bounding box editing."""

from __future__ import annotations

from enum import Enum

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QPainter, QPen
from PyQt6.QtWidgets import QGraphicsItem, QStyleOptionGraphicsItem, QWidget


class HandlePosition(Enum):
    """8 standard corner & edge resize positions on a BBox2D."""

    TOP_LEFT = "top_left"
    TOP = "top"
    TOP_RIGHT = "top_right"
    RIGHT = "right"
    BOTTOM_RIGHT = "bottom_right"
    BOTTOM = "bottom"
    BOTTOM_LEFT = "bottom_left"
    LEFT = "left"


HANDLE_CURSORS: dict[HandlePosition, Qt.CursorShape] = {
    HandlePosition.TOP_LEFT: Qt.CursorShape.SizeFDiagCursor,
    HandlePosition.TOP: Qt.CursorShape.SizeVerCursor,
    HandlePosition.TOP_RIGHT: Qt.CursorShape.SizeBDiagCursor,
    HandlePosition.RIGHT: Qt.CursorShape.SizeHorCursor,
    HandlePosition.BOTTOM_RIGHT: Qt.CursorShape.SizeFDiagCursor,
    HandlePosition.BOTTOM: Qt.CursorShape.SizeVerCursor,
    HandlePosition.BOTTOM_LEFT: Qt.CursorShape.SizeBDiagCursor,
    HandlePosition.LEFT: Qt.CursorShape.SizeHorCursor,
}


class ResizeHandleItem(QGraphicsItem):
    """Crisp screen-space square handle anchored to a corner or edge of a BBoxItem."""

    HALF_SIZE = 4.5  # 9x9 screen pixels at any zoom level

    def __init__(
        self,
        position: HandlePosition,
        color: QColor,
        parent: QGraphicsItem | None = None,
    ) -> None:
        super().__init__(parent)
        self.handle_position: HandlePosition = position
        self._color: QColor = QColor(color)
        self._hovered: bool = False

        self.setFlag(QGraphicsItem.GraphicsItemFlag.ItemIgnoresTransformations, True)
        self.setAcceptHoverEvents(True)
        self.setZValue(30.0)
        self.setCursor(HANDLE_CURSORS[position])

    def set_color(self, color: QColor) -> None:
        self._color = QColor(color)
        self.update()

    def boundingRect(self) -> QRectF:
        pad = 2.0
        s = self.HALF_SIZE + pad
        return QRectF(-s, -s, s * 2.0, s * 2.0)

    def paint(
        self,
        painter: QPainter | None,
        option: QStyleOptionGraphicsItem | None,
        widget: QWidget | None = None,
    ) -> None:
        if painter is None:
            return
        s = self.HALF_SIZE + (1.0 if self._hovered else 0.0)
        rect = QRectF(-s, -s, s * 2.0, s * 2.0)
        fill = self._color if self._hovered else QColor("#FFFFFF")
        border = QColor("#111111") if self._hovered else self._color
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        painter.setBrush(QBrush(fill))
        painter.setPen(QPen(border, 1.5))
        painter.drawRect(rect)

    def hoverEnterEvent(self, event) -> None:
        self._hovered = True
        self.update()
        super().hoverEnterEvent(event)

    def hoverLeaveEvent(self, event) -> None:
        self._hovered = False
        self.update()
        super().hoverLeaveEvent(event)

    def anchor_point_for_rect(self, rect: QRectF) -> QPointF:
        """Compute scene position of this handle on `rect`."""
        pos = self.handle_position
        if pos == HandlePosition.TOP_LEFT:
            return QPointF(rect.left(), rect.top())
        if pos == HandlePosition.TOP:
            return QPointF(rect.center().x(), rect.top())
        if pos == HandlePosition.TOP_RIGHT:
            return QPointF(rect.right(), rect.top())
        if pos == HandlePosition.RIGHT:
            return QPointF(rect.right(), rect.center().y())
        if pos == HandlePosition.BOTTOM_RIGHT:
            return QPointF(rect.right(), rect.bottom())
        if pos == HandlePosition.BOTTOM:
            return QPointF(rect.center().x(), rect.bottom())
        if pos == HandlePosition.BOTTOM_LEFT:
            return QPointF(rect.left(), rect.bottom())
        return QPointF(rect.left(), rect.center().y())
