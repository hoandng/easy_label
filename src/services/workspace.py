"""Workspace service coordinating image folders, auto-discovery, active format I/O, and auto-save."""

from __future__ import annotations

import json
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.core.classes import ClassRegistry
from src.core.models import Dataset, ImageRecord, KeypointSchema
from src.formats import (
    AnnotationFormat,
    ExportOptions,
    FormatRegistry,
    YoloPoseFormat,
    create_default_registry,
    discover_and_load_yolo_classes,
    find_yolo_classes_file,
    is_yolo_pose_label_file,
    load_classes_txt,
    load_data_yaml,
    load_keypoint_schema_from_yaml,
    save_classes_txt,
    save_data_yaml,
    save_pose_data_yaml,
)
from src.services.image_loader import probe_image_metadata, scan_image_folder

FilterMode = Literal["all", "labeled", "unlabeled"]

_IGNORED_YOLO_TXT_NAMES: frozenset[str] = frozenset({"classes.txt", "readme.txt", "notes.txt"})
DEFAULT_REJECTED_DIR_NAME: str = "rejected"


@dataclass(frozen=True)
class DiscoveredLabelSource:
    """A pre-existing annotation source discovered on disk for a set of images."""

    format_name: str
    display_name: str
    label_target: Path
    matched_count: int
    classes_file: Path | None = None


@dataclass(frozen=True)
class DeleteImageResult:
    """Summary of files moved, removed, or updated when deleting an image from the workspace."""

    image_path: Path
    deleted_label_paths: tuple[Path, ...]
    updated_dataset_file: Path | None = None
    moved_image_path: Path | None = None
    moved_label_paths: tuple[Path, ...] = ()
    rejected_dir: Path | None = None


def _substitute_path_segment(path: Path, target_segment: str, replacement: str) -> list[Path]:
    """Replace any matching path segment (case-insensitive) from deepest upward."""
    parts = list(path.parts)
    results: list[Path] = []
    target_lower = target_segment.lower()
    for idx in range(len(parts) - 1, -1, -1):
        if parts[idx].lower() == target_lower:
            new_parts = list(parts)
            new_parts[idx] = replacement
            results.append(Path(*new_parts))
    return results


def _candidate_label_dirs(image_dir: Path) -> list[Path]:
    """Build ordered, deduplicated list of standard candidate label directories."""
    raw: list[Path] = [
        image_dir,
        image_dir / "labels",
        image_dir / "annotations",
        image_dir / "Annotations",
    ]
    # Ultralytics YOLO standard: .../images/<split> -> .../labels/<split>
    raw.extend(_substitute_path_segment(image_dir, "images", "labels"))
    raw.extend(_substitute_path_segment(image_dir, "images", "annotations"))
    raw.extend(_substitute_path_segment(image_dir, "images", "Annotations"))
    # Pascal VOC standard: .../JPEGImages -> .../Annotations
    raw.extend(_substitute_path_segment(image_dir, "JPEGImages", "Annotations"))
    raw.extend(_substitute_path_segment(image_dir, "JPEGImages", "annotations"))
    # Direct sibling folders
    raw.extend(
        [
            image_dir.parent / "labels",
            image_dir.parent / "annotations",
            image_dir.parent / "Annotations",
        ]
    )

    seen: set[Path] = set()
    unique: list[Path] = []
    for candidate in raw:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            unique.append(resolved)
    return unique


def _candidate_coco_dirs(image_dir: Path) -> list[Path]:
    """Build ordered, deduplicated list of directories likely to contain COCO JSON files."""
    raw: list[Path] = [
        image_dir,
        image_dir / "annotations",
        image_dir / "Annotations",
        image_dir.parent,
        image_dir.parent / "annotations",
        image_dir.parent / "Annotations",
    ]
    # Dataset root two levels up for dataset/images/train -> dataset/annotations/
    if image_dir.parent.name.lower() == "images":
        raw.extend(
            [
                image_dir.parent.parent / "annotations",
                image_dir.parent.parent / "Annotations",
                image_dir.parent.parent,
            ]
        )

    seen: set[Path] = set()
    unique: list[Path] = []
    for candidate in raw:
        try:
            resolved = candidate.resolve()
        except OSError:
            continue
        if resolved not in seen and resolved.is_dir():
            seen.add(resolved)
            unique.append(resolved)
    return unique


def _inspect_coco_json(json_path: Path, image_names: set[str], image_rel_paths: set[str]) -> int:
    """Return number of dataset images matched in a valid COCO JSON with >= 1 annotation."""
    try:
        payload = json.loads(json_path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return 0
    if not isinstance(payload, dict):
        return 0
    images = payload.get("images")
    annotations = payload.get("annotations")
    categories = payload.get("categories")
    if not (isinstance(images, list) and isinstance(annotations, list) and isinstance(categories, list)):
        return 0
    if not annotations:
        return 0

    matched_image_ids: set[int] = set()
    for img_entry in images:
        if not isinstance(img_entry, dict) or "file_name" not in img_entry or "id" not in img_entry:
            continue
        fname = str(img_entry["file_name"])
        norm_rel = Path(fname).as_posix()
        base = Path(fname).name
        if norm_rel in image_rel_paths or base in image_names:
            try:
                matched_image_ids.add(int(img_entry["id"]))
            except (TypeError, ValueError):
                continue

    if not matched_image_ids:
        return 0

    # Count matched images that actually have annotations referenced in this COCO file.
    annotated_ids: set[int] = set()
    for ann in annotations:
        if isinstance(ann, dict) and "image_id" in ann:
            try:
                iid = int(ann["image_id"])
            except (TypeError, ValueError):
                continue
            if iid in matched_image_ids:
                annotated_ids.add(iid)
    return len(annotated_ids)


def discover_label_sources(
    image_dir: Path,
    image_paths: list[Path],
    format_registry: FormatRegistry,
    *,
    format_filter: str | None = None,
) -> list[DiscoveredLabelSource]:
    """Auto-discover existing YOLO, Pascal VOC, and COCO label sources for `image_paths`."""
    if not image_paths:
        return []

    resolved_img_dir = Path(image_dir).resolve()
    image_stems = {p.stem for p in image_paths}
    image_names = {p.name for p in image_paths}
    image_rel_paths: set[str] = set()
    for p in image_paths:
        try:
            image_rel_paths.add(p.resolve().relative_to(resolved_img_dir).as_posix())
        except ValueError:
            image_rel_paths.add(p.name)

    filter_key = format_filter.strip().lower() if format_filter else None
    discovered: list[DiscoveredLabelSource] = []

    # 1. Per-image formats (YOLO, YOLO-Pose, Pascal VOC, and any future per-image adapters)
    per_image_formats = [
        fmt
        for fmt in format_registry.all_formats()
        if fmt.kind == "per_image" and (filter_key is None or fmt.name == filter_key)
    ]
    if per_image_formats:
        for cand_dir in _candidate_label_dirs(resolved_img_dir):
            try:
                entries = list(cand_dir.iterdir())
            except OSError:
                continue

            # Disambiguate `.txt` directories between plain YOLO and YOLO-Pose when unfiltered.
            txt_matched_files = [
                entry
                for entry in entries
                if entry.is_file()
                and entry.suffix.lower() == ".txt"
                and entry.name.lower() not in _IGNORED_YOLO_TXT_NAMES
                and entry.stem in image_stems
            ]
            cls_file = find_yolo_classes_file(cand_dir, image_dir=resolved_img_dir)
            has_pose_yaml = (
                cls_file is not None and load_keypoint_schema_from_yaml(cls_file) is not None
            )
            has_pose_txt = any(is_yolo_pose_label_file(f) for f in txt_matched_files[:10])
            is_pose_dir = has_pose_txt or (has_pose_yaml and len(txt_matched_files) > 0)

            for fmt in per_image_formats:
                if fmt.name in ("yolo", "yolo_pose"):
                    if not txt_matched_files:
                        continue
                    if filter_key is None:
                        if fmt.name == "yolo" and is_pose_dir:
                            continue
                        if fmt.name == "yolo_pose" and not is_pose_dir:
                            continue
                    discovered.append(
                        DiscoveredLabelSource(
                            format_name=fmt.name,
                            display_name=fmt.display_name,
                            label_target=cand_dir,
                            matched_count=len(txt_matched_files),
                            classes_file=cls_file,
                        )
                    )
                    continue

                ext = fmt.file_extension.lower()
                matched = sum(
                    1
                    for entry in entries
                    if entry.is_file()
                    and entry.suffix.lower() == ext
                    and entry.stem in image_stems
                )
                if matched > 0:
                    discovered.append(
                        DiscoveredLabelSource(
                            format_name=fmt.name,
                            display_name=fmt.display_name,
                            label_target=cand_dir,
                            matched_count=matched,
                        )
                    )

    # 2. Dataset-level formats (COCO JSON)
    dataset_formats = [
        fmt
        for fmt in format_registry.all_formats()
        if fmt.kind == "dataset" and (filter_key is None or fmt.name == filter_key)
    ]
    if dataset_formats:
        seen_files: set[Path] = set()
        for coco_dir in _candidate_coco_dirs(resolved_img_dir):
            for fmt in dataset_formats:
                ext = fmt.file_extension.lower()
                try:
                    entries = sorted(coco_dir.iterdir(), key=lambda p: p.name.lower())
                except OSError:
                    continue
                for entry in entries:
                    if not entry.is_file() or entry.suffix.lower() != ext:
                        continue
                    resolved_file = entry.resolve()
                    if resolved_file in seen_files:
                        continue
                    seen_files.add(resolved_file)
                    if fmt.name == "coco":
                        matched = _inspect_coco_json(resolved_file, image_names, image_rel_paths)
                        if matched > 0:
                            discovered.append(
                                DiscoveredLabelSource(
                                    format_name=fmt.name,
                                    display_name=fmt.display_name,
                                    label_target=resolved_file,
                                    matched_count=matched,
                                )
                            )

    # Prefer highest matched count, keeping discovery priority order on ties.
    discovered.sort(key=lambda s: -s.matched_count)
    return discovered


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
        self.missing_classes_file: bool = False
        self._loaded_records: set[Path] = set()

    @property
    def active_format(self) -> AnnotationFormat:
        return self.format_registry.get(self.active_format_name)

    @property
    def current_record(self) -> ImageRecord | None:
        if 0 <= self.current_index < len(self.dataset.images):
            return self.dataset.images[self.current_index]
        return None

    def has_any_annotations(self) -> bool:
        return any(rec.has_annotations for rec in self.dataset.images)

    def has_dirty_records(self) -> bool:
        return any(rec.dirty for rec in self.dataset.images)

    def total_annotation_count(self) -> int:
        return sum(len(rec.annotations) for rec in self.dataset.images)

    def discover_sources_for_folder(
        self,
        image_dir: Path,
        *,
        recursive: bool = False,
        format_filter: str | None = None,
    ) -> list[DiscoveredLabelSource]:
        """Discover existing label sources on disk before opening `image_dir`."""
        image_paths = scan_image_folder(Path(image_dir), recursive=recursive)
        return discover_label_sources(
            Path(image_dir),
            image_paths,
            self.format_registry,
            format_filter=format_filter,
        )

    def discover_sources_for_current_dataset(
        self,
        *,
        format_filter: str | None = None,
    ) -> list[DiscoveredLabelSource]:
        """Discover existing label sources on disk for the currently opened image directory."""
        if self.dataset.root_dir is None or not self.dataset.images:
            return []
        image_paths = [rec.image_path for rec in self.dataset.images]
        return discover_label_sources(
            self.dataset.root_dir,
            image_paths,
            self.format_registry,
            format_filter=format_filter,
        )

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
        self.missing_classes_file = False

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

        # Auto-discover classes.txt / data.yaml (and optional kpt_shape) up to 2 parent levels.
        classes_file = find_yolo_classes_file(self.dataset.label_dir, image_dir=image_dir)
        if classes_file is not None:
            discover_and_load_yolo_classes(
                self.dataset.label_dir,
                image_dir=image_dir,
                registry=self.dataset.classes,
            )
            yaml_schema = load_keypoint_schema_from_yaml(classes_file)
            if yaml_schema is not None:
                self.dataset.keypoint_schema = yaml_schema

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

        self.missing_classes_file = (
            fmt.name in ("yolo", "yolo_pose")
            and self.total_annotation_count() > 0
            and classes_file is None
        )
        self.current_index = 0 if self.dataset.images else -1
        return self.dataset

    def reload_labels_from_disk(
        self,
        *,
        format_name: str | None = None,
        label_target: Path | None = None,
    ) -> int:
        """Reload annotations from disk for all images in the current dataset.

        Returns the total number of annotations loaded.
        """
        if format_name is not None:
            fmt = self.format_registry.get(format_name)
            self.active_format_name = fmt.name
        else:
            fmt = self.active_format

        if label_target is not None:
            self.label_target = Path(label_target)
        elif self.label_target is None and self.dataset.root_dir is not None:
            if fmt.kind == "dataset":
                self.label_target = self.dataset.root_dir / f"annotations{fmt.file_extension}"
            else:
                self.label_target = self.dataset.root_dir

        if self.label_target is not None:
            self.dataset.label_dir = (
                self.label_target.parent if self.label_target.suffix else self.label_target
            )

        # Reset in-memory annotations and class list before reading disk source cleanly.
        for rec in self.dataset.images:
            rec.annotations = []
            rec.dirty = False
            rec.label_path = None
        self.dataset.classes = ClassRegistry()
        self._loaded_records.clear()
        self.missing_classes_file = False

        classes_file: Path | None = None
        if self.dataset.label_dir is not None:
            classes_file = find_yolo_classes_file(
                self.dataset.label_dir,
                image_dir=self.dataset.root_dir,
            )
            if classes_file is not None:
                discover_and_load_yolo_classes(
                    self.dataset.label_dir,
                    image_dir=self.dataset.root_dir,
                    registry=self.dataset.classes,
                )
                yaml_schema = load_keypoint_schema_from_yaml(classes_file)
                if yaml_schema is not None:
                    self.dataset.keypoint_schema = yaml_schema

        if self.label_target is not None:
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

        total = self.total_annotation_count()
        self.missing_classes_file = (
            fmt.name in ("yolo", "yolo_pose") and total > 0 and classes_file is None
        )
        return total

    def _resolve_per_image_label_dir(self) -> Path | None:
        if self.label_target is None:
            return None
        if self.label_target.is_dir():
            return self.label_target
        if self.label_target.suffix:
            return self.label_target.parent
        return self.label_target

    def _load_per_image_record(self, rec: ImageRecord, lbl_path: Path) -> None:
        fmt = self.active_format
        if isinstance(fmt, YoloPoseFormat):
            anns = fmt.load_image(
                rec,
                lbl_path,
                self.dataset.classes,
                keypoint_schema=self.dataset.keypoint_schema,
            )
            max_kpts = max((len(a.keypoints) for a in anns), default=0)
            if max_kpts > 0 and max_kpts != self.dataset.keypoint_schema.num_keypoints:
                self.dataset.keypoint_schema = KeypointSchema.custom(
                    max_kpts,
                    dim=self.dataset.keypoint_schema.dim,
                    closed_loop=(max_kpts == 4),
                )
            rec.annotations = list(anns)
        else:
            rec.annotations = list(fmt.load_image(rec, lbl_path, self.dataset.classes))
        rec.label_path = lbl_path
        rec.dirty = False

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
                self._load_per_image_record(rec, lbl_path)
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
            self.dataset.label_dir = (
                self.label_target.parent if self.label_target.suffix else self.label_target
            )
        elif self.dataset.root_dir is not None:
            if fmt.kind == "dataset":
                base = self.dataset.label_dir or self.dataset.root_dir
                self.label_target = base / f"annotations{fmt.file_extension}"
            else:
                self.label_target = self.dataset.label_dir or self.dataset.root_dir

        if reload_from_disk and self.label_target is not None:
            self.reload_labels_from_disk(format_name=fmt.name, label_target=self.label_target)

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
                    self._load_per_image_record(record, lbl_path)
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
        if isinstance(fmt, YoloPoseFormat):
            out_path = fmt.save_image(
                record,
                lbl_path,
                self.dataset.classes,
                options=self.export_options,
                keypoint_schema=self.dataset.keypoint_schema,
            )
            if self.export_options.write_classes_file and len(self.dataset.classes) > 0:
                save_classes_txt(label_dir / "classes.txt", self.dataset.classes)
                save_pose_data_yaml(
                    label_dir / "data.yaml",
                    self.dataset.classes,
                    self.dataset.keypoint_schema,
                    dataset_root=self.dataset.root_dir,
                )
                self.missing_classes_file = False
        else:
            out_path = fmt.save_image(
                record,
                lbl_path,
                self.dataset.classes,
                options=self.export_options,
            )
            if fmt.name == "yolo" and self.export_options.write_classes_file and len(self.dataset.classes) > 0:
                save_classes_txt(label_dir / "classes.txt", self.dataset.classes)
                self.missing_classes_file = False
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

    def label_files_for_record(self, record: ImageRecord) -> list[Path]:
        """Return existing per-image label file(s) associated with `record` on disk."""
        fmt = self.active_format
        if fmt.kind == "dataset":
            return []

        candidates: list[Path] = []
        if record.label_path is not None and record.label_path.is_file():
            candidates.append(record.label_path)

        label_dir = self._resolve_per_image_label_dir()
        if label_dir is not None and label_dir.is_dir():
            expected = fmt.label_path_for(record.image_path, label_dir)
            if expected.is_file():
                candidates.append(expected)

        # Deduplicate while preserving order and never touching shared class/dataset metadata files.
        seen: set[Path] = set()
        result: list[Path] = []
        for path in candidates:
            if path.name.lower() in _IGNORED_YOLO_TXT_NAMES or path.suffix.lower() in (".yaml", ".yml"):
                continue
            resolved = path.resolve()
            if resolved not in seen:
                seen.add(resolved)
                result.append(path)
        return result

    def rejected_dir(self, record: ImageRecord | None = None) -> Path | None:
        """Return the sibling 'rejected' directory next to the opened image directory."""
        image_root = self.dataset.root_dir
        if image_root is None:
            if record is None:
                return None
            image_root = record.image_path.parent
        resolved_root = Path(image_root).resolve()
        return resolved_root.parent / DEFAULT_REJECTED_DIR_NAME

    def _move_record_files_to_rejected(
        self,
        record: ImageRecord,
        label_paths: list[Path],
        base_rejected_dir: Path,
    ) -> tuple[Path | None, tuple[Path, ...], Path]:
        """Move `record`'s image and per-image label file(s) into `base_rejected_dir`."""
        rel_parent = Path(".")
        if self.dataset.root_dir is not None:
            try:
                rel_parent = record.image_path.resolve().parent.relative_to(
                    Path(self.dataset.root_dir).resolve()
                )
            except ValueError:
                rel_parent = Path(".")

        target_dir = base_rejected_dir if rel_parent == Path(".") else (base_rejected_dir / rel_parent)
        resolved_target_dir = target_dir.resolve()
        if record.image_path.exists() and record.image_path.resolve().parent == resolved_target_dir:
            raise ValueError(
                f"Cannot move '{record.image_path.name}' because the current image folder "
                f"is already '{target_dir}'."
            )

        img_exists = record.image_path.exists()
        existing_labels = [p for p in label_paths if p.exists()]
        if not img_exists and not existing_labels:
            return None, (), target_dir

        # Pick a collision-free suffix shared by the image and its paired label(s).
        counter = 0
        while True:
            suffix_tag = "" if counter == 0 else f"_{counter}"
            planned_img: Path | None = (
                target_dir / f"{record.image_path.stem}{suffix_tag}{record.image_path.suffix}"
                if img_exists
                else None
            )
            planned_labels: list[tuple[Path, Path]] = []
            for lbl_path in existing_labels:
                if lbl_path.stem == record.image_path.stem:
                    dst_lbl = target_dir / f"{record.image_path.stem}{suffix_tag}{lbl_path.suffix}"
                else:
                    dst_lbl = target_dir / f"{lbl_path.stem}{suffix_tag}{lbl_path.suffix}"
                planned_labels.append((lbl_path, dst_lbl))

            all_dests = ([planned_img] if planned_img is not None else []) + [
                dst for _, dst in planned_labels
            ]
            if len({d.resolve() for d in all_dests}) == len(all_dests) and not any(
                d.exists() for d in all_dests
            ):
                break
            counter += 1

        target_dir.mkdir(parents=True, exist_ok=True)
        moved_pairs: list[tuple[Path, Path]] = []
        moved_labels: list[Path] = []
        moved_img: Path | None = None
        try:
            for src_lbl, dst_lbl in planned_labels:
                shutil.move(str(src_lbl), str(dst_lbl))
                moved_pairs.append((src_lbl, dst_lbl))
                moved_labels.append(dst_lbl)

            if planned_img is not None:
                shutil.move(str(record.image_path), str(planned_img))
                moved_pairs.append((record.image_path, planned_img))
                moved_img = planned_img
        except Exception:
            for orig_src, moved_dst in reversed(moved_pairs):
                if moved_dst.exists() and not orig_src.exists():
                    try:
                        shutil.move(str(moved_dst), str(orig_src))
                    except OSError:
                        pass
            raise

        return moved_img, tuple(moved_labels), target_dir

    def delete_image(
        self,
        index: int,
        *,
        delete_file: Callable[[Path], None] | None = None,
        move_to_rejected: bool = True,
        rejected_dir: Path | None = None,
    ) -> DeleteImageResult:
        """Remove the image at `index` and its associated label(s) from the workspace.

        By default (`move_to_rejected=True` and `delete_file=None`), moves the image file
        and its per-image label file(s) into a sibling ``rejected`` folder next to the
        opened image directory without touching ``classes.txt`` or ``data.yaml``.

        - For per-image formats (YOLO, YOLO-Pose, Pascal VOC): moves/removes the image file
          and its corresponding label file(s) without touching `classes.txt` or `data.yaml`.
        - For dataset-level formats (COCO): moves/removes the image file, removes the image &
          its annotations from the dataset, and re-saves the COCO `.json` file if it exists on disk.
        """
        if not (0 <= index < len(self.dataset.images)):
            raise IndexError(f"Image index out of range: {index}")

        record = self.dataset.images[index]
        fmt = self.active_format

        label_candidates: list[Path] = (
            self.label_files_for_record(record) if fmt.kind == "per_image" else []
        )

        deleted_labels: list[Path] = []
        moved_image_path: Path | None = None
        moved_label_paths: tuple[Path, ...] = ()
        used_rejected_dir: Path | None = None

        if delete_file is not None or not move_to_rejected:
            remover: Callable[[Path], None] = (
                delete_file if delete_file is not None else (lambda p: p.unlink(missing_ok=True))
            )
            for lbl_path in label_candidates:
                if lbl_path.exists():
                    remover(lbl_path)
                    deleted_labels.append(lbl_path)
            if record.image_path.exists():
                remover(record.image_path)
        else:
            base_rejected = (
                Path(rejected_dir) if rejected_dir is not None else self.rejected_dir(record)
            )
            assert base_rejected is not None
            deleted_labels = [p for p in label_candidates if p.exists()]
            moved_image_path, moved_label_paths, used_rejected_dir = (
                self._move_record_files_to_rejected(record, label_candidates, base_rejected)
            )

        # Remove from in-memory dataset and loaded cache.
        self._loaded_records.discard(record.image_path.resolve())
        self.dataset.images.pop(index)

        # Update current_index cleanly.
        if not self.dataset.images:
            self.current_index = -1
        elif self.current_index > index:
            self.current_index -= 1
        elif self.current_index >= len(self.dataset.images):
            self.current_index = len(self.dataset.images) - 1

        # For dataset-level formats (COCO), update the dataset JSON on disk so deleted image
        # annotations are removed too.
        updated_dataset_file: Path | None = None
        if fmt.kind == "dataset" and self.label_target is not None:
            json_path = (
                self.label_target
                if self.label_target.suffix.lower() == fmt.file_extension
                else self.label_target / f"annotations{fmt.file_extension}"
            )
            if json_path.is_file():
                for rec in self.dataset.images:
                    self.ensure_record_metadata(rec)
                updated_dataset_file = fmt.save_dataset(
                    self.dataset,
                    json_path,
                    options=self.export_options,
                )
                for rec in self.dataset.images:
                    rec.label_path = updated_dataset_file
                    rec.dirty = False

        return DeleteImageResult(
            image_path=record.image_path,
            deleted_label_paths=tuple(deleted_labels),
            updated_dataset_file=updated_dataset_file,
            moved_image_path=moved_image_path,
            moved_label_paths=moved_label_paths,
            rejected_dir=used_rejected_dir,
        )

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
