"""Precision numeric Inspector dock panel for direct float64 bounding box editing."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QHBoxLayout,
    QLabel,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.classes import ClassRegistry
from src.core.geometry import BBox2D
from src.core.models import Annotation
from src.core.validation import clamp_and_validate_bbox


class InspectorPanel(QWidget):
    """View & edit exact bounding box coordinates (`xmin/ymin/xmax/ymax` or `cx/cy/w/h`)."""

    geometry_committed = pyqtSignal(str, object)  # annotation_id, new_bbox: BBox2D
    class_committed = pyqtSignal(str, int)  # annotation_id, new_class_id
    mode_changed = pyqtSignal(str)  # "xyxy" | "cxcywh"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._annotation_id: str | None = None
        self._current_bbox: BBox2D | None = None
        self._image_width: int = 0
        self._image_height: int = 0
        self._updating: bool = False
        self._user_edited: bool = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(8)

        # Class selector
        class_row = QHBoxLayout()
        class_row.addWidget(QLabel("Class:"))
        self.class_combo = QComboBox()
        self.class_combo.currentIndexChanged.connect(self._on_class_changed)
        class_row.addWidget(self.class_combo, 1)
        layout.addLayout(class_row)

        # Coordinate mode selector
        mode_row = QHBoxLayout()
        mode_row.addWidget(QLabel("Mode:"))
        self.mode_combo = QComboBox()
        self.mode_combo.addItem("Corners (xmin, ymin, xmax, ymax)", "xyxy")
        self.mode_combo.addItem("Center (cx, cy, w, h)", "cxcywh")
        self.mode_combo.currentIndexChanged.connect(self._on_mode_changed)
        mode_row.addWidget(self.mode_combo, 1)
        layout.addLayout(mode_row)

        # Numeric spinboxes (4 decimal places for sub-pixel editing)
        form = QFormLayout()
        form.setSpacing(6)
        self.lbl_0 = QLabel("xmin:")
        self.lbl_1 = QLabel("ymin:")
        self.lbl_2 = QLabel("xmax:")
        self.lbl_3 = QLabel("ymax:")

        self.spin_0 = self._make_spinbox()
        self.spin_1 = self._make_spinbox()
        self.spin_2 = self._make_spinbox()
        self.spin_3 = self._make_spinbox()

        form.addRow(self.lbl_0, self.spin_0)
        form.addRow(self.lbl_1, self.spin_1)
        form.addRow(self.lbl_2, self.spin_2)
        form.addRow(self.lbl_3, self.spin_3)
        layout.addLayout(form)

        # Explicit Apply button (also commits on editingFinished)
        self.apply_btn = QPushButton("Apply Coordinates")
        self.apply_btn.clicked.connect(self._commit_geometry)
        layout.addWidget(self.apply_btn)

        # Live read-only derived metrics
        self.derived_label = QLabel("No box selected")
        self.derived_label.setWordWrap(True)
        layout.addWidget(self.derived_label)
        layout.addStretch(1)

        self._set_controls_enabled(False)

    def _make_spinbox(self) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setDecimals(4)
        spin.setRange(0.0, 100000.0)
        spin.setSingleStep(1.0)
        spin.valueChanged.connect(self._on_spin_value_changed)
        spin.editingFinished.connect(self._commit_geometry_if_edited)
        return spin

    def _on_spin_value_changed(self) -> None:
        if not self._updating:
            self._user_edited = True

    def _commit_geometry_if_edited(self) -> None:
        if self._user_edited:
            self._commit_geometry()

    @property
    def mode(self) -> str:
        return str(self.mode_combo.currentData() or "xyxy")

    def set_mode(self, mode: str) -> None:
        idx = 1 if mode == "cxcywh" else 0
        if self.mode_combo.currentIndex() != idx:
            self.mode_combo.setCurrentIndex(idx)
        else:
            self._update_field_labels()
            self._populate_fields()

    def set_image_bounds(self, width: int, height: int) -> None:
        self._image_width = max(0, int(width))
        self._image_height = max(0, int(height))
        max_w = float(self._image_width) if self._image_width > 0 else 100000.0
        max_h = float(self._image_height) if self._image_height > 0 else 100000.0
        self._updating = True
        try:
            self.spin_0.setMaximum(max_w)
            self.spin_1.setMaximum(max_h)
            self.spin_2.setMaximum(max_w)
            self.spin_3.setMaximum(max_h)
        finally:
            self._updating = False

    def set_annotation(
        self,
        annotation: Annotation | None,
        classes: ClassRegistry,
        image_width: int,
        image_height: int,
    ) -> None:
        self.set_image_bounds(image_width, image_height)
        self._updating = True
        try:
            self.class_combo.clear()
            for cls_item in classes.all_classes():
                self.class_combo.addItem(cls_item.name, cls_item.id)

            if annotation is None:
                self._annotation_id = None
                self._current_bbox = None
                self._set_controls_enabled(False)
                self.derived_label.setText("No box selected")
                return

            self._annotation_id = annotation.id
            self._current_bbox = annotation.geometry.bounding_box()
            self._set_controls_enabled(True)

            for i in range(self.class_combo.count()):
                if int(self.class_combo.itemData(i)) == annotation.class_id:
                    self.class_combo.setCurrentIndex(i)
                    break

            self._populate_fields()
            self._user_edited = False
        finally:
            self._updating = False

    def preview_bbox(self, annotation_id: str, bbox: BBox2D) -> None:
        """Live-update spinboxes while dragging/resizing on canvas without pushing Undo."""
        if annotation_id != self._annotation_id:
            return
        self._updating = True
        try:
            self._current_bbox = bbox
            self._populate_fields()
            self._user_edited = False
        finally:
            self._updating = False

    def _set_controls_enabled(self, enabled: bool) -> None:
        self.class_combo.setEnabled(enabled)
        self.spin_0.setEnabled(enabled)
        self.spin_1.setEnabled(enabled)
        self.spin_2.setEnabled(enabled)
        self.spin_3.setEnabled(enabled)
        self.apply_btn.setEnabled(enabled)

    def _update_field_labels(self) -> None:
        if self.mode == "cxcywh":
            self.lbl_0.setText("cx:")
            self.lbl_1.setText("cy:")
            self.lbl_2.setText("width:")
            self.lbl_3.setText("height:")
        else:
            self.lbl_0.setText("xmin:")
            self.lbl_1.setText("ymin:")
            self.lbl_2.setText("xmax:")
            self.lbl_3.setText("ymax:")

    def _populate_fields(self) -> None:
        if self._current_bbox is None:
            return
        b = self._current_bbox
        if self.mode == "cxcywh":
            self.spin_0.setValue(b.cx)
            self.spin_1.setValue(b.cy)
            self.spin_2.setValue(b.width)
            self.spin_3.setValue(b.height)
            summary = (
                f"Corners: ({b.xmin:.2f}, {b.ymin:.2f}) → ({b.xmax:.2f}, {b.ymax:.2f})\n"
                f"Area: {b.area:.2f} px²"
            )
        else:
            self.spin_0.setValue(b.xmin)
            self.spin_1.setValue(b.ymin)
            self.spin_2.setValue(b.xmax)
            self.spin_3.setValue(b.ymax)
            summary = (
                f"Center: ({b.cx:.2f}, {b.cy:.2f})  |  Size: {b.width:.2f} × {b.height:.2f}\n"
                f"Area: {b.area:.2f} px²"
            )

        if self._image_width > 0 and self._image_height > 0:
            yn = b.to_yolo(self._image_width, self._image_height)
            summary += f"\nYOLO: {yn[0]:.6f} {yn[1]:.6f} {yn[2]:.6f} {yn[3]:.6f}"

        self.derived_label.setText(summary)

    def _on_mode_changed(self) -> None:
        self._update_field_labels()
        self._updating = True
        try:
            self._populate_fields()
            self._user_edited = False
        finally:
            self._updating = False
        self.mode_changed.emit(self.mode)

    def _on_class_changed(self) -> None:
        if self._updating or self._annotation_id is None:
            return
        data = self.class_combo.currentData()
        if data is not None:
            self.class_committed.emit(self._annotation_id, int(data))

    def _commit_geometry(self) -> None:
        if self._updating or self._annotation_id is None or self._current_bbox is None:
            return
        v0 = self.spin_0.value()
        v1 = self.spin_1.value()
        v2 = self.spin_2.value()
        v3 = self.spin_3.value()

        if self.mode == "cxcywh":
            candidate = BBox2D.from_cxcywh(v0, v1, v2, v3)
        else:
            candidate = BBox2D.from_points(v0, v1, v2, v3)

        if self._image_width > 0 and self._image_height > 0:
            validated = clamp_and_validate_bbox(candidate, self._image_width, self._image_height)
        else:
            validated = candidate if candidate.is_valid() else None

        if validated is None:
            # Revert invalid degenerate entry cleanly.
            self._updating = True
            try:
                self._populate_fields()
            finally:
                self._updating = False
            return

        self._user_edited = False
        if (
            abs(validated.xmin - self._current_bbox.xmin) > 1e-6
            or abs(validated.ymin - self._current_bbox.ymin) > 1e-6
            or abs(validated.xmax - self._current_bbox.xmax) > 1e-6
            or abs(validated.ymax - self._current_bbox.ymax) > 1e-6
        ):
            self._current_bbox = validated
            self.geometry_committed.emit(self._annotation_id, validated)
