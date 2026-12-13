"""Dialog for selecting which pre-existing annotation source to load when multiple are detected."""

from __future__ import annotations

import os
from pathlib import Path

from PyQt6.QtCore import Qt
from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QVBoxLayout,
    QWidget,
)

from src.services.workspace import DiscoveredLabelSource


def _display_path(target: Path, image_dir: Path) -> str:
    try:
        rel = os.path.relpath(target, image_dir)
        return "." if rel == "." else rel
    except ValueError:
        return str(target)


class LabelSourcePickerDialog(QDialog):
    """Modal picker shown when multiple pre-existing annotation sources exist for a folder."""

    def __init__(
        self,
        sources: list[DiscoveredLabelSource],
        image_dir: Path,
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Existing Labels to Load")
        self.resize(480, 280)
        self._sources = list(sources)

        layout = QVBoxLayout(self)
        layout.setSpacing(8)

        intro = QLabel(
            "Multiple existing annotation sources were found for these images.\n"
            "Choose which source to load:"
        )
        intro.setWordWrap(True)
        layout.addWidget(intro)

        self.list_widget = QListWidget()
        for idx, src in enumerate(self._sources):
            rel_path = _display_path(src.label_target, image_dir)
            extra = ""
            if src.format_name == "yolo" and src.classes_file is None:
                extra = "  [no classes.txt/data.yaml]"
            label = f"{src.display_name}  —  {src.matched_count} image(s)  ({rel_path}){extra}"
            item = QListWidgetItem(label)
            item.setData(Qt.ItemDataRole.UserRole, idx)
            item.setToolTip(str(src.label_target))
            self.list_widget.addItem(item)

        skip_item = QListWidgetItem("Start empty (do not load existing labels)")
        skip_item.setData(Qt.ItemDataRole.UserRole, -1)
        self.list_widget.addItem(skip_item)

        self.list_widget.setCurrentRow(0)
        self.list_widget.itemDoubleClicked.connect(lambda _: self.accept())
        layout.addWidget(self.list_widget, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setText("Load Selected")
            ok_btn.setObjectName("primaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

    def selected_source(self) -> DiscoveredLabelSource | None:
        item = self.list_widget.currentItem()
        if item is None:
            return None
        idx = int(item.data(Qt.ItemDataRole.UserRole))
        if 0 <= idx < len(self._sources):
            return self._sources[idx]
        return None
