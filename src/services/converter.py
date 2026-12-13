"""Lossless dataset conversion and export service via internal core models."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from src.core.classes import ClassRegistry
from src.core.models import Dataset, ImageRecord
from src.formats import (
    ExportOptions,
    FormatRegistry,
    create_default_registry,
    discover_and_load_yolo_classes,
)
from src.services.image_loader import probe_image_metadata, scan_image_folder


@dataclass(frozen=True)
class ConversionResult:
    """Summary of an export or conversion run."""

    source_format: str
    target_format: str
    output_path: Path
    image_count: int
    annotation_count: int
    class_count: int


class ConverterService:
    """Convert or export datasets across YOLO, Pascal VOC, and COCO losslessly."""

    def __init__(self, format_registry: FormatRegistry | None = None) -> None:
        self.format_registry: FormatRegistry = (
            format_registry if format_registry is not None else create_default_registry()
        )

    def export_dataset(
        self,
        dataset: Dataset,
        target_format_name: str,
        target_path: Path,
        *,
        source_format_name: str = "internal",
        options: ExportOptions | None = None,
    ) -> ConversionResult:
        """Export an in-memory `Dataset` to `target_format_name` at `target_path`."""
        target_fmt = self.format_registry.get(target_format_name)

        # Ensure dimensions are known for every record before normalized/bounded export.
        for rec in dataset.images:
            if (rec.width <= 0 or rec.height <= 0) and rec.image_path.is_file():
                meta = probe_image_metadata(rec.image_path)
                rec.width = meta.width
                rec.height = meta.height
                rec.depth = meta.depth
                rec.exif_orientation = meta.exif_orientation

        output_path = target_fmt.save_dataset(
            dataset,
            Path(target_path),
            options=options or ExportOptions(),
        )

        total_anns = sum(len(rec.annotations) for rec in dataset.images)
        return ConversionResult(
            source_format=source_format_name,
            target_format=target_fmt.name,
            output_path=output_path,
            image_count=len(dataset.images),
            annotation_count=total_anns,
            class_count=len(dataset.classes),
        )

    def convert_on_disk(
        self,
        image_dir: Path,
        source_format_name: str,
        source_label_path: Path,
        target_format_name: str,
        target_label_path: Path,
        *,
        options: ExportOptions | None = None,
        recursive: bool = False,
    ) -> ConversionResult:
        """Load annotations from disk in `source_format_name` and convert to `target_format_name`."""
        source_fmt = self.format_registry.get(source_format_name)
        image_dir = Path(image_dir)
        source_label_path = Path(source_label_path)

        records: list[ImageRecord] = []
        for img_path in scan_image_folder(image_dir, recursive=recursive):
            meta = probe_image_metadata(img_path)
            records.append(
                ImageRecord(
                    image_path=img_path,
                    width=meta.width,
                    height=meta.height,
                    depth=meta.depth,
                    exif_orientation=meta.exif_orientation,
                )
            )

        classes = ClassRegistry()
        label_dir = source_label_path if source_label_path.is_dir() else source_label_path.parent
        discover_and_load_yolo_classes(label_dir, image_dir=image_dir, registry=classes)

        dataset = Dataset(
            images=records,
            classes=classes,
            root_dir=image_dir,
            label_dir=label_dir,
        )
        source_fmt.load_dataset(dataset, source_label_path)

        return self.export_dataset(
            dataset,
            target_format_name,
            target_label_path,
            source_format_name=source_fmt.name,
            options=options,
        )
