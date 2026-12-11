"""Abstract base tool interface for canvas interaction state machine."""

from __future__ import annotations

from abc import ABC
from typing import TYPE_CHECKING

from PyQt6.QtCore import QPointF, Qt
from PyQt6.QtGui import QKeyEvent, QMouseEvent

if TYPE_CHECKING:
    from src.ui.canvas.view import AnnotationView


class BaseTool(ABC):
    """State-machine tool handling pointer & keyboard events on `AnnotationView`."""

    name: str = "base"

    def __init__(self, view: AnnotationView) -> None:
        self.view: AnnotationView = view

    def cursor(self) -> Qt.CursorShape:
        return Qt.CursorShape.ArrowCursor

    def activate(self) -> None:
        self.view.viewport().setCursor(self.cursor())

    def deactivate(self) -> None:
        self.cancel()

    def cancel(self) -> None:
        """Abort any in-progress interactive gesture cleanly."""

    def mouse_press(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        return False

    def mouse_move(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        return False

    def mouse_release(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        return False

    def mouse_double_click(self, event: QMouseEvent, scene_pos: QPointF) -> bool:
        return False

    def key_press(self, event: QKeyEvent) -> bool:
        return False

    def key_release(self, event: QKeyEvent) -> bool:
        return False
