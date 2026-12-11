"""Lossless dataset Convert / Export dialog with per-format precision controls."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtWidgets import (
    QCheckBox,
    QComboBox,
    QDialog,
    QDialogButtonBox,
    QFileDialog,
    QFormLayout,
    QGroupBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QPushButton,
    QSpinBox,
    QVBoxLayout,
    QWidget,
)

from src.formats.base import ExportOptions, FormatRegistry


class ExportDialog(QDialog):
    """Configure target annotation format, output path, and coordinate precision options."""

    def __init__(
        self,
        format_registry: FormatRegistry,
        default_options: ExportOptions,
        default_dir: Path | None = None,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Export / Convert Annotations")
        self.resize(480, 360)
        self._registry = format_registry
        self._default_dir = default_dir or Path.cwd()

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Target format & output path
        target_group = QGroupBox("Target Format & Destination")
        target_form = QFormLayout(target_group)

        self.format_combo = QComboBox()
        for fmt in format_registry.all_formats():
            self.format_combo.addItem(fmt.display_name, fmt.name)
        self.format_combo.currentIndexChanged.connect(self._on_format_changed)
        target_form.addRow("Target Format:", self.format_combo)

        path_row = QHBoxLayout()
        self.path_input = QLineEdit(str(self._default_dir))
        path_row.addWidget(self.path_input, 1)
        browse_btn = QPushButton("Browse...")
        browse_btn.clicked.connect(self._browse_target)
        path_row.addWidget(browse_btn)
        target_form.addRow("Output Path:", path_row)
        layout.addWidget(target_group)

        # Precision & format options
        prec_group = QGroupBox("Precision & Format Options")
        prec_form = QFormLayout(prec_group)

        self.yolo_prec_spin = QSpinBox()
        self.yolo_prec_spin.setRange(4, 15)
        self.yolo_prec_spin.setValue(default_options.yolo_precision)
        prec_form.addRow("YOLO decimal places:", self.yolo_prec_spin)

        self.voc_float_check = QCheckBox("Write exact float coordinates in Pascal VOC XML")
        self.voc_float_check.setChecked(default_options.voc_float_mode)
        prec_form.addRow(self.voc_float_check)

        self.voc_prec_spin = QSpinBox()
        self.voc_prec_spin.setRange(2, 12)
        self.voc_prec_spin.setValue(default_options.voc_precision)
        prec_form.addRow("Pascal VOC float decimals:", self.voc_prec_spin)

        self.write_classes_check = QCheckBox("Write classes.txt alongside YOLO labels")
        self.write_classes_check.setChecked(default_options.write_classes_file)
        prec_form.addRow(self.write_classes_check)

        self.save_empty_check = QCheckBox("Write empty label files for unlabeled images")
        self.save_empty_check.setChecked(default_options.save_empty_files)
        prec_form.addRow(self.save_empty_check)
        layout.addWidget(prec_group)

        self.hint_label = QLabel(
            "Conversion runs through the lossless internal float64 representation."
        )
        layout.addWidget(self.hint_label)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText("Export")
            ok_btn.setObjectName("primaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._on_format_changed()

    def _on_format_changed(self) -> None:
        fmt = self._registry.get(self.selected_format_name())
        cur = Path(self.path_input.text().strip() or str(self._default_dir))
        if fmt.kind == "dataset":
            if cur.suffix.lower() != fmt.file_extension:
                base = cur if cur.is_dir() else cur.parent
                self.path_input.setText(str(base / f"annotations{fmt.file_extension}"))
        else:
            if cur.suffix:
                self.path_input.setText(str(cur.parent))

    def _browse_target(self) -> None:
        fmt = self._registry.get(self.selected_format_name())
        if fmt.kind == "dataset":
            path_str, _ = QFileDialog.getSaveFileName(
                self,
                f"Export {fmt.display_name}",
                self.path_input.text(),
                f"JSON Files (*{fmt.file_extension});;All Files (*)",
            )
            if path_str:
                self.path_input.setText(path_str)
        else:
            dir_str = QFileDialog.getExistingDirectory(
                self,
                f"Select Output Folder for {fmt.display_name}",
                self.path_input.text(),
            )
            if dir_str:
                self.path_input.setText(dir_str)

    def selected_format_name(self) -> str:
        return str(self.format_combo.currentData())

    def target_path(self) -> Path:
        return Path(self.path_input.text().strip())

    def export_options(self) -> ExportOptions:
        return ExportOptions(
            yolo_precision=self.yolo_prec_spin.value(),
            voc_float_mode=self.voc_float_check.isChecked(),
            voc_precision=self.voc_prec_spin.value(),
            save_empty_files=self.save_empty_check.isChecked(),
            write_classes_file=self.write_classes_check.isChecked(),
        )
