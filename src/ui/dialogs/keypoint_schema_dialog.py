"""Dialog for configuring keypoint count, names, dimensionality, and skeleton links."""

from __future__ import annotations

from PyQt6.QtWidgets import (
    QComboBox,
    QDialog,
    QDialogButtonBox,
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

from src.core.models import KeypointSchema


def _format_skeleton(skeleton: list[tuple[int, int]]) -> str:
    return ", ".join(f"{a}-{b}" for a, b in skeleton)


def _parse_skeleton(text: str, count: int) -> list[tuple[int, int]]:
    edges: list[tuple[int, int]] = []
    for raw in text.replace(";", ",").split(","):
        token = raw.strip()
        if not token or "-" not in token:
            continue
        parts = token.split("-", 1)
        try:
            a, b = int(parts[0].strip()), int(parts[1].strip())
        except ValueError:
            continue
        if 0 <= a < count and 0 <= b < count and a != b:
            edges.append((a, b))
    return edges


class KeypointSchemaDialog(QDialog):
    """Configure dataset keypoint schema with built-in presets (4-Corner CCCD, COCO-17) and custom mode."""

    def __init__(self, schema: KeypointSchema, parent: QWidget | None = None) -> None:
        super().__init__(parent)
        self.setWindowTitle("Keypoint Schema (YOLO-Pose)")
        self.resize(480, 320)

        layout = QVBoxLayout(self)
        layout.setSpacing(10)

        # Quick presets
        preset_group = QGroupBox("Quick Presets")
        preset_row = QHBoxLayout(preset_group)
        btn_4corners = QPushButton("4 Corners (CCCD / Card / Plate)")
        btn_4corners.clicked.connect(lambda: self._load_schema(KeypointSchema.four_corners()))
        preset_row.addWidget(btn_4corners)

        btn_coco17 = QPushButton("COCO 17 Pose")
        btn_coco17.clicked.connect(lambda: self._load_schema(KeypointSchema.coco_pose_17()))
        preset_row.addWidget(btn_coco17)
        layout.addWidget(preset_group)

        # Custom schema controls
        custom_group = QGroupBox("Schema Configuration")
        form = QFormLayout(custom_group)

        self.count_spin = QSpinBox()
        self.count_spin.setRange(1, 64)
        self.count_spin.valueChanged.connect(self._on_count_changed)
        form.addRow("Number of keypoints:", self.count_spin)

        self.dim_combo = QComboBox()
        self.dim_combo.addItem("3 — (x, y, visibility 0/1/2) [Recommended]", 3)
        self.dim_combo.addItem("2 — (x, y) only", 2)
        form.addRow("kpt_shape dim:", self.dim_combo)

        self.names_input = QLineEdit()
        self.names_input.setPlaceholderText("top_left, top_right, bottom_right, bottom_left")
        form.addRow("Names (comma-separated):", self.names_input)

        self.skeleton_input = QLineEdit()
        self.skeleton_input.setPlaceholderText("0-1, 1-2, 2-3, 3-0")
        form.addRow("Skeleton edges (0-based):", self.skeleton_input)
        layout.addWidget(custom_group)

        hint = QLabel(
            "Saved automatically as `kpt_shape: [N, dim]` in YOLO-Pose `data.yaml`."
        )
        hint.setWordWrap(True)
        layout.addWidget(hint)

        buttons = QDialogButtonBox(
            QDialogButtonBox.StandardButton.Ok | QDialogButtonBox.StandardButton.Cancel
        )
        ok_btn = buttons.button(QDialogButtonBox.StandardButton.Ok)
        if ok_btn is not None:
            ok_btn.setObjectName("primaryButton")
        buttons.accepted.connect(self.accept)
        buttons.rejected.connect(self.reject)
        layout.addWidget(buttons)

        self._load_schema(schema)

    def _load_schema(self, schema: KeypointSchema) -> None:
        self.count_spin.blockSignals(True)
        self.count_spin.setValue(max(1, schema.num_keypoints))
        self.count_spin.blockSignals(False)

        self.dim_combo.setCurrentIndex(1 if schema.dim == 2 else 0)
        self.names_input.setText(", ".join(schema.names))
        self.skeleton_input.setText(_format_skeleton(schema.skeleton))

    def _on_count_changed(self, count: int) -> None:
        existing = [n.strip() for n in self.names_input.text().split(",") if n.strip()]
        if len(existing) < count:
            for i in range(len(existing), count):
                existing.append(f"kp_{i + 1}")
        else:
            existing = existing[:count]
        self.names_input.setText(", ".join(existing))

    def build_schema(self) -> KeypointSchema:
        count = self.count_spin.value()
        dim = int(self.dim_combo.currentData() or 3)
        raw_names = [n.strip() for n in self.names_input.text().split(",") if n.strip()]
        names = [
            raw_names[i] if i < len(raw_names) else f"kp_{i + 1}"
            for i in range(count)
        ]
        skeleton = _parse_skeleton(self.skeleton_input.text(), count)
        return KeypointSchema(names=names, dim=dim, skeleton=skeleton)
