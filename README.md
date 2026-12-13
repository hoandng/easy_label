<div align="center">

# Easy Label

**High-precision, modern desktop image annotation tool built with PyQt6.**

_Sub-pixel `float64` accuracy · Bounding Boxes & Pose Keypoints · YOLO, YOLO-Pose, Pascal VOC & COCO · Zero off-by-one drift_

[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776AB?logo=python&logoColor=white)](https://www.python.org/)
[![PyQt6](https://img.shields.io/badge/UI-PyQt6-41CD52?logo=qt&logoColor=white)](https://www.riverbankcomputing.com/software/pyqt/)
[![uv](https://img.shields.io/badge/managed%20by-uv-DE5FE9?logo=uv&logoColor=white)](https://docs.astral.sh/uv/)
[![Formats](https://img.shields.io/badge/formats-YOLO%20%7C%20YOLO--Pose%20%7C%20VOC%20%7C%20COCO-0A66C2)](#supported-annotation-formats)
[![Precision](https://img.shields.io/badge/precision-float64%20sub--pixel-orange)](#coordinate-system--precision)

</div>

---

## Why Easy Label?

**Easy Label** is a fast, local-first desktop annotator inspired by LabelImg and rebuilt from the ground up around modern computer-vision standards (Ultralytics, CVAT, Roboflow, Label Studio).

- **True `float64` Sub-Pixel Precision** — Coordinates live in continuous original-image pixel space `[0.0, W] × [0.0, H]` with zero intermediate integer rounding during zoom, pan, drag, resize, or format conversion.
- **BBox + Pose Keypoints Out of the Box** — Label 2D bounding boxes and ordered keypoints (4-corner documents/ID cards/plates, COCO-17 human pose, or custom 1–64 point schemas) with skeleton previews and visibility states (`Absent`, `Occluded`, `Visible`).
- **4 Native Formats + Lossless Conversion** — Work directly in **YOLO**, **YOLO-Pose**, **Pascal VOC**, or **COCO**, and convert datasets between formats through a lossless internal model.
- **Smart Auto-Discovery** — Open an image folder and Easy Label automatically detects existing label directories (`labels/`, `annotations/`, `Annotations/`, `images/<split> → labels/<split>`, `JPEGImages → Annotations`, or COCO `.json`) and lets you pick when multiple sources exist.
- **Safe, Productive Workflow** — LabelImg-compatible shortcuts, dual **Click-Drag** & **2-Click** drawing, full Undo/Redo (`QUndoStack`), Auto-Save, Dark/Light themes, and a safe **Reject (`Q`)** action that moves unwanted images & labels to a `rejected/` folder instead of permanently deleting them.

---

## Key Features

### Precision Canvas & Visual Aids

- **Cosmetic HiDPI Rendering:** Crisp borders, 8 resize handles, and markers from 10% to 3200% zoom without distorting stored coordinates.
- **Toggleable Overlays:** Center marker (`C`), class badge (`T`), `W × H` dimensions (`M`), keypoints & skeleton (`P`), full-canvas crosshair (`X`), floating **Loupe / Magnifier** (`L`), high-zoom **Pixel Grid** (`G`), and optional **Snap-to-Pixel** (`S`).
- **Smooth Navigation:** Cursor-centered mouse-wheel zoom with overscroll (so image corners are effortless to annotate at high zoom) plus `Space` / middle-mouse panning.
- **Numeric Inspector Panel:** Inspect and directly edit exact `float64` coordinates in either **Corner (`xmin, ymin, xmax, ymax`)** or **Center-Size (`cx, cy, w, h`)** mode, plus per-keypoint `(x, y, visibility)` editing.

### Dual Drawing & Fast Keypoint Workflows

- **Bounding Boxes (`W`):** Both **Click-Drag** (LabelImg style) and **2-Click** (CVAT/Roboflow style) work seamlessly at any time. Assigns the active class immediately, with an optional post-draw Class Picker popup.
- **Keypoints & Pose (`F`):**
  - _Left-click:_ Place **Visible (`2`)** keypoint
  - _Shift + Left-click:_ Place **Occluded (`1`)** keypoint
  - _Right-click:_ Skip / mark **Absent (`0`)**
  - Click N points standalone to auto-compute a tight `float64` enclosing bounding box, or attach keypoints directly to a selected bounding box.
  - Built-in schema presets for **4 Corners (ID Card / Document / License Plate)**, **COCO 17 Pose**, and **Custom (1–64 keypoints, 2D or 3D)**.

### Image Format Support & EXIF Integrity

- **Supported Raster Formats:** `JPG/JPEG`, `PNG`, `BMP`, `WEBP`, `GIF`, `TIFF/TIF` (**8-bit & 16-bit** with clean tone-mapped display), and `PPM/PGM`.
- **EXIF Orientation Aware:** Automatically applies EXIF orientation (`exif_transpose`) so `(W, H)` and coordinates match modern CV training pipelines, while displaying a non-blocking warning whenever a non-normal EXIF orientation tag is detected.

---

## Supported Annotation Formats

| Format         | Layout                | BBox |    Keypoints / Pose    | Metadata & Precision                                                      |
| :------------- | :-------------------- | :--: | :--------------------: | :------------------------------------------------------------------------ |
| **YOLO**       | Per-image `.txt`      | Yes  |           —            | `classes.txt` / `data.yaml`, configurable precision (default 10 decimals) |
| **YOLO-Pose**  | Per-image `.txt`      | Yes  |  Yes (`dim=2` or `3`)  | Ultralytics `data.yaml` with `kpt_shape`, `keypoint_names`, `skeleton`    |
| **Pascal VOC** | Per-image `.xml`      | Yes  |           —            | Configurable exact `float` or standard rounded `int` `<bndbox>`           |
| **COCO**       | Dataset-level `.json` | Yes  | Yes (1-based skeleton) | Full `float` `[x, y, w, h]`, categories, keypoints & skeleton             |

---

## Quick Start

### Prerequisites

- **Python 3.12+**
- [**uv**](https://docs.astral.sh/uv/) (recommended for fast, reproducible installs)

### Install & Run with `uv`

```bash
git clone https://github.com/hoandng/easy_label.git
cd easy_label
uv sync
uv run easy-label
```

### Alternative: Run via `pip`

```bash
git clone https://github.com/hoandng/easy_label.git
cd easy_label
python -m venv .venv
# Windows (PowerShell):
.venv\Scripts\Activate.ps1
# macOS / Linux:
# source .venv/bin/activate
pip install -e .
easy-label
```

You can also launch the module directly with `python -m src`.

---

## Keyboard Shortcuts

Easy Label uses LabelImg-familiar bindings designed for one-handed speed:

| Category              | Shortcut                             | Action                                                               |
| :-------------------- | :----------------------------------- | :------------------------------------------------------------------- |
| **File & Navigation** | `Ctrl+O`                             | Open image folder (with label auto-discovery)                        |
|                       | `Ctrl+R`                             | Change label directory / file                                        |
|                       | `Ctrl+S`                             | Save current image / dataset                                         |
|                       | `Ctrl+Shift+E`                       | Convert / Export dataset to another format                           |
|                       | `A` / `D`                            | Previous / Next image                                                |
|                       | `Q`                                  | Reject current image (moves image & labels to `rejected/`)           |
| **Tools & Editing**   | `W`                                  | Draw Bounding Box (`Click-Drag` or `2-Click`)                        |
|                       | `F`                                  | Draw Keypoints (`Left`=Visible, `Shift+Left`=Occluded, `Right`=Skip) |
|                       | `V`                                  | Select / Move / Resize tool                                          |
|                       | `E`                                  | Delete selected annotation                                           |
|                       | `Ctrl+D`                             | Duplicate selected annotation                                        |
|                       | `Ctrl+Z` / `Ctrl+Y` (`Ctrl+Shift+Z`) | Undo / Redo                                                          |
|                       | `1` – `9`                            | Quick-select active class                                            |
| **View & Zoom**       | `Mouse Wheel`                        | Smooth cursor-centered zoom (with overscroll)                        |
|                       | `Space` / `Middle Drag`              | Pan canvas                                                           |
|                       | `Ctrl+=` / `Ctrl+-`                  | Zoom in / Zoom out                                                   |
|                       | `Ctrl+0` / `Ctrl+1`                  | Fit to window / Actual size (100%)                                   |
| **Visual Overlays**   | `C`                                  | Toggle center marker                                                 |
|                       | `T`                                  | Toggle class label badges                                            |
|                       | `M`                                  | Toggle `W × H` dimensions                                            |
|                       | `P`                                  | Toggle keypoints & skeleton                                          |
|                       | `X`                                  | Toggle full-canvas crosshair                                         |
|                       | `L`                                  | Toggle cursor loupe / magnifier                                      |
|                       | `G`                                  | Toggle high-zoom pixel grid                                          |
|                       | `S`                                  | Toggle snap-to-pixel                                                 |

---

## Coordinate System & Precision

Easy Label follows the continuous pixel-edge coordinate convention used by modern CV pipelines:

- Every pixel `(i, j)` spans the continuous square `[i, i + 1] × [j, j + 1]`.
- A full-image bounding box is `[0.0, 0.0, float(W), float(H)]` — eliminating classic `[0, 0, W-1, H-1]` off-by-one drift.
- All internal geometry (`BBox2D`, `Keypoint2D`) is stored in `float64` original-image pixel coordinates, clamped to `[0.0, W] × [0.0, H]`, and never silently rounded.
- Format roundtrips (`Internal → YOLO / YOLO-Pose / COCO / VOC-float → Internal`) are tested to preserve sub-pixel accuracy (`< 1e-6` px).

---

## Architecture

Easy Label uses a strict **Layered (Pure Core)** architecture under `src/` so geometry math, models, and format adapters remain 100% independent of PyQt6:

```text
src/
├── core/        # Pure Python: float64 BBox2D & Keypoint2D, models, ClassRegistry, validation
├── formats/     # Pluggable adapters: YOLO, YOLO-Pose, Pascal VOC, COCO (+ FormatRegistry)
├── services/    # UI-agnostic: EXIF/16-bit ImageLoader, WorkspaceService, lossless Converter
├── config/      # JSON-backed AppSettings & centralized ShortcutMap
├── ui/          # 100% Python PyQt6 UI: QGraphicsView canvas, overlays, tools, panels, dialogs, QSS themes
└── assets/      # HiDPI SVG icons
```

See the detailed technical docs for deeper context:

- [**docs/ARCHITECTURE.md**](docs/ARCHITECTURE.md) — Layer boundaries, full directory guide, canvas engine, `QUndoStack` flow, and extension points.
- [**docs/SPECIFICATION.md**](docs/SPECIFICATION.md) — Complete functional, UX, format, and precision specification.
- [**AGENTS.md**](AGENTS.md) — Mandatory engineering invariants and guidelines for contributors and AI coding agents.

---

## Development & Testing

Install dev dependencies and run the full `pytest` + `pytest-qt` test suite:

```bash
uv sync --group dev
uv run pytest
```

Tests mirror `src/` under `tests/` (`tests/core/`, `tests/formats/`, `tests/services/`, `tests/ui/`), including sub-pixel edge-case tests, cross-format roundtrip precision tests, EXIF-rotated & 16-bit TIFF loading tests, and PyQt6 canvas/inspector tests.

---

## Roadmap

- [x] 2D Axis-Aligned Bounding Boxes (`BBox2D`) with `float64` precision
- [x] Keypoints & Pose Estimation (`Keypoint2D`, `KeypointSchema`, YOLO-Pose & COCO keypoints)
- [x] YOLO, YOLO-Pose, Pascal VOC, and COCO adapters + lossless converter
- [x] Label auto-discovery, safe `rejected/` workflow, EXIF & 16-bit TIFF support
- [x] Dark & Light QSS themes, Loupe, Pixel Grid, Crosshair, Numeric Inspector, full Undo/Redo
- [ ] Oriented Bounding Boxes (OBB)
- [ ] Polygons & Segmentation masks
- [ ] Additional format adapters (LabelMe, CreateML, CSV)
