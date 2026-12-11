# Easy Label

**Easy Label** is a high-precision, desktop image annotation tool built with **PyQt6**, inspired by LabelImg and designed around modern computer-vision labeling standards.

## Core Goals

1. **Multi-Format Compatibility**
   - **Images:** JPG, PNG, BMP, WEBP, GIF, TIFF/TIF (8-bit & 16-bit), PPM/PGM, with automatic **EXIF orientation** handling and mismatch warnings.
   - **Annotations (v1):** **YOLO** (`.txt` + `classes.txt` / `data.yaml`), **Pascal VOC** (`.xml`), and **COCO** (`.json`), built on an extensible Adapter/Plugin architecture.
   - **Hybrid Workflow:** Direct folder/dataset editing for your active format plus lossless **Convert/Export** between formats within a session.

2. **Bounding Box Visual & Precision Aids**
   - Toggleable **center marker** (dot/crosshair), class label, dimensions (`W×H`), and per-class colors.
   - **Full-canvas crosshair**, live sub-pixel cursor readout, and a numeric **Inspector** panel (`xmin/ymin/xmax/ymax` or `cx/cy/w/h`).
   - **Loupe / Magnifier** around the cursor, **Pixel Grid** at high zoom, and optional **Snap-to-Pixel**.
   - Dual drawing interaction: **Click-Drag** and **2-Click**, with instant active-class assignment (plus optional LabelImg-style class picker popup).

3. **Maximum Coordinate Precision**
   - Internal coordinates are stored as **`float64`** in original image pixel space on the continuous domain `[0.0, W] × [0.0, H]` (pixel edges, avoiding classic off-by-one drift).
   - Zero intermediate rounding during zoom, pan, move, or resize.
   - High-precision export tailored to each target format.

## Tech Stack

- **Language & Packaging:** Python (`uv` / `uv_build`)
- **UI Framework:** PyQt6 (`QGraphicsView` / `QGraphicsScene`, 100% Python UI + QSS Dark/Light themes + SVG icons)
- **Image Processing:** Pillow & Qt image loaders
- **Testing:** `pytest` + `pytest-qt`

## Documentation

- [AGENTS.md](AGENTS.md) — Engineering rules, invariants, and guidelines for AI coding agents and contributors.
- [docs/SPECIFICATION.md](docs/SPECIFICATION.md) — Detailed functional, UX, and format specification for v1.
- [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) — Directory layout, layer boundaries, canvas architecture, and extension points.
