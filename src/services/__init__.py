"""UI-agnostic application services (image loader, workspace, converter)."""

from __future__ import annotations

from src.services.converter import ConversionResult, ConverterService
from src.services.image_loader import (
    EXIF_ORIENTATION_LABELS,
    EXIF_ORIENTATION_TAG,
    SUPPORTED_IMAGE_EXTENSIONS,
    ImageMetadata,
    LoadedImage,
    is_supported_image,
    load_image,
    probe_image_metadata,
    scan_image_folder,
)
from src.services.workspace import (
    DeleteImageResult,
    DiscoveredLabelSource,
    FilterMode,
    WorkspaceService,
    discover_label_sources,
)

__all__ = [
    "ConversionResult",
    "ConverterService",
    "DeleteImageResult",
    "DiscoveredLabelSource",
    "EXIF_ORIENTATION_LABELS",
    "EXIF_ORIENTATION_TAG",
    "FilterMode",
    "ImageMetadata",
    "LoadedImage",
    "SUPPORTED_IMAGE_EXTENSIONS",
    "WorkspaceService",
    "discover_label_sources",
    "is_supported_image",
    "load_image",
    "probe_image_metadata",
    "scan_image_folder",
]
