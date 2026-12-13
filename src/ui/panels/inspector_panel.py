"""Precision numeric Inspector dock panel for direct float64 bounding box & keypoint editing."""

from __future__ import annotations

from PyQt6.QtCore import pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QListWidget,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.classes import ClassRegistry
from src.core.geometry import (
    KPT_NOT_LABELED,
    KPT_OCCLUDED,
    KPT_VISIBLE,
    BBox2D,
    Keypoint2D,
    clamp_coord,
)
from src.core.models import Annotation, BBoxAnnotation
from src.core.validation import clamp_and_validate_bbox

_VIS_LABELS: dict[int, str] = {
    KPT_NOT_LABELED: "Absent (0)",
    KPT_OCCLUDED: "Occluded (1)",
    KPT_VISIBLE: "Visible (2)",
}


class InspectorPanel(QWidget):
    """View & edit exact bounding box and keypoint float64 coordinates."""

    geometry_committed = pyqtSignal(str, object)  # annotation_id, new_bbox: BBox2D
    keypoints_committed = pyqtSignal(str, object)  # annotation_id, new_keypoints: list[Keypoint2D]
    class_committed = pyqtSignal(str, int)  # annotation_id, new_class_id
    mode_changed = pyqtSignal(str)  # "xyxy" | "cxcywh"

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._annotation_id: str | None = None
        self._current_bbox: BBox2D | None = None
        self._current_keypoints: list[Keypoint2D] = []
        self._image_width: int = 0
        self._image_height: int = 0
        self._updating: bool = False
        self._user_edited: bool = False
        self._kp_user_edited: bool = False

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

        # Keypoints inspector section (shown when selected annotation has keypoints)
        self.kpt_group = QGroupBox("Keypoints")
        kpt_layout = QVBoxLayout(self.kpt_group)
        kpt_layout.setSpacing(6)

        self.kp_list = QListWidget()
        self.kp_list.setMaximumHeight(110)
        self.kp_list.currentRowChanged.connect(self._on_kp_row_changed)
        kpt_layout.addWidget(self.kp_list)

        kp_form = QFormLayout()
        kp_form.setSpacing(4)
        self.kp_x_spin = self._make_kp_spinbox()
        self.kp_y_spin = self._make_kp_spinbox()
        self.kp_vis_combo = QComboBox()
        self.kp_vis_combo.addItem("Visible (2)", KPT_VISIBLE)
        self.kp_vis_combo.addItem("Occluded (1)", KPT_OCCLUDED)
        self.kp_vis_combo.addItem("Not Labeled (0)", KPT_NOT_LABELED)
        self.kp_vis_combo.currentIndexChanged.connect(self._on_kp_vis_changed)

        kp_form.addRow("x:", self.kp_x_spin)
        kp_form.addRow("y:", self.kp_y_spin)
        kp_form.addRow("visibility:", self.kp_vis_combo)
        kpt_layout.addLayout(kp_form)

        self.kp_apply_btn = QPushButton("Apply Keypoint")
        self.kp_apply_btn.clicked.connect(self._commit_keypoint)
        kpt_layout.addWidget(self.kp_apply_btn)

        self.kpt_group.hide()
        layout.addWidget(self.kpt_group)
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

    def _make_kp_spinbox(self) -> QDoubleSpinBox:
        spin = QDoubleSpinBox()
        spin.setDecimals(4)
        spin.setRange(0.0, 100000.0)
        spin.setSingleStep(1.0)
        spin.valueChanged.connect(self._on_kp_value_changed)
        spin.editingFinished.connect(self._commit_kp_if_edited)
        return spin

    def _on_spin_value_changed(self) -> None:
        if not self._updating:
            self._user_edited = True

    def _commit_geometry_if_edited(self) -> None:
        if self._user_edited:
            self._commit_geometry()

    def _on_kp_value_changed(self) -> None:
        if not self._updating:
            self._kp_user_edited = True

    def _on_kp_vis_changed(self) -> None:
        if not self._updating:
            self._kp_user_edited = True
            self._commit_keypoint()

    def _commit_kp_if_edited(self) -> None:
        if self._kp_user_edited:
            self._commit_keypoint()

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
            self.kp_x_spin.setMaximum(max_w)
            self.kp_y_spin.setMaximum(max_h)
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
        prev_kp_row = self.kp_list.currentRow()
        self._updating = True
        try:
            self.class_combo.clear()
            for cls_item in classes.all_classes():
                self.class_combo.addItem(cls_item.name, cls_item.id)

            if annotation is None:
                self._annotation_id = None
                self._current_bbox = None
                self._current_keypoints = []
                self._set_controls_enabled(False)
                self.kpt_group.hide()
                self.derived_label.setText("No box selected")
                return

            self._annotation_id = annotation.id
            self._current_bbox = annotation.geometry.bounding_box()
            self._current_keypoints = (
                list(annotation.keypoints) if isinstance(annotation, BBoxAnnotation) else []
            )
            self._set_controls_enabled(True)

            for i in range(self.class_combo.count()):
                if int(self.class_combo.itemData(i)) == annotation.class_id:
                    self.class_combo.setCurrentIndex(i)
                    break

            self._populate_fields()
            self._populate_keypoints(selected_row=prev_kp_row)
            self._user_edited = False
            self._kp_user_edited = False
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

    def _populate_keypoints(self, *, selected_row: int = 0) -> None:
        self.kp_list.clear()
        if not self._current_keypoints:
            self.kpt_group.hide()
            return
        self.kpt_group.show()
        for idx, kp in enumerate(self._current_keypoints):
            name = kp.name or f"kp_{idx + 1}"
            vis_text = _VIS_LABELS.get(kp.visibility, str(kp.visibility))
            if kp.is_labeled:
                text = f"#{idx + 1} {name}: ({kp.x:.2f}, {kp.y:.2f}) [{vis_text}]"
            else:
                text = f"#{idx + 1} {name}: — [{vis_text}]"
            self.kp_list.addItem(text)

        row = selected_row if 0 <= selected_row < len(self._current_keypoints) else 0
        self.kp_list.setCurrentRow(row)
        self._load_kp_fields(row)

    def _load_kp_fields(self, row: int) -> None:
        if not (0 <= row < len(self._current_keypoints)):
            return
        kp = self._current_keypoints[row]
        self.kp_x_spin.setValue(kp.x)
        self.kp_y_spin.setValue(kp.y)
        for i in range(self.kp_vis_combo.count()):
            if int(self.kp_vis_combo.itemData(i)) == kp.visibility:
                self.kp_vis_combo.setCurrentIndex(i)
                break

    def _on_kp_row_changed(self, row: int) -> None:
        if self._updating or not (0 <= row < len(self._current_keypoints)):
            return
        self._updating = True
        try:
            self._load_kp_fields(row)
            self._kp_user_edited = False
        finally:
            self._updating = False

    def _commit_keypoint(self) -> None:
        if self._updating or self._annotation_id is None or not self._current_keypoints:
            return
        row = self.kp_list.currentRow()
        if not (0 <= row < len(self._current_keypoints)):
            return

        old_kp = self._current_keypoints[row]
        vis = int(self.kp_vis_combo.currentData())
        x = self.kp_x_spin.value()
        y = self.kp_y_spin.value()
        if self._image_width > 0 and self._image_height > 0:
            x = clamp_coord(x, self._image_width)
            y = clamp_coord(y, self._image_height)

        new_kp = (
            Keypoint2D(0.0, 0.0, KPT_NOT_LABELED, name=old_kp.name)
            if vis == KPT_NOT_LABELED
            else Keypoint2D(x, y, vis, name=old_kp.name)
        )
        self._kp_user_edited = False

        changed = (
            new_kp.visibility != old_kp.visibility
            or abs(new_kp.x - old_kp.x) > 1e-6
            or abs(new_kp.y - old_kp.y) > 1e-6
        )
        if changed:
            updated = list(self._current_keypoints)
            updated[row] = new_kp
            self._current_keypoints = updated
            self.keypoints_committed.emit(self._annotation_id, updated)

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
