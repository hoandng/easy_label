"""Optional LabelImg-style Class Picker popup dialog."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QDialog,
    QDialogButtonBox,
    QLabel,
    QLineEdit,
    QListWidget,
    QVBoxLayout,
    QWidget,
)


class ClassPickerDialog(QDialog):
    """Modal dialog allowing the user to pick an existing class or type a new one."""

    def __init__(
        self,
        class_names: list[str],
        default_name: str = "",
        parent: QWidget | None = None,
    ) -> None:
        super().__init__(parent)
        self.setWindowTitle("Select Class")
        self.resize(300, 340)

        layout = QVBoxLayout(self)
        layout.addWidget(QLabel("Enter or choose a class label:"))

        self.name_input = QLineEdit(default_name)
        self.name_input.setPlaceholderText("Class name...")
        self.name_input.selectAll()
        self.name_input.textChanged.connect(self._filter_list)
        layout.addWidget(self.name_input)

        self.list_widget = QListWidget()
        self._all_names = list(class_names)
        self.list_widget.addItems(self._all_names)
        self.list_widget.itemClicked.connect(lambda item: self.name_input.setText(item.text()))
        self.list_widget.itemDoubleClicked.connect(self._accept_item)
        layout.addWidget(self.list_widget, 1)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self.name_input.setFocus()

    def _filter_list(self, text: str) -> None:
        query = text.strip().lower()
        self.list_widget.clear()
        for name in self._all_names:
            if not query or query in name.lower():
                self.list_widget.addItem(name)

    def _accept_item(self, item) -> None:
        self.name_input.setText(item.text())
        self.accept()

    def selected_class_name(self) -> str:
        return self.name_input.text().strip()
