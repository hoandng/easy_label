"""Base annotation format adapter interface and registry (pure Python)."""

from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from src.core.classes import ClassRegistry
from src.core.models import BBoxAnnotation, Dataset, ImageRecord

FormatKind = Literal["per_image", "dataset"]


@dataclass
class ExportOptions:
    """Configurable precision and serialization options across annotation formats."""

    yolo_precision: int = 10
    voc_float_mode: bool = True
    voc_precision: int = 8
    coco_precision: int | None = None
    save_empty_files: bool = True
    write_classes_file: bool = True


def format_decimal(value: float, decimals: int) -> str:
    """Format a float with fixed maximum decimal places, avoiding scientific notation."""
    text = f"{float(value):.{decimals}f}"
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    if text in ("", "-0"):
        return "0"
    return text


class AnnotationFormat(ABC):
    """Abstract base interface for annotation format adapters."""

    name: str
    display_name: str
    kind: FormatKind
    file_extension: str

    def label_path_for(self, image_path: Path, label_dir: Path) -> Path:
        """Compute per-image label file path for a given image path and label directory."""
        return label_dir / f"{image_path.stem}{self.file_extension}"

    def load_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
    ) -> list[BBoxAnnotation]:
        """Load annotations for a single image (per-image formats)."""
        raise NotImplementedError(f"Format '{self.name}' is dataset-level; use load_dataset().")

    def save_image(
        self,
        record: ImageRecord,
        label_path: Path,
        classes: ClassRegistry,
        options: ExportOptions | None = None,
    ) -> Path:
        """Save annotations for a single image (per-image formats)."""
        raise NotImplementedError(f"Format '{self.name}' is dataset-level; use save_dataset().")

    @abstractmethod
    def load_dataset(self, dataset: Dataset, source_path: Path) -> Dataset:
        """Load annotations for an entire dataset from a directory or dataset file."""

    @abstractmethod
    def save_dataset(
        self,
        dataset: Dataset,
        target_path: Path,
        options: ExportOptions | None = None,
    ) -> Path:
        """Save annotations for an entire dataset to a directory or dataset file."""


class FormatRegistry:
    """Registry of available `AnnotationFormat` plugins."""

    def __init__(self) -> None:
        self._formats: dict[str, AnnotationFormat] = {}

    def register(self, fmt: AnnotationFormat) -> None:
        key = fmt.name.strip().lower()
        if not key:
            raise ValueError("Format name cannot be empty")
        self._formats[key] = fmt

    def get(self, name: str) -> AnnotationFormat:
        key = name.strip().lower()
        if key not in self._formats:
            available = ", ".join(sorted(self._formats.keys()))
            raise KeyError(f"Unknown format '{name}'. Available: {available}")
        return self._formats[key]

    def has(self, name: str) -> bool:
        return name.strip().lower() in self._formats

    def all_formats(self) -> list[AnnotationFormat]:
        return list(self._formats.values())

    def names(self) -> list[str]:
        return list(self._formats.keys())
