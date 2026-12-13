"""Label list dock panel showing annotations on the current image with visibility toggles."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QHBoxLayout,
    QLabel,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.classes import ClassRegistry
from src.core.models import Annotation, BBoxAnnotation


def _color_swatch_icon(hex_color: str, size: int = 12) -> QIcon:
    pixmap = QPixmap(size, size)
    pixmap.fill(QColor(hex_color))
    return QIcon(pixmap)


class LabelListPanel(QWidget):
    """Displays all annotations in the active image with per-box visibility checkboxes."""

    annotation_selected = pyqtSignal(object)  # str | None
    annotation_visibility_toggled = pyqtSignal(str, bool)  # annotation_id, visible
    annotation_delete_requested = pyqtSignal(str)
    annotation_edit_class_requested = pyqtSignal(str)

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._updating: bool = False

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        header = QHBoxLayout()
        self.count_label = QLabel("Boxes: 0")
        header.addWidget(self.count_label, 1)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.setToolTip("Delete selected box (Del)")
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        header.addWidget(self.delete_btn)
        layout.addLayout(header)

        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_current_changed)
        self.list_widget.itemChanged.connect(self._on_item_changed)
        self.list_widget.itemDoubleClicked.connect(self._on_item_double_clicked)
        layout.addWidget(self.list_widget, 1)

    def sync_annotations(
        self,
        annotations: list[Annotation],
        classes: ClassRegistry,
        selected_id: str | None = None,
    ) -> None:
        self._updating = True
        try:
            self.list_widget.clear()
            self.count_label.setText(f"Boxes: {len(annotations)}")

            selected_row = -1
            for idx, ann in enumerate(annotations):
                cls_item = classes.get_by_id(ann.class_id)
                cls_name = cls_item.name if cls_item is not None else f"class_{ann.class_id}"
                color = cls_item.color if cls_item is not None else "#FF5252"
                bbox = ann.geometry.bounding_box()
                kpt_suffix = ""
                if isinstance(ann, BBoxAnnotation) and ann.has_keypoints:
                    labeled_kpts = sum(1 for kp in ann.keypoints if kp.is_labeled)
                    kpt_suffix = f" · {labeled_kpts}/{len(ann.keypoints)} kpts"
                text = f"{cls_name}  ({bbox.width:.1f}×{bbox.height:.1f}){kpt_suffix}"

                item = QListWidgetItem(_color_swatch_icon(color), text)
                item.setData(Qt.ItemDataRole.UserRole, ann.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked if ann.visible else Qt.CheckState.Unchecked
                )
                self.list_widget.addItem(item)
                if ann.id == selected_id:
                    selected_row = idx

            if selected_row >= 0:
                self.list_widget.setCurrentRow(selected_row)
            else:
                self.list_widget.setCurrentRow(-1)
        finally:
            self._updating = False

    def set_selected_id(self, annotation_id: str | None) -> None:
        self._updating = True
        try:
            if annotation_id is None:
                self.list_widget.clearSelection()
                self.list_widget.setCurrentRow(-1)
                return
            for row in range(self.list_widget.count()):
                item = self.list_widget.item(row)
                if item is not None and item.data(Qt.ItemDataRole.UserRole) == annotation_id:
                    self.list_widget.setCurrentRow(row)
                    break
        finally:
            self._updating = False

    def _on_current_changed(
        self,
        current: QListWidgetItem | None,
        previous: QListWidgetItem | None,
    ) -> None:
        if self._updating:
            return
        ann_id = current.data(Qt.ItemDataRole.UserRole) if current is not None else None
        self.annotation_selected.emit(ann_id)

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._updating:
            return
        ann_id = item.data(Qt.ItemDataRole.UserRole)
        visible = item.checkState() == Qt.CheckState.Checked
        self.annotation_visibility_toggled.emit(str(ann_id), visible)

    def _on_item_double_clicked(self, item: QListWidgetItem) -> None:
        ann_id = item.data(Qt.ItemDataRole.UserRole)
        if ann_id is not None:
            self.annotation_edit_class_requested.emit(str(ann_id))

    def _on_delete_clicked(self) -> None:
        item = self.list_widget.currentItem()
        if item is not None:
            ann_id = item.data(Qt.ItemDataRole.UserRole)
            if ann_id is not None:
                self.annotation_delete_requested.emit(str(ann_id))
