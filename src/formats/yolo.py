"""YOLO annotation format adapter (.txt + classes.txt / data.yaml)."""

from __future__ import annotations

from pathlib import Path

import yaml

from src.core.classes import ClassRegistry
from src.core.geometry import BBox2D
from src.core.models import BBoxAnnotation, Dataset, ImageRecord
from src.core.validation import clamp_and_validate_bbox
from src.formats.base import AnnotationFormat, ExportOptions, format_decimal


def load_classes_txt(path: Path, registry: ClassRegistry | None = None) -> ClassRegistry:
    """Load class names (one per line) from a YOLO `classes.txt` file."""
    reg = registry if registry is not None else ClassRegistry()
    if not path.is_file():
        return reg
    lines = path.read_text(encoding="utf-8").splitlines()
    for idx, raw in enumerate(lines):
        name = raw.strip()
        if not name:
            continue
        if reg.get_by_name(name) is None:
            class_id = idx if reg.get_by_id(idx) is None else None
            reg.add(name, class_id=class_id)
    return reg


def save_classes_txt(path: Path, registry: ClassRegistry) -> Path:
    """Save class names (one per line) in registry order to `classes.txt`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    content = "\n".join(cls.name for cls in registry.all_classes())
    if content:
        content += "\n"
    path.write_text(content, encoding="utf-8")
    return path


def load_data_yaml(path: Path, registry: ClassRegistry | None = None) -> ClassRegistry:
    """Load class names from an Ultralytics/YOLO `data.yaml` file (list or id->name dict)."""
    reg = registry if registry is not None else ClassRegistry()
    if not path.is_file():
        return reg
    data = yaml.safe_load(path.read_text(encoding="utf-8"))
    if not isinstance(data, dict) or "names" not in data:
        return reg
    names = data["names"]
    if isinstance(names, list):
        for idx, raw_name in enumerate(names):
            name = str(raw_name).strip()
            if name and reg.get_by_name(name) is None:
                class_id = idx if reg.get_by_id(idx) is None else None
                reg.add(name, class_id=class_id)
    elif isinstance(names, dict):
        for raw_idx in sorted(names.keys(), key=lambda k: int(k)):
            idx = int(raw_idx)
            name = str(names[raw_idx]).strip()
            if name and reg.get_by_name(name) is None:
                class_id = idx if reg.get_by_id(idx) is None else None
                reg.add(name, class_id=class_id)
    return reg


def save_data_yaml(
    path: Path,
    registry: ClassRegistry,
    *,
    dataset_root: Path | None = None,
) -> Path:
    """Write a clean YOLO `data.yaml` referencing the class registry."""
    path.parent.mkdir(parents=True, exist_ok=True)
    classes = registry.all_classes()
    payload: dict[str, object] = {
        "path": str(dataset_root) if dataset_root else ".",
        "nc": len(classes),
        "names": {idx: cls.name for idx, cls in enumerate(classes)},
    }
    path.write_text(
        yaml.safe_dump(payload, sort_keys=False, allow_unicode=True),
        encoding="utf-8",
    )
    return path


def find_yolo_classes_file(
    label_dir: Path,
    image_dir: Path | None = None,
) -> Path | None:
    """Search for `classes.txt`, `data.yaml`, or `data.yml` up to 2 parent levels."""
    search_dirs: list[Path] = [
        label_dir,
        label_dir.parent,
        label_dir.parent.parent,
    ]
    if image_dir is not None:
        search_dirs.extend(
            [
                image_dir,
                image_dir.parent,
                image_dir.parent.parent,
            ]
        )

    filenames = ("classes.txt", "data.yaml", "data.yml")
    seen_dirs: set[Path] = set()
    for directory in search_dirs:
        try:
            resolved_dir = directory.resolve()
        except OSError:
            continue
        if resolved_dir in seen_dirs or not resolved_dir.is_dir():
            continue
        seen_dirs.add(resolved_dir)
        for fname in filenames:
            candidate = resolved_dir / fname
            if candidate.is_file():
                return candidate
    return None


def discover_and_load_yolo_classes(
    label_dir: Path,
    image_dir: Path | None = None,
    registry: ClassRegistry | None = None,
) -> ClassRegistry:
    """Auto-discover `classes.txt` or `data.yaml` up to 2 parent levels near label/image dirs."""
    reg = registry if registry is not None else ClassRegistry()
    found = find_yolo_classes_file(label_dir, image_dir=image_dir)
    if found is None:
        return reg
    if found.suffix.lower() == ".txt":
        return load_classes_txt(found, reg)
    return load_data_yaml(found, reg)


class YoloFormat(AnnotationFormat):
    """Per-image YOLO `.txt` format with high-precision normalized float64 coordinates."""

    name = "yolo"
    display_name = "YOLO (.txt)"
    kind = "per_image"
    file_extension = ".txt"

    def _resolve_class_for_yolo_index(
        self,
        yolo_idx: int,
        classes: ClassRegistry,
    ) -> int:
        all_cls = classes.all_classes()
        if 0 <= yolo_idx < len(all_cls):
            return all_cls[yolo_idx].id
        # Ensure contiguous placeholder classes up to yolo_idx if registry is incomplete.
        while len(classes) <= yolo_idx:
            next_idx = len(classes)
            classes.ensure_id(next_idx)
        return classes.all_classes()[yolo_idx].id

    def load_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
    ) -> list[BBoxAnnotation]:
        if not label_path.is_file():
            return []
        if record.width <= 0 or record.height <= 0:
            raise ValueError(
                f"Image dimensions must be positive before loading YOLO labels: "
                f"{record.image_path} ({record.width}x{record.height})"
            )

        annotations: list[BBoxAnnotation] = []
        for raw_line in label_path.read_text(encoding="utf-8").splitlines():
            line = raw_line.strip()
            if not line or line.startswith("#"):
                continue
            parts = line.split()
            if len(parts) < 5:
                continue
            try:
                yolo_idx = int(parts[0])
                cx_norm = float(parts[1])
                cy_norm = float(parts[2])
                w_norm = float(parts[3])
                h_norm = float(parts[4])
            except ValueError:
                continue

            if yolo_idx < 0:
                continue

            bbox = BBox2D.from_yolo(
                cx_norm,
                cy_norm,
                w_norm,
                h_norm,
                record.width,
                record.height,
            )
            clamped = clamp_and_validate_bbox(bbox, record.width, record.height)
            if clamped is None:
                continue

            class_id = self._resolve_class_for_yolo_index(yolo_idx, classes)
            annotations.append(BBoxAnnotation(class_id=class_id, geometry=clamped))

        return annotations

    def save_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
        options: ExportOptions | None = None,
    ) -> Path:
        opts = options or ExportOptions()
        if record.width <= 0 or record.height <= 0:
            raise ValueError(
                f"Image dimensions must be positive before saving YOLO labels: "
                f"{record.image_path} ({record.width}x{record.height})"
            )

        bboxes = record.bbox_annotations()
        lines: list[str] = []
        precision = max(1, int(opts.yolo_precision))

        for ann in bboxes:
            clamped = clamp_and_validate_bbox(ann.bbox, record.width, record.height)
            if clamped is None:
                continue
            yolo_idx = classes.index_of(ann.class_id)
            if yolo_idx is None:
                classes.ensure_id(ann.class_id)
                yolo_idx = classes.index_of(ann.class_id)
                assert yolo_idx is not None

            cx_n, cy_n, w_n, h_n = clamped.to_yolo(record.width, record.height)
            # Clamp normalized values cleanly to [0.0, 1.0] against tiny float rounding overshoot.
            cx_n = min(max(cx_n, 0.0), 1.0)
            cy_n = min(max(cy_n, 0.0), 1.0)
            w_n = min(max(w_n, 0.0), 1.0)
            h_n = min(max(h_n, 0.0), 1.0)
            lines.append(
                f"{yolo_idx} "
                f"{format_decimal(cx_n, precision)} "
                f"{format_decimal(cy_n, precision)} "
                f"{format_decimal(w_n, precision)} "
                f"{format_decimal(h_n, precision)}"
            )

        if lines or opts.save_empty_files:
            label_path.parent.mkdir(parents=True, exist_ok=True)
            content = "\n".join(lines)
            if content:
                content += "\n"
            label_path.write_text(content, encoding="utf-8")

        return label_path

    def load_dataset(self, dataset: Dataset, source_path: Path) -> Dataset:
        label_dir = source_path if source_path.is_dir() else source_path.parent
        discover_and_load_yolo_classes(label_dir, dataset.root_dir, dataset.classes)
        for record in dataset.images:
            lbl_path = self.label_path_for(record.image_path, label_dir)
            if lbl_path.is_file():
                record.annotations = list(self.load_image(record, lbl_path, dataset.classes))
                record.label_path = lbl_path
                record.dirty = False
        dataset.label_dir = label_dir
        return dataset

    def save_dataset(
        self,
        dataset: Dataset,
        target_path: Path,
        options: ExportOptions | None = None,
    ) -> Path:
        opts = options or ExportOptions()
        label_dir = target_path
        label_dir.mkdir(parents=True, exist_ok=True)
        for record in dataset.images:
            lbl_path = self.label_path_for(record.image_path, label_dir)
            self.save_image(record, lbl_path, dataset.classes, options=opts)
        if opts.write_classes_file and len(dataset.classes) > 0:
            save_classes_txt(label_dir / "classes.txt", dataset.classes)
        return label_dir
