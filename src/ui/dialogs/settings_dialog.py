"""Settings dialog for display overlays, precision editing, formats, and theme."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QDoubleSpinBox,
    QFormLayout,
    QGroupBox,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.config.settings import AppSettings


class SettingsDialog(QDialog):
    """Edit persistent Easy Label settings."""

    def __init__(self, settings: AppSettings, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Preferences")
        self.resize(440, 500)
        self._settings = settings

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Appearance & Workflow
        general_group = QGroupBox("General & Workflow")
        general_form = QFormLayout(general_group)

        self.theme_combo = QComboBox()
        self.theme_combo.addItem("Dark Mode (Default)", "dark")
        self.theme_combo.addItem("Light Mode", "light")
        self.theme_combo.setCurrentIndex(1 if settings.theme == "light" else 0)
        general_form.addRow("Theme:", self.theme_combo)

        self.auto_save_check = QCheckBox("Auto-save annotations when switching images")
        self.auto_save_check.setChecked(settings.auto_save)
        general_form.addRow(self.auto_save_check)

        self.prompt_class_check = QCheckBox("Popup class picker after drawing each box (LabelImg mode)")
        self.prompt_class_check.setChecked(settings.prompt_class_on_create)
        general_form.addRow(self.prompt_class_check)

        self.snap_check = QCheckBox("Snap coordinates to integer pixel edges while drawing/editing")
        self.snap_check.setChecked(settings.snap_to_pixel)
        general_form.addRow(self.snap_check)
        layout.addWidget(general_group)

        # Canvas Overlays
        overlay_group = QGroupBox("Canvas Visual Aids")
        overlay_form = QFormLayout(overlay_group)

        self.center_check = QCheckBox("Show bounding box center marker")
        self.center_check.setChecked(settings.show_center)
        overlay_form.addRow(self.center_check)

        self.labels_check = QCheckBox("Show class labels on boxes")
        self.labels_check.setChecked(settings.show_labels)
        overlay_form.addRow(self.labels_check)

        self.dims_check = QCheckBox("Show box dimensions (W × H)")
        self.dims_check.setChecked(settings.show_dimensions)
        overlay_form.addRow(self.dims_check)

        self.crosshair_check = QCheckBox("Show full-canvas crosshair")
        self.crosshair_check.setChecked(settings.show_crosshair)
        overlay_form.addRow(self.crosshair_check)

        self.grid_check = QCheckBox("Show pixel grid at high zoom")
        self.grid_check.setChecked(settings.show_pixel_grid)
        overlay_form.addRow(self.grid_check)

        self.grid_zoom_spin = QDoubleSpinBox()
        self.grid_zoom_spin.setRange(2.0, 32.0)
        self.grid_zoom_spin.setSingleStep(1.0)
        self.grid_zoom_spin.setSuffix("x")
        self.grid_zoom_spin.setValue(settings.pixel_grid_min_zoom)
        overlay_form.addRow("Pixel grid minimum zoom:", self.grid_zoom_spin)

        self.loupe_check = QCheckBox("Show magnifier loupe around cursor")
        self.loupe_check.setChecked(settings.show_loupe)
        overlay_form.addRow(self.loupe_check)

        self.loupe_zoom_spin = QDoubleSpinBox()
        self.loupe_zoom_spin.setRange(2.0, 12.0)
        self.loupe_zoom_spin.setValue(settings.loupe_zoom)
        self.loupe_zoom_spin.setSuffix("x")
        overlay_form.addRow("Loupe magnification:", self.loupe_zoom_spin)
        layout.addWidget(overlay_group)

        # Format Precision
        fmt_group = QGroupBox("Export Precision Defaults")
        fmt_form = QFormLayout(fmt_group)

        self.yolo_prec_spin = QSpinBox()
        self.yolo_prec_spin.setRange(4, 15)
        self.yolo_prec_spin.setValue(settings.yolo_precision)
        fmt_form.addRow("YOLO decimal places:", self.yolo_prec_spin)

        self.voc_float_check = QCheckBox("Pascal VOC exact float mode (uncheck for rounded int)")
        self.voc_float_check.setChecked(settings.voc_float_mode)
        fmt_form.addRow(self.voc_float_check)

        self.voc_prec_spin = QSpinBox()
        self.voc_prec_spin.setRange(2, 12)
        self.voc_prec_spin.setValue(settings.voc_precision)
        fmt_form.addRow("Pascal VOC float decimals:", self.voc_prec_spin)
        layout.addWidget(fmt_group)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def apply_to_settings(self, settings: AppSettings) -> AppSettings:
        settings.theme = "light" if self.theme_combo.currentData() == "light" else "dark"
        settings.auto_save = self.auto_save_check.isChecked()
        settings.prompt_class_on_create = self.prompt_class_check.isChecked()
        settings.snap_to_pixel = self.snap_check.isChecked()
        settings.show_center = self.center_check.isChecked()
        settings.show_labels = self.labels_check.isChecked()
        settings.show_dimensions = self.dims_check.isChecked()
        settings.show_crosshair = self.crosshair_check.isChecked()
        settings.show_pixel_grid = self.grid_check.isChecked()
        settings.pixel_grid_min_zoom = self.grid_zoom_spin.value()
        settings.show_loupe = self.loupe_check.isChecked()
        settings.loupe_zoom = self.loupe_zoom_spin.value()
        settings.yolo_precision = self.yolo_prec_spin.value()
        settings.voc_float_mode = self.voc_float_check.isChecked()
        settings.voc_precision = self.voc_prec_spin.value()
        return settings
