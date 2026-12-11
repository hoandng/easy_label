"""Workspace service coordinating image folders, active format I/O, filters, and auto-save."""

from __future__ import annotations

from pathlib import Path
from typing import Literal

from src.core.classes import ClassRegistry
from src.core.models import Dataset, ImageRecord
from src.formats import (
    AnnotationFormat,
    ExportOptions,
    FormatRegistry,
    create_default_registry,
    discover_and_load_yolo_classes,
    load_classes_txt,
    load_data_yaml,
    save_classes_txt,
    save_data_yaml,
)
from src.services.image_loader import probe_image_metadata, scan_image_folder

FilterMode = Literal["all", "labeled", "unlabeled"]


class WorkspaceService:
    """UI-agnostic workspace manager for the active labeling session."""

    def __init__(
        self,
        format_registry: FormatRegistry | None = None,
        export_options: ExportOptions | None = None,
    ) -> None:
        self.format_registry: FormatRegistry = (
            format_registry if format_registry is not None else create_default_registry()
        )
        self.export_options: ExportOptions = (
            export_options if export_options is not None else ExportOptions()
        )
        self.dataset: Dataset = Dataset()
        self.active_format_name: str = "yolo"
        self.label_target: Path | None = None
        self.current_index: int = -1
        self._loaded_records: set[Path] = set()

    @property
    def active_format(self) -> AnnotationFormat:
        return self.format_registry.get(self.active_format_name)

    @property
    def current_record(self) -> ImageRecord | None:
        if 0 <= self.current_index < len(self.dataset.images):
            return self.dataset.images[self.current_index]
        return None

    def open_folder(
        self,
        image_dir: Path,
        *,
        label_target: Path | None = None,
        format_name: str | None = None,
        recursive: bool = False,
        preload_labels: bool = True,
    ) -> Dataset:
        """Open an image directory and bind an active label directory/file."""
        if format_name is not None:
            self.active_format_name = format_name.strip().lower()

        image_dir = Path(image_dir)
        image_paths = scan_image_folder(image_dir, recursive=recursive)
        records = [ImageRecord(image_path=p) for p in image_paths]

        classes = ClassRegistry()
        self.dataset = Dataset(
            images=records,
            classes=classes,
            root_dir=image_dir,
            label_dir=None,
        )
        self._loaded_records.clear()

        fmt = self.active_format
        if label_target is None:
            if fmt.kind == "dataset":
                self.label_target = image_dir / f"annotations{fmt.file_extension}"
            else:
                self.label_target = image_dir
        else:
            self.label_target = Path(label_target)

        self.dataset.label_dir = (
            self.label_target.parent if self.label_target.suffix else self.label_target
        )

        # Auto-discover classes.txt / data.yaml if present.
        discover_and_load_yolo_classes(
            self.dataset.label_dir,
            image_dir=image_dir,
            registry=self.dataset.classes,
        )

        if preload_labels and self.label_target is not None:
            if fmt.kind == "dataset":
                if self.label_target.is_file() or (
                    self.label_target.is_dir()
                    and (self.label_target / f"annotations{fmt.file_extension}").is_file()
                ):
                    fmt.load_dataset(self.dataset, self.label_target)
                    for rec in self.dataset.images:
                        self._loaded_records.add(rec.image_path.resolve())
            else:
                self._preload_per_image_labels()

        self.current_index = 0 if self.dataset.images else -1
        return self.dataset

    def _resolve_per_image_label_dir(self) -> Path | None:
        if self.label_target is None:
            return None
        if self.label_target.is_dir():
            return self.label_target
        if self.label_target.suffix:
            return self.label_target.parent
        return self.label_target

    def _preload_per_image_labels(self) -> None:
        """Load per-image annotations for all images that have existing label files."""
        fmt = self.active_format
        label_dir = self._resolve_per_image_label_dir()
        if label_dir is None or not label_dir.is_dir():
            return
        for rec in self.dataset.images:
            lbl_path = fmt.label_path_for(rec.image_path, label_dir)
            if lbl_path.is_file():
                self.ensure_record_metadata(rec)
                rec.annotations = list(fmt.load_image(rec, lbl_path, self.dataset.classes))
                rec.label_path = lbl_path
                rec.dirty = False
                self._loaded_records.add(rec.image_path.resolve())

    def set_active_format(
        self,
        format_name: str,
        *,
        label_target: Path | None = None,
        reload_from_disk: bool = False,
    ) -> None:
        """Switch active format while keeping current session annotations lossless by default."""
        fmt = self.format_registry.get(format_name)
        self.active_format_name = fmt.name

        if label_target is not None:
            self.label_target = Path(label_target)
        elif self.dataset.root_dir is not None:
            if fmt.kind == "dataset":
                base = self.dataset.label_dir or self.dataset.root_dir
                self.label_target = base / f"annotations{fmt.file_extension}"
            else:
                self.label_target = self.dataset.label_dir or self.dataset.root_dir

        if reload_from_disk and self.label_target is not None:
            self._loaded_records.clear()
            if fmt.kind == "dataset":
                fmt.load_dataset(self.dataset, self.label_target)
            else:
                self._preload_per_image_labels()

    def ensure_record_metadata(self, record: ImageRecord) -> ImageRecord:
        """Ensure width, height, depth, and EXIF orientation are populated on `record`."""
        if record.width <= 0 or record.height <= 0:
            if record.image_path.is_file():
                meta = probe_image_metadata(record.image_path)
                record.width = meta.width
                record.height = meta.height
                record.depth = meta.depth
                record.exif_orientation = meta.exif_orientation
        return record

    def ensure_record_loaded(self, record: ImageRecord) -> ImageRecord:
        """Ensure metadata and any existing per-image label file have been loaded once."""
        self.ensure_record_metadata(record)
        resolved = record.image_path.resolve()
        if resolved in self._loaded_records:
            return record

        fmt = self.active_format
        if fmt.kind == "per_image":
            label_dir = self._resolve_per_image_label_dir()
            if label_dir is not None and label_dir.is_dir():
                lbl_path = fmt.label_path_for(record.image_path, label_dir)
                if lbl_path.is_file():
                    record.annotations = list(fmt.load_image(record, lbl_path, self.dataset.classes))
                    record.label_path = lbl_path
                    record.dirty = False
        self._loaded_records.add(resolved)
        return record

    def save_record(self, record: ImageRecord) -> Path:
        """Save annotations for `record` (or entire dataset for COCO) in the active format."""
        self.ensure_record_metadata(record)
        fmt = self.active_format
        if self.label_target is None:
            base = record.image_path.parent
            self.label_target = (
                base / f"annotations{fmt.file_extension}" if fmt.kind == "dataset" else base
            )

        if fmt.kind == "dataset":
            for rec in self.dataset.images:
                self.ensure_record_metadata(rec)
            out_path = fmt.save_dataset(
                self.dataset,
                self.label_target,
                options=self.export_options,
            )
            for rec in self.dataset.images:
                rec.label_path = out_path
                rec.dirty = False
            return out_path

        label_dir = self._resolve_per_image_label_dir()
        assert label_dir is not None
        label_dir.mkdir(parents=True, exist_ok=True)
        lbl_path = fmt.label_path_for(record.image_path, label_dir)
        out_path = fmt.save_image(
            record,
            lbl_path,
            self.dataset.classes,
            options=self.export_options,
        )
        if fmt.name == "yolo" and self.export_options.write_classes_file and len(self.dataset.classes) > 0:
            save_classes_txt(label_dir / "classes.txt", self.dataset.classes)
        record.label_path = out_path
        record.dirty = False
        return out_path

    def save_all(self) -> list[Path]:
        """Save all images in the active format."""
        fmt = self.active_format
        if not self.dataset.images:
            return []
        if fmt.kind == "dataset":
            return [self.save_record(self.dataset.images[0])]
        saved: list[Path] = []
        for rec in self.dataset.images:
            if rec.dirty or rec.annotations or self.export_options.save_empty_files:
                saved.append(self.save_record(rec))
        return saved

    def filtered_indices(
        self,
        *,
        search_text: str = "",
        filter_mode: FilterMode = "all",
    ) -> list[int]:
        """Return indices of images matching search text and labeled/unlabeled filter."""
        query = search_text.strip().lower()
        result: list[int] = []
        for idx, rec in enumerate(self.dataset.images):
            if filter_mode == "labeled" and not rec.has_annotations:
                continue
            if filter_mode == "unlabeled" and rec.has_annotations:
                continue
            if query and query not in rec.filename.lower():
                continue
            result.append(idx)
        return result

    def load_classes_file(self, path: Path) -> ClassRegistry:
        """Load class definitions from a `.txt` or `.yaml`/`.yml` file into the dataset."""
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            return load_data_yaml(path, self.dataset.classes)
        return load_classes_txt(path, self.dataset.classes)

    def save_classes_file(self, path: Path) -> Path:
        """Save class definitions to `.txt` or `.yaml`/`.yml`."""
        suffix = path.suffix.lower()
        if suffix in (".yaml", ".yml"):
            return save_data_yaml(path, self.dataset.classes, dataset_root=self.dataset.root_dir)
        return save_classes_txt(path, self.dataset.classes)
