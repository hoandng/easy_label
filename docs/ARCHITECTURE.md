# Easy Label — Technical Architecture & Directory Guide

This document describes the layered software architecture, directory structure, canvas rendering design, data flow, and extension points for **Easy Label**.

---

## 1. Layered Architecture Overview

Easy Label uses a **Layered (Pure Core)** architecture to keep coordinate math and annotation I/O 100% independent of PyQt6, enabling fast deterministic unit tests and clean extensibility.

```mermaid
flowchart TD
    UI["ui/ (PyQt6 MainWindow, Canvas, Panels, Dialogs, QUndoStack)"]
    CFG["config/ (Settings, Shortcuts)"]
    SRV["services/ (ImageLoader, Workspace, Converter)"]
    FMT["formats/ (YOLO, YOLO-Pose, Pascal VOC, COCO Adapters)"]
    CORE["core/ (Pure Python: BBox2D & Keypoint2D float64, Models, ClassRegistry, Validation)"]

    UI --> SRV
    UI --> FMT
    UI --> CORE
    UI --> CFG
    CFG --> FMT
    SRV --> FMT
    SRV --> CORE
    FMT --> CORE
```

### Layer Rules
1. **`core/` (Pure Python):** Zero PyQt6 imports. Owns `float64` geometry (`BBox2D`, `Keypoint2D`), data models (`Annotation`, `BBoxAnnotation`, `KeypointSchema`, `ImageRecord`, `Dataset`), class registry, and coordinate validation.
2. **`formats/` (Pure Python + PyYAML):** Imports only from `core/`. Implements the `AnnotationFormat` adapter interface (YOLO, YOLO-Pose, Pascal VOC, COCO).
3. **`services/` (UI-Agnostic):** Imports from `core/` and `formats/` (+ Pillow for image decoding). Manages image loading, EXIF normalization, label auto-discovery, workspace state, safe image rejection (`rejected/`), auto-save, and lossless format conversion.
4. **`config/`:** JSON-backed application settings (`AppSettings`, referencing `ExportOptions` from `formats/base.py`) and centralized shortcut definitions (`ShortcutMap`). Does not import from `ui/` or `PyQt6`.
5. **`ui/` (100% Python PyQt6):** No `.ui` Qt Designer files. Owns `QGraphicsView`/`QGraphicsScene` canvas, dock panels, dialogs, themes (`.qss`), and `QUndoStack` commands.

---

## 2. Directory Structure

```text
easy_label/
├── pyproject.toml                 # uv project config & dependencies
├── README.md                      # Project overview
├── AGENTS.md                      # Engineering rules for AI agents & contributors
├── docs/
│   ├── SPECIFICATION.md           # Functional & UX specification
│   └── ARCHITECTURE.md            # This file
├── src/
│   ├── __init__.py            # Entry point main()
│   ├── __main__.py            # Supports `python -m src`
│   ├── app.py                 # QApplication bootstrap, theme loader, DI wiring
│   ├── config/
│   │   ├── __init__.py
│   │   ├── settings.py        # Theme, precision options, toggles, recent paths
│   │   └── shortcuts.py       # LabelImg-compatible keymap
│   │
│   ├── core/                  # PURE PYTHON (0% PyQt6)
│   │   ├── __init__.py
│   │   ├── geometry.py        # BBox2D & Keypoint2D (float64 [0.0, W] x [0.0, H]), clamp, snap, IoU
│   │   ├── models.py          # Annotation, BBoxAnnotation, KeypointSchema, ImageRecord, Dataset
│   │   ├── classes.py         # ClassRegistry (ID, name, color, 1-9 hotkeys)
│   │   └── validation.py      # Bounds, non-zero area, duplicate/integrity checks
│   │
│   ├── formats/               # Extensible Format Adapter / Plugin layer
│   │   ├── __init__.py
│   │   ├── base.py            # AnnotationFormat ABC, ExportOptions, FormatRegistry
│   │   ├── yolo.py            # YOLO (.txt + classes.txt / data.yaml)
│   │   ├── yolo_pose.py       # YOLO-Pose (.txt with keypoints + data.yaml kpt_shape/skeleton)
│   │   ├── pascal_voc.py      # Pascal VOC (.xml — configurable float/int)
│   │   └── coco.py            # COCO (.json — dataset-level BBox + keypoints/skeleton)
│   │
│   ├── services/              # Application services (UI-agnostic)
│   │   ├── __init__.py
│   │   ├── image_loader.py    # Multi-format loader (8/16-bit TIFF, EXIF orientation + warning)
│   │   ├── workspace.py       # Image/label folder state, label auto-discovery, reject-to-folder, auto-save
│   │   └── converter.py       # Lossless Convert/Export across formats
│   │
│   ├── ui/                    # PyQt6 presentation layer (100% Python)
│   │   ├── __init__.py
│   │   ├── main_window.py     # MainWindow, menus, toolbars, status bar, dock wiring
│   │   ├── commands.py        # QUndoCommand subclasses for QUndoStack
│   │   ├── canvas/            # QGraphicsView / QGraphicsScene engine
│   │   │   ├── __init__.py
│   │   │   ├── scene.py       # AnnotationScene (background pixmap + AnnotationItems)
│   │   │   ├── view.py        # AnnotationView (cursor-centered zoom w/ overscroll, pan, tool dispatch)
│   │   │   ├── items/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── base_item.py     # Common interface for future OBB/Polygon items
│   │   │   │   ├── bbox_item.py     # BBoxItem (border, center dot/crosshair, label, WxH)
│   │   │   │   ├── handle_item.py   # 8 precision corner/edge resize handles
│   │   │   │   └── keypoint_item.py # Ordered keypoint markers + skeleton rendering
│   │   │   ├── overlays/
│   │   │   │   ├── __init__.py
│   │   │   │   ├── crosshair.py   # Full-canvas cursor crosshair
│   │   │   │   ├── pixel_grid.py  # High-zoom pixel boundary grid
│   │   │   │   └── loupe.py       # Magnifier widget/overlay around cursor
│   │   │   └── tools/
│   │   │       ├── __init__.py
│   │   │       ├── base_tool.py          # Tool state-machine interface
│   │   │       ├── select_tool.py        # Select, move, resize boxes & drag keypoints
│   │   │       ├── draw_bbox_tool.py     # Dual Click-Drag & 2-Click creation
│   │   │       ├── draw_keypoint_tool.py # Ordered keypoint placement (standalone or attach to BBox)
│   │   │       └── pan_tool.py           # Viewport panning (Space / middle mouse)
│   │   ├── panels/
│   │   │   ├── __init__.py
│   │   │   ├── file_list_panel.py   # Image list + search + All/Labeled/Unlabeled filter
│   │   │   ├── label_list_panel.py  # Per-image box list + per-box visibility toggle
│   │   │   ├── class_panel.py       # Class CRUD, colors, per-class visibility, 1-9 keys
│   │   │   └── inspector_panel.py   # Exact numeric editing (BBox xyxy/cxcywh & Keypoint x/y/visibility)
│   │   ├── dialogs/
│   │   │   ├── __init__.py
│   │   │   ├── class_picker.py          # Optional post-draw class picker popup
│   │   │   ├── export_dialog.py         # Format conversion & precision configuration
│   │   │   ├── keypoint_schema_dialog.py # Keypoint presets (4-Corner, COCO-17) & custom schema editor
│   │   │   ├── label_source_picker.py   # Picker shown when multiple existing label sources are discovered
│   │   │   └── settings_dialog.py       # Display toggles, snap-to-pixel, VOC mode, auto-save
│   │   └── themes/
│   │       ├── __init__.py
│   │       ├── dark.qss             # Default Dark Mode stylesheet
│   │       └── light.qss            # Light Mode stylesheet
│   │
│   └── assets/
│       └── icons/             # HiDPI SVG icons
│
└── tests/                         # Mirrors src/ (synthetic fixtures generated in conftest.py)
    ├── conftest.py
    ├── core/
    │   ├── test_geometry.py
    │   └── test_models.py
    ├── formats/
    │   ├── test_yolo.py
    │   ├── test_yolo_pose.py
    │   ├── test_pascal_voc.py
    │   ├── test_coco.py
    │   └── test_roundtrip.py
    ├── services/
    │   ├── test_image_loader.py
    │   └── test_workspace.py
    └── ui/
        ├── test_canvas.py
        └── test_inspector.py
```

---

## 3. Canvas & State Synchronization Flow

### Canvas Engine (`ui/canvas/`)
- **`AnnotationScene` (`QGraphicsScene`):** Holds the background image `QGraphicsPixmapItem` aligned to scene rect `(0.0, 0.0, W, H)` so scene coordinates equal exact original image pixel coordinates (`float64`).
- **`AnnotationView` (`QGraphicsView`):** Handles cursor-centered smooth zooming with overscroll margins (allowing easy corner annotation at high zoom), panning, and forwards pointer/keyboard events to the active tool (`SelectTool`, `DrawBBoxTool`, `DrawKeypointTool`, or `PanTool`).
- **Cosmetic Rendering:** Box borders, center markers, keypoint dots/skeletons, and resize handles use cosmetic pens / scale-invariant sizing so visuals remain crisp from 10% to 3200% zoom without distorting stored coordinates.
- **Overlays:** `CrosshairOverlay`, `PixelGridOverlay` (drawn when zoom exceeds threshold), and `LoupeOverlay` render in foreground/viewport space without interfering with hit-testing.

### Mutation & Undo/Redo Flow (`QUndoStack`)
Every user edit — whether drawn on the canvas, dragged/resized via handles, keypoint-edited, typed into the Inspector, or changed in the Label/Class panel — pushes a `QUndoCommand` (`AddAnnotationCommand`, `DeleteAnnotationCommand`, `UpdateGeometryCommand`, `UpdateKeypointsCommand`, `ChangeClassCommand`) onto the central `QUndoStack`:

```mermaid
flowchart LR
    Action["Canvas / Inspector / Panel Action"] --> Cmd["QUndoCommand -> QUndoStack"]
    Cmd --> Model["ImageRecord (core/models.py)"]
    Model --> Sync["Sync Signals"]
    Sync --> Canvas["AnnotationScene"]
    Sync --> List["LabelListPanel"]
    Sync --> Insp["InspectorPanel"]
    Sync --> Dirty["Workspace Dirty Flag / Auto-Save"]
```

This guarantees all views remain strictly consistent and Undo/Redo works uniformly across every interaction.

---

## 4. Extension Points

1. **Adding a New Annotation Format (e.g., CreateML, LabelMe, CSV):**
   - Create a new module in `src/formats/` subclassing `AnnotationFormat` (`formats/base.py`).
   - Register it in `FormatRegistry`. No changes required in `core/` or `ui/canvas/`.
2. **Adding Future Geometries (OBB, Polygon):**
   - Add a new geometry dataclass in `core/geometry.py` and `Annotation` subclass in `core/models.py`.
   - Add a matching `BaseAnnotationItem` subclass in `ui/canvas/items/` and a tool in `ui/canvas/tools/`.
   - Extend format adapters that support the new geometry.
