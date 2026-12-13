"""High-zoom pixel boundary grid overlay in original image coordinate space."""

from __future__ import annotations

import math

from PyQt6.QtCore import QLineF, QRectF
from PyQt6.QtGui import QColor, QPainter, QPen


class PixelGridOverlay:
    """Renders 1px cosmetic grid lines along integer pixel boundaries when zoomed in."""

    def __init__(self, enabled: bool = True, min_zoom: float = 8.0) -> None:
        self.enabled: bool = enabled
        self.min_zoom: float = min_zoom

    def draw(
        self,
        painter: QPainter,
        visible_scene_rect: QRectF,
        image_width: int,
        image_height: int,
        zoom_factor: float,
    ) -> None:
        if not self.enabled or image_width <= 0 or image_height <= 0:
            return
        if zoom_factor < self.min_zoom:
            return

        x_start = max(0, int(math.floor(visible_scene_rect.left())))
        x_end = min(image_width, int(math.ceil(visible_scene_rect.right())))
        y_start = max(0, int(math.floor(visible_scene_rect.top())))
        y_end = min(image_height, int(math.ceil(visible_scene_rect.bottom())))

        if x_end <= x_start or y_end <= y_start:
            return

        # Guard against excessive line counts if min_zoom is set unusually low.
        if (x_end - x_start) + (y_end - y_start) > 1200:
            return

        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing, False)
        pen = QPen(QColor(255, 255, 255, 65), 1.0)
        pen.setCosmetic(True)
        painter.setPen(pen)

        lines: list[QLineF] = []
        for x in range(x_start, x_end + 1):
            lines.append(QLineF(float(x), float(y_start), float(x), float(y_end)))
        for y in range(y_start, y_end + 1):
            lines.append(QLineF(float(x_start), float(y), float(x_end), float(y)))
        painter.drawLines(lines)
        painter.restore()
