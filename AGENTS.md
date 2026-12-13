# AGENTS.md — Easy Label Engineering Guidelines

This file defines the mandatory architectural rules, coordinate-precision invariants, and development conventions for **Easy Label**. Both human contributors and AI agents MUST follow these rules.

> For full product requirements see `docs/SPECIFICATION.md`. For folder structure and data flow see `docs/ARCHITECTURE.md`.

---

## 1. Project Overview & Scope

- **App:** Desktop image annotation tool in **PyQt6** (`src/`, managed with `uv`).
- **v1 Geometry Scope:** 2D Axis-Aligned Bounding Boxes (`BBox2D`) and ordered 2D Keypoints (`Keypoint2D` with `KeypointSchema`). Keep core models (`Annotation`) and canvas items (`BaseAnnotationItem`) extensible so OBB and Polygon can be added later without breaking v1.
- **UI Language & Theme:** English UI (standard CV/ML terminology), Dark Mode by default with a Light Mode toggle.

---

## 2. Hard Invariants (Never Violate)

### 2.1 Coordinate Precision & Reference Frame
1. **Internal Representation:** Always store bounding boxes in **original image pixel space** using **`float64`** (`float` in Python) on the continuous extent `[0.0, W] × [0.0, H]`, where pixel `(i, j)` covers `[i, i+1] × [j, j+1]`.
2. **No Off-by-One Bugs:** A full-image bounding box is `[0.0, 0.0, float(W), float(H)]` — never `[1, 1, W, H]` or `[0, 0, W-1, H-1]`.
3. **Zero Intermediate Rounding:** Never round coordinates to integers during zoom, pan, drag, resize, or internal conversions. All canvas geometry math operates in image-space `float64`; viewport projection is handled solely by `QGraphicsView`'s `QTransform`.
4. **Clamping & Validation:** Always clamp coordinates to `[0.0, W]` and `[0.0, H]`, enforce `xmin < xmax` and `ymin < ymax`, and reject degenerate zero-area boxes.
5. **Snap-to-Pixel:** Must be strictly **optional** (toggleable in UI/settings) and applied only during interactive drawing/editing — never silently forced on loaded or exported data.
6. **Format-Specific Export Precision:**
   - **YOLO:** Normalized `cx cy w h` in `[0.0, 1.0]` written with high precision (default up to 10 decimal places or configurable, stripping unnecessary drift without truncating prematurely).
   - **YOLO-Pose:** Normalized `cx cy w h x1 y1 [v1] ...` in `[0.0, 1.0]` with high-precision floats plus Ultralytics-compatible `data.yaml` (`kpt_shape`, `keypoint_names`, `skeleton`).
   - **COCO:** `[x, y, width, height]` (and optional keypoints `[x, y, v, ...]`) as `float`.
   - **Pascal VOC:** `<bndbox>` supports configurable output mode: exact `float` or standard rounded `int` (explicitly controlled by user setting).

### 2.2 Image & EXIF Handling
1. Support JPG, PNG, BMP, WEBP, GIF, TIFF/TIF (8-bit & 16-bit), and PPM/PGM.
2. Always respect **EXIF Orientation** when loading images so displayed dimensions `(W, H)` and coordinates match modern CV pipelines (PIL `exif_transpose` / OpenCV orientation-aware decoding). Surface a clear non-blocking warning when an image has a non-normal EXIF orientation tag.

---

## 3. Architectural & Dependency Rules

The codebase follows a strict **Layered (Pure Core)** architecture under `src/`:

| Layer | Directory | Allowed Imports | Forbidden Imports |
| --- | --- | --- | --- |
| **Core** | `core/` | Python stdlib only | `PyQt6`, `formats/`, `services/`, `ui/` |
| **Formats** | `formats/` | stdlib, `PyYAML`, `core/` | `PyQt6`, `services/`, `ui/` |
| **Services** | `services/` | stdlib, `Pillow`, `core/`, `formats/` | `PyQt6.QtWidgets` (keep UI-agnostic) |
| **Config** | `config/` | stdlib, `formats/base.py` (`ExportOptions`) | `PyQt6`, `ui/` |
| **UI** | `ui/` | `PyQt6`, `core/`, `formats/`, `services/`, `config/` | — |

### PyQt6 UI Conventions
1. **100% Python UI:** Do NOT create or use Qt Designer `.ui` files. Build all widgets programmatically in Python.
2. **Styling & Icons:** Keep styling in `ui/themes/dark.qss` and `ui/themes/light.qss`. Use SVG icons in `assets/icons/` for crisp HiDPI rendering.
3. **Canvas Engine:** Use `QGraphicsView` / `QGraphicsScene` with separated `items/`, `overlays/`, and `tools/` (state machine for Select, DrawBBox, DrawKeypoint, Pan). Use cosmetic pens (`pen.setCosmetic(True)`) for box outlines, center markers, keypoints, and handles so line widths stay crisp at any zoom level.
4. **Single Source of Truth & Undo/Redo:** Every mutation to annotations (add, delete, move, resize, edit keypoints, change class, numeric inspector edit) MUST go through `QUndoCommand` on `QUndoStack` (`ui/commands.py`) so Canvas, Label List, and Inspector always stay synchronized.

---

## 4. Format Adapter & Storage Rules

1. Every annotation format implements the abstract `AnnotationFormat` interface in `formats/base.py` and registers with `FormatRegistry`.
2. Distinguish clearly between:
   - **Per-image formats** (YOLO `.txt`, YOLO-Pose `.txt`, Pascal VOC `.xml`): read/write one file per image in the label directory.
   - **Dataset-level formats** (COCO `.json`): load/save a single JSON file referencing all images in the dataset.
3. **Convert / Export** (`services/converter.py`) must convert through the lossless internal `core/models.py` representation so precision is preserved across formats.

---

## 5. Testing & Verification Standards

1. Mirror `src/` under `tests/` (`tests/core/`, `tests/formats/`, `tests/services/`, `tests/ui/`).
2. Use `pytest` for pure Python layers and `pytest-qt` (`qtbot`) for UI/canvas tests.
3. **Mandatory test coverage for every change to `core/` or `formats/`:**
   - Edge cases at `[0.0, 0.0]`, `[W, H]`, and sub-pixel coordinates (e.g., `12.375`).
   - Roundtrip precision tests: `Internal -> YOLO -> Internal`, `Internal -> YOLO-Pose -> Internal`, `Internal -> COCO -> Internal`, `Internal -> Pascal VOC (float) -> Internal` verifying error `< 1e-6` px (or expected tolerance for VOC int mode).
   - EXIF-rotated image loading and 16-bit TIFF loading tests in `tests/services/test_image_loader.py`.
4. Use `uv` for dependency management and running commands (`uv run pytest`, `uv run easy-label`).

---

## 6. Coding Style

- Use type annotations (`from __future__ import annotations`, full typing on public functions and dataclasses).
- Keep modules focused and cohesive — avoid monolithic files (e.g., do not dump canvas drawing, tool state machines, and overlays into one file).
- Prefer explicit, self-documenting names and small pure helper functions in `core/` and `formats/`.
