"""Viewport pan tool (activated via Space hold or middle-mouse drag)."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, QPointF, Qt
from PyQt6.QtGui import QMouseEvent

from src.ui.canvas.tools.base_tool import BaseTool


class PanTool(BaseTool):
    """Smoothly pans the QGraphicsView scrollbars without modifying scene coordinates."""

    name = "pan"

    def __init__(self, view) -> None:
        super().__init__(view)
        self._panning: bool = False
        self._last_pos: QPoint = QPoint()

    def cursor(self) -> Qt.CursorShape:
        return Qt.CursorShape.ClosedHandCursor if self._panning else Qt.CursorShape.OpenHandCursor

    def cancel(self) -> None:
        self._panning = False

    def mouse_press(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if event.button() in (Qt.MouseButton.LeftButton, Qt.MouseButton.MiddleButton):
            self._panning = True
            self._last_pos = event.position().toPoint()
            self.view.viewport().setCursor(Qt.CursorShape.ClosedHandCursor)
            return True
        return False

    def mouse_move(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if not self._panning:
            return False
        cur = event.position().toPoint()
        delta = cur - self._last_pos
        self._last_pos = cur
        h_bar = self.view.horizontalScrollBar()
        v_bar = self.view.verticalScrollBar()
        if h_bar is not None:
            h_bar.setValue(h_bar.value() - delta.x())
        if v_bar is not None:
            v_bar.setValue(v_bar.value() - delta.y())
        return True

    def mouse_release(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        if self._panning and event.button() in (
            Qt.MouseButton.LeftButton,
            Qt.MouseButton.MiddleButton,
        ):
            self._panning = False
            self.view.viewport().setCursor(Qt.CursorShape.OpenHandCursor)
            return True
        return False
