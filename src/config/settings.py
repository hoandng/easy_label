"""Application settings persistence (JSON-backed, UI-agnostic)."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, fields
from pathlib import Path
from typing import Literal

from src.formats.base import ExportOptions

ThemeName = Literal["dark", "light"]
InspectorMode = Literal["xyxy", "cxcywh"]


def default_config_path() -> Path:
    """Return platform-appropriate path for Easy Label user settings JSON."""
    if os.name == "nt":
        base = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        base = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    return base / "easy_label" / "settings.json"


@dataclass
class AppSettings:
    """Persistent user preferences for display, precision, formats, and workflow."""

    # Appearance
    theme: ThemeName = "dark"

    # Bounding box & canvas visual toggles
    show_center: bool = True
    show_labels: bool = True
    show_dimensions: bool = True
    show_keypoints: bool = True
    show_crosshair: bool = True
    show_pixel_grid: bool = True
    pixel_grid_min_zoom: float = 8.0
    show_loupe: bool = False
    loupe_zoom: float = 4.0
    loupe_size: int = 160

    # Drawing & editing precision
    snap_to_pixel: bool = False
    prompt_class_on_create: bool = False
    auto_save: bool = True
    inspector_mode: InspectorMode = "xyxy"

    # Format & export precision
    active_format: str = "yolo"
    yolo_precision: int = 10
    voc_float_mode: bool = True
    voc_precision: int = 8
    coco_precision: int | None = None
    save_empty_files: bool = True
    write_classes_file: bool = True

    # Recent directories
    last_image_dir: str = ""
    last_label_dir: str = ""

    def to_export_options(self) -> ExportOptions:
        return ExportOptions(
            yolo_precision=self.yolo_precision,
            voc_float_mode=self.voc_float_mode,
            voc_precision=self.voc_precision,
            coco_precision=self.coco_precision,
            save_empty_files=self.save_empty_files,
            write_classes_file=self.write_classes_file,
        )

    def save(self, path: Path | None = None) -> Path:
        target = path if path is not None else default_config_path()
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text(
            json.dumps(asdict(self), indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        return target

    @classmethod
    def load(cls, path: Path | None = None) -> AppSettings:
        target = path if path is not None else default_config_path()
        if not target.is_file():
            return cls()
        try:
            raw = json.loads(target.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return cls()
        if not isinstance(raw, dict):
            return cls()
        valid_names = {f.name for f in fields(cls)}
        filtered = {k: v for k, v in raw.items() if k in valid_names}
        return cls(**filtered)
