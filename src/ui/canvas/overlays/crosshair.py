"""Full-canvas viewport crosshair guide overlay."""

from __future__ import annotations

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QColor, QPainter, QPen


class CrosshairOverlay:
    """Draws full-viewport horizontal & vertical guide lines through the active cursor."""

    def __init__(self, enabled: bool = True) -> None:
        self.enabled: bool = enabled

    def draw(
        self,
        painter: QPainter,
        viewport_rect: QRectF,
        cursor_viewport_pos: QPointF | None,
    ) -> None:
        if not self.enabled or cursor_viewport_pos is None:
            return
        if not viewport_rect.contains(cursor_viewport_pos):
            return

        x = cursor_viewport_pos.x()
        y = cursor_viewport_pos.y()

        painter.save()
        painter.resetTransform()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)

        # Subtle dark halo underneath for visibility on both white and black regions.
        halo_pen = QPen(QColor(0, 0, 0, 120), 2.0, Qt.PenStyle.SolidLine)
        painter.setPen(halo_pen)
        painter.drawLine(QPointF(viewport_rect.left(), y), QPointF(viewport_rect.right(), y))
        painter.drawLine(QPointF(x, viewport_rect.top()), QPointF(x, viewport_rect.bottom()))

        line_pen = QPen(QColor(0, 229, 255, 200), 1.0, Qt.PenStyle.DashLine)
        painter.setPen(line_pen)
        painter.drawLine(QPointF(viewport_rect.left(), y), QPointF(viewport_rect.right(), y))
        painter.drawLine(QPointF(x, viewport_rect.top()), QPointF(x, viewport_rect.bottom()))
        painter.restore()
