"""Abstract base canvas item interface for extensible annotation geometries."""

from __future__ import annotations

from abc import abstractmethod

from PyQt6.QtWidgets import QGraphicsObject

from src.core.geometry import Geometry


class BaseAnnotationItem(QGraphicsObject):
    """Base QGraphicsObject for annotation items (BBox2D now; OBB/Polygon later)."""

    def __init__(self, annotation_id: str, class_id: int) -> None:
        super().__init__()
        self.annotation_id: str = annotation_id
        self.class_id: int = class_id

    @abstractmethod
    def geometry_model(self) -> Geometry:
        """Return the current pure-Python float64 Geometry represented by this item."""

    @abstractmethod
    def set_geometry_model(self, geometry: Geometry) -> None:
        """Update the item from a pure-Python float64 Geometry."""

    @abstractmethod
    def update_appearance(
        self,
        *,
        class_name: str,
        color: str,
        show_center: bool,
        show_label: bool,
        show_dimensions: bool,
    ) -> None:
        """Refresh colors, text badges, and overlay flags."""
