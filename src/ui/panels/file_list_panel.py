"""File list dock panel with search bar and All / Labeled / Unlabeled filter."""

from __future__ import annotations

from PyQt6.QtCore import QPoint, Qt, pyqtSignal
from PyQt6.QtWidgets import (
    QComboBox,
    QHBoxLayout,
    QLabel,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QMenu,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.models import ImageRecord
from src.services.workspace import FilterMode


class FileListPanel(QWidget):
    """Dock widget displaying dataset images with live search and labeled-status filtering."""

    image_selected = pyqtSignal(int)  # index in dataset.images
    image_delete_requested = pyqtSignal(int)  # index in dataset.images

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._records: list[ImageRecord] = []
        self._current_dataset_index: int = -1
        self._updating: bool = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Search input
        self.search_input = QLineEdit()
        self.search_input.setPlaceholderText("Search images...")
        self.search_input.setClearButtonEnabled(True)
        self.search_input.textChanged.connect(self._rebuild_list)
        layout.addWidget(self.search_input)

        # Filter combo + count summary
        filter_row = QHBoxLayout()
        filter_row.setSpacing(6)
        self.filter_combo = QComboBox()
        self.filter_combo.addItem("All", "all")
        self.filter_combo.addItem("Labeled", "labeled")
        self.filter_combo.addItem("Unlabeled", "unlabeled")
        self.filter_combo.currentIndexChanged.connect(self._rebuild_list)
        filter_row.addWidget(self.filter_combo, 1)

        self.summary_label = QLabel("0 / 0")
        self.summary_label.setAlignment(Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter)
        filter_row.addWidget(self.summary_label)
        layout.addLayout(filter_row)

        # Image list
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_current_item_changed)
        self.list_widget.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)
        self.list_widget.customContextMenuRequested.connect(self._on_context_menu)
        layout.addWidget(self.list_widget, 1)

        # Delete image & label button
        self.delete_image_btn = QPushButton("Delete Image & Label")
        self.delete_image_btn.setToolTip(
            "Move selected image and its label file to the 'rejected' folder (Q)"
        )
        self.delete_image_btn.clicked.connect(self._on_delete_clicked)
        layout.addWidget(self.delete_image_btn)

    @property
    def filter_mode(self) -> FilterMode:
        data = self.filter_combo.currentData()
        if data in ("all", "labeled", "unlabeled"):
            return data
        return "all"

    def set_records(self, records: list[ImageRecord], current_index: int = -1) -> None:
        self._records = records
        self._current_dataset_index = current_index
        self._rebuild_list()

    def set_current_index(self, dataset_index: int) -> None:
        self._current_dataset_index = dataset_index
        self._updating = True
        try:
            for row in range(self.list_widget.count()):
                item = self.list_widget.item(row)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == dataset_index:
                    self.list_widget.setCurrentRow(row)
                    break
        finally:
            self._updating = False

    def refresh_record(self, dataset_index: int) -> None:
        """Update item text & summary when annotations or dirty flag change."""
        self._rebuild_list()

    def visible_dataset_indices(self) -> list[int]:
        """Return dataset indices currently visible under active search & filter."""
        indices: list[int] = []
        for row in range(self.list_widget.count()):
            item = self.list_widget.item(row)
            if item is not None:
                indices.append(int(item.data(Qt.ItemDataRole.UserRole)))
        return indices

    def _rebuild_list(self) -> None:
        self._updating = True
        try:
            self.list_widget.clear()
            query = self.search_input.text().strip().lower()
            mode = self.filter_mode

            labeled_count = sum(1 for r in self._records if r.has_annotations)
            total_count = len(self._records)
            self.summary_label.setText(f"{labeled_count}/{total_count} labeled")

            selected_row = -1
            for idx, rec in enumerate(self._records):
                if mode == "labeled" and not rec.has_annotations:
                    continue
                if mode == "unlabeled" and rec.has_annotations:
                    continue
                if query and query not in rec.filename.lower():
                    continue

                marker = "●" if rec.has_annotations else "○"
                dirty = "*" if rec.dirty else ""
                count_str = f" [{len(rec.annotations)}]" if rec.annotations else ""
                label = f"{marker} {rec.filename}{dirty}{count_str}"
                item = QListWidgetItem(label)
                item.setData(Qt.ItemDataRole.UserRole, idx)
                item.setToolTip(str(rec.image_path))
                self.list_widget.addItem(item)
                if idx == self._current_dataset_index:
                    selected_row = self.list_widget.count() - 1

            if selected_row >= 0:
                self.list_widget.setCurrentRow(selected_row)
        finally:
            self._updating = False

    def _on_current_item_changed(
        self,
        current: QListWidgetItem | None,
        previous: QListWidgetItem | None,
    ) -> None:
        if self._updating or current is None:
            return
        idx = int(current.data(Qt.ItemDataRole.UserRole))
        if idx != self._current_dataset_index:
            self._current_dataset_index = idx
            self.image_selected.emit(idx)

    def _on_delete_clicked(self) -> None:
        item = self.list_widget.currentItem()
        if item is not None:
            idx = int(item.data(Qt.ItemDataRole.UserRole))
            self.image_delete_requested.emit(idx)

    def _on_context_menu(self, pos: QPoint) -> None:
        item = self.list_widget.itemAt(pos)
        if item is None:
            return
        idx = int(item.data(Qt.ItemDataRole.UserRole))
        menu = QMenu(self)
        delete_act = menu.addAction("Delete Image && Label...")
        chosen = menu.exec(self.list_widget.mapToGlobal(pos))
        if chosen == delete_act:
            self.image_delete_requested.emit(idx)
