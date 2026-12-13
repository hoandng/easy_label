"""Class management dock panel (CRUD, colors, per-class visibility, 1-9 hotkeys)."""

from __future__ import annotations

from PyQt6.QtCore import Qt, pyqtSignal
from PyQt6.QtGui import QColor, QIcon, QPixmap
from PyQt6.QtWidgets import (
    QColorDialog,
    QHBoxLayout,
    QInputDialog,
    QLineEdit,
    QListWidget,
    QListWidgetItem,
    QPushButton,
    QVBoxLayout,
    QWidget,
)

from src.core.classes import ClassRegistry


def _swatch_icon(hex_color: str, size: int = 14) -> QIcon:
    pix = QPixmap(size, size)
    pix.fill(QColor(hex_color))
    return QIcon(pix)


class ClassPanel(QWidget):
    """Manage annotation classes, active drawing class, colors, and class visibility."""

    active_class_changed = pyqtSignal(int)  # class_id
    class_added = pyqtSignal(str)
    class_renamed = pyqtSignal(int, str)
    class_color_changed = pyqtSignal(int, str)
    class_visibility_toggled = pyqtSignal(int, bool)
    class_deleted = pyqtSignal(int)
    load_classes_requested = pyqtSignal()
    save_classes_requested = pyqtSignal()

    def __init__(self, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self._updating: bool = False
        self._active_class_id: int | None = None
        self._registry: ClassRegistry | None = None

        layout = QVBoxLayout(self)
        layout.setContentsMargins(6, 6, 6, 6)
        layout.setSpacing(6)

        # Quick add row
        add_row = QHBoxLayout()
        add_row.setSpacing(4)
        self.new_class_input = QLineEdit()
        self.new_class_input.setPlaceholderText("New class name...")
        self.new_class_input.returnPressed.connect(self._on_add_clicked)
        add_row.addWidget(self.new_class_input, 1)

        self.add_btn = QPushButton("Add")
        self.add_btn.clicked.connect(self._on_add_clicked)
        add_row.addWidget(self.add_btn)
        layout.addLayout(add_row)

        # Class list
        self.list_widget = QListWidget()
        self.list_widget.currentItemChanged.connect(self._on_current_changed)
        self.list_widget.itemChanged.connect(self._on_item_changed)
        layout.addWidget(self.list_widget, 1)

        # Edit buttons row
        btn_row = QHBoxLayout()
        btn_row.setSpacing(4)
        self.rename_btn = QPushButton("Rename")
        self.rename_btn.clicked.connect(self._on_rename_clicked)
        btn_row.addWidget(self.rename_btn)

        self.color_btn = QPushButton("Color")
        self.color_btn.clicked.connect(self._on_color_clicked)
        btn_row.addWidget(self.color_btn)

        self.delete_btn = QPushButton("Delete")
        self.delete_btn.clicked.connect(self._on_delete_clicked)
        btn_row.addWidget(self.delete_btn)
        layout.addLayout(btn_row)

        # Load / Save classes.txt / data.yaml
        io_row = QHBoxLayout()
        io_row.setSpacing(4)
        self.load_btn = QPushButton("Load Classes")
        self.load_btn.clicked.connect(self.load_classes_requested.emit)
        io_row.addWidget(self.load_btn)

        self.save_btn = QPushButton("Save Classes")
        self.save_btn.clicked.connect(self.save_classes_requested.emit)
        io_row.addWidget(self.save_btn)
        layout.addLayout(io_row)

    @property
    def active_class_id(self) -> int | None:
        return self._active_class_id

    def sync_classes(
        self,
        registry: ClassRegistry,
        active_class_id: int | None = None,
    ) -> None:
        self._registry = registry
        self._updating = True
        try:
            self.list_widget.clear()
            all_classes = registry.all_classes()
            if active_class_id is not None and registry.get_by_id(active_class_id) is not None:
                self._active_class_id = active_class_id
            elif self._active_class_id is not None and registry.get_by_id(self._active_class_id) is not None:
                pass
            elif all_classes:
                self._active_class_id = all_classes[0].id
            else:
                self._active_class_id = None

            selected_row = -1
            for idx, cls_item in enumerate(all_classes):
                hotkey_prefix = f"[{idx + 1}] " if idx < 9 else "    "
                item = QListWidgetItem(
                    _swatch_icon(cls_item.color),
                    f"{hotkey_prefix}{cls_item.name}",
                )
                item.setData(Qt.ItemDataRole.UserRole, cls_item.id)
                item.setFlags(item.flags() | Qt.ItemFlag.ItemIsUserCheckable)
                item.setCheckState(
                    Qt.CheckState.Checked if cls_item.visible else Qt.CheckState.Unchecked
                )
                self.list_widget.addItem(item)
                if cls_item.id == self._active_class_id:
                    selected_row = idx

            if selected_row >= 0:
                self.list_widget.setCurrentRow(selected_row)
        finally:
            self._updating = False

    def select_class_id(self, class_id: int) -> None:
        self._active_class_id = class_id
        self._updating = True
        try:
            for row in range(self.list_widget.count()):
                item = self.list_widget.item(row)
                if item is not None and int(item.data(Qt.ItemDataRole.UserRole)) == class_id:
                    self.list_widget.setCurrentRow(row)
                    break
        finally:
            self._updating = False
        self.active_class_changed.emit(class_id)

    def _on_add_clicked(self) -> None:
        name = self.new_class_input.text().strip()
        if not name:
            return
        self.new_class_input.clear()
        self.class_added.emit(name)

    def _on_current_changed(
        self,
        current: QListWidgetItem | None,
        previous: QListWidgetItem | None,
    ) -> None:
        if self._updating or current is None:
            return
        cid = int(current.data(Qt.ItemDataRole.UserRole))
        self._active_class_id = cid
        self.active_class_changed.emit(cid)

    def _on_item_changed(self, item: QListWidgetItem) -> None:
        if self._updating:
            return
        cid = int(item.data(Qt.ItemDataRole.UserRole))
        visible = item.checkState() == Qt.CheckState.Checked
        self.class_visibility_toggled.emit(cid, visible)

    def _on_rename_clicked(self) -> None:
        item = self.list_widget.currentItem()
        if item is None or self._registry is None:
            return
        cid = int(item.data(Qt.ItemDataRole.UserRole))
        cls_item = self._registry.get_by_id(cid)
        if cls_item is None:
            return
        new_name, ok = QInputDialog.getText(
            self,
            "Rename Class",
            "Class name:",
            text=cls_item.name,
        )
        if ok and new_name.strip():
            self.class_renamed.emit(cid, new_name.strip())

    def _on_color_clicked(self) -> None:
        item = self.list_widget.currentItem()
        if item is None or self._registry is None:
            return
        cid = int(item.data(Qt.ItemDataRole.UserRole))
        cls_item = self._registry.get_by_id(cid)
        if cls_item is None:
            return
        chosen = QColorDialog.getColor(QColor(cls_item.color), self, "Pick Class Color")
        if chosen.isValid():
            self.class_color_changed.emit(cid, chosen.name())

    def _on_delete_clicked(self) -> None:
        item = self.list_widget.currentItem()
        if item is None:
            return
        cid = int(item.data(Qt.ItemDataRole.UserRole))
        self.class_deleted.emit(cid)
