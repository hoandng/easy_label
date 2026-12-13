"""LabelImg-compatible keyboard shortcut definitions."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class ShortcutMap:
    """Centralized key sequences used by actions in the main window and canvas."""

    # File & Navigation
    open_folder: str = "Ctrl+O"
    change_label_dir: str = "Ctrl+R"
    save: str = "Ctrl+S"
    export_dataset: str = "Ctrl+E"
    delete_image: str = "Ctrl+Shift+Delete"
    prev_image: str = "A"
    next_image: str = "D"

    # Tools & Editing
    draw_bbox: str = "W"
    draw_keypoint: str = "K"
    select_tool: str = "V"
    delete_box: str = "Delete"
    duplicate_box: str = "Ctrl+D"
    undo: str = "Ctrl+Z"
    redo: str = "Ctrl+Y"
    redo_alt: str = "Ctrl+Shift+Z"

    # View & Zoom
    zoom_in: str = "Ctrl+="
    zoom_out: str = "Ctrl+-"
    zoom_fit: str = "Ctrl+0"
    zoom_actual: str = "Ctrl+1"

    # Precision & Visual Overlays
    toggle_center: str = "C"
    toggle_labels: str = "T"
    toggle_dimensions: str = "M"
    toggle_keypoints: str = "P"
    toggle_crosshair: str = "X"
    toggle_loupe: str = "L"
    toggle_pixel_grid: str = "G"
    toggle_snap: str = "S"


DEFAULT_SHORTCUTS = ShortcutMap()
