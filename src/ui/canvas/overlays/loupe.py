"""Floating precision magnifier (Loupe) around cursor for sub-pixel corner alignment."""

from __future__ import annotations

import math

from PyQt6.QtCore import QPointF, QRectF, Qt
from PyQt6.QtGui import QBrush, QColor, QFont, QPainter, QPainterPath, QPen, QPixmap


class LoupeOverlay:
    """Renders a crisp nearest-neighbor magnified patch around the cursor in viewport space."""

    def __init__(
        self,
        enabled: bool = False,
        magnification: float = 4.0,
        size: int = 160,
    ) -> None:
        self.enabled: bool = enabled
        self.magnification: float = max(2.0, float(magnification))
        self.size: int = max(80, int(size))

    def draw(
        self,
        painter: QPainter,
        viewport_rect: QRectF,
        cursor_viewport_pos: QPointF | None,
        cursor_scene_pos: QPointF | None,
        pixmap: QPixmap | None,
        current_view_zoom: float,
    ) -> None:
        if (
            not self.enabled
            or cursor_viewport_pos is None
            or cursor_scene_pos is None
            or pixmap is None
            or pixmap.isNull()
        ):
            return
        if not viewport_rect.contains(cursor_viewport_pos):
            return

        size = float(self.size)
        offset = 24.0

        # Position loupe cleanly next to cursor, flipping sides near viewport edges.
        lx = cursor_viewport_pos.x() + offset
        ly = cursor_viewport_pos.y() + offset
        if lx + size + 8.0 > viewport_rect.right():
            lx = cursor_viewport_pos.x() - offset - size
        if ly + size + 24.0 > viewport_rect.bottom():
            ly = cursor_viewport_pos.y() - offset - size - 20.0
        lx = max(viewport_rect.left() + 8.0, lx)
        ly = max(viewport_rect.top() + 8.0, ly)

        loupe_rect = QRectF(lx, ly, size, size)
        effective_zoom = max(current_view_zoom * self.magnification, 6.0)
        half_src = (size * 0.5) / effective_zoom

        src_rect = QRectF(
            cursor_scene_pos.x() - half_src,
            cursor_scene_pos.y() - half_src,
            half_src * 2.0,
            half_src * 2.0,
        )

        painter.save()
        painter.resetTransform()

        # Clip to rounded square loupe frame.
        clip_path = QPainterPath()
        clip_path.addRoundedRect(loupe_rect, 8.0, 8.0)

        painter.setClipPath(clip_path)
        painter.fillRect(loupe_rect, QColor("#181A1F"))

        # Render crisp nearest-neighbor pixels so exact pixel edges are visible.
        painter.setRenderHint(QPainter.RenderHint.SmoothPixmapTransform, False)
        painter.drawPixmap(loupe_rect, pixmap, src_rect)

        # Draw pixel grid inside loupe when individual pixels are >= 6 screen px wide.
        if effective_zoom >= 6.0:
            grid_pen = QPen(QColor(255, 255, 255, 70), 1.0)
            painter.setPen(grid_pen)
            px_start = int(math.floor(src_rect.left()))
            px_end = int(math.ceil(src_rect.right()))
            py_start = int(math.floor(src_rect.top()))
            py_end = int(math.ceil(src_rect.bottom()))
            for px in range(px_start, px_end + 1):
                vx = loupe_rect.left() + (px - src_rect.left()) * effective_zoom
                painter.drawLine(QPointF(vx, loupe_rect.top()), QPointF(vx, loupe_rect.bottom()))
            for py in range(py_start, py_end + 1):
                vy = loupe_rect.top() + (py - src_rect.top()) * effective_zoom
                painter.drawLine(QPointF(loupe_rect.left(), vy), QPointF(loupe_rect.right(), vy))

        # Center precision reticle.
        cx = loupe_rect.center().x()
        cy = loupe_rect.center().y()
        painter.setPen(QPen(QColor(0, 0, 0, 180), 3.0))
        painter.drawLine(QPointF(loupe_rect.left(), cy), QPointF(loupe_rect.right(), cy))
        painter.drawLine(QPointF(cx, loupe_rect.top()), QPointF(cx, loupe_rect.bottom()))
        painter.setPen(QPen(QColor("#00E5FF"), 1.0))
        painter.drawLine(QPointF(loupe_rect.left(), cy), QPointF(loupe_rect.right(), cy))
        painter.drawLine(QPointF(cx, loupe_rect.top()), QPointF(cx, loupe_rect.bottom()))

        # Coordinate footer bar inside loupe.
        footer_rect = QRectF(loupe_rect.left(), loupe_rect.bottom() - 20.0, size, 20.0)
        painter.fillRect(footer_rect, QColor(15, 17, 22, 215))
        painter.setFont(QFont("Consolas", 8))
        painter.setPen(QColor("#E6EDF3"))
        coord_text = f"x:{cursor_scene_pos.x():.2f}  y:{cursor_scene_pos.y():.2f}"
        painter.drawText(footer_rect, Qt.AlignmentFlag.AlignCenter, coord_text)

        painter.setClipping(False)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, True)
        painter.setBrush(Qt.BrushStyle.NoBrush)
        painter.setPen(QPen(QColor("#00E5FF"), 1.8))
        painter.drawRoundedRect(loupe_rect, 8.0, 8.0)
        painter.restore()
