# Easy Label — Functional & UX Specification (v1)

This document captures the agreed product specification for **Easy Label v1**.

---

## 1. Annotation Geometry Scope

- **v1:** 2D Axis-Aligned Bounding Box (`BBox2D`).
- **Future Extensibility:** Data models and canvas item hierarchies are designed from day one to support Oriented Bounding Boxes (OBB), Polygons, and Keypoints without breaking v1 schemas or UI architecture.

---

## 2. Coordinate System & Precision Standard

Follows modern computer-vision labeling standards (CVAT, Roboflow, Label Studio, Ultralytics):

- **Internal Representation:** `float64` in **original image pixel coordinates** over `[0.0, W] × [0.0, H]`.
  - Pixel `(i, j)` spans `[i, i+1] × [j, j+1]`.
  - A full-image box is `[0.0, 0.0, W, H]`, eliminating classic 1-pixel off-by-one drift.
- **No Precision Loss During Editing:** Zooming, panning, moving, and resizing compute directly in image-space `float64`. Viewport rendering uses `QTransform` without rounding stored coordinates.
- **Clamping:** Box coordinates are always clamped to `[0.0, W]` and `[0.0, H]` with `xmin < xmax` and `ymin < ymax`.
- **Snap-to-Pixel:** Optional toggle for interactive drawing/editing when integer pixel boundaries are desired.
- **Export Precision by Format:**
  - **YOLO:** Normalized `cx cy w h` in `[0.0, 1.0]` with high-precision floats (e.g., up to 10 decimal places, configurable).
  - **COCO:** `[x, y, width, height]` as floating-point values.
  - **Pascal VOC:** `<bndbox>` supports configurable **float** (maximum accuracy) or **integer rounding** (compatibility with legacy VOC parsers).

---

## 3. Image Format Support & EXIF Handling

- **Supported Formats (v1):**
  - Standard raster formats via Qt/Pillow: **JPG/JPEG, PNG, BMP, WEBP, GIF, TIFF/TIF (8-bit & 16-bit), PPM/PGM**.
  - 16-bit TIFF images are tone-mapped / normalized cleanly for display without altering pixel dimensions `(W, H)`.
- **EXIF Orientation:**
  - Automatically apply EXIF orientation (`exif_transpose`) on display so coordinates match orientation-aware training pipelines.
  - Display a non-blocking indicator/warning when an image carries a non-normal EXIF orientation tag so users are aware of potential mismatches with tools that ignore EXIF.

---

## 4. Annotation Formats & Storage Workflow

### Supported Formats (v1)
Built on an extensible `AnnotationFormat` Adapter/Plugin registry:
1. **YOLO:** `.txt` per image + `classes.txt` and/or `data.yaml`.
2. **Pascal VOC:** `.xml` per image.
3. **COCO:** Single `.json` file for the dataset (`images`, `annotations`, `categories`).

### Hybrid Storage Workflow
1. **Direct Format Editing:**
   - Open an image folder and a label folder/file.
   - Select the active format (YOLO, Pascal VOC, or COCO) to load and save directly in that format.
2. **Lossless Convert / Export:**
   - Convert or export the current dataset/session to any supported format via the lossless internal representation (`float64`), with configurable export options (e.g., VOC float vs. int, YOLO decimal precision).

---

## 5. Bounding Box Visual Aids & Precision Editing

All visual overlays can be toggled individually from the toolbar/menu or shortcuts:

### Box Overlays
- **Center Marker:** Center dot and/or mini crosshair at `(cx, cy)`.
- **Class Label Badge:** Class name (and optional ID) rendered cleanly with high contrast.
- **Dimensions Readout:** `W × H` display on or near the box.
- **Per-Class Color Coding:** Distinct, customizable color per class; highlighted state when hovered or selected.

### Precision Canvas Tools
- **Full-Canvas Crosshair:** Horizontal and vertical guide lines tracking the cursor across the entire viewport.
- **Live Coordinate Status Bar:** Real-time cursor position `(x, y)` in original image pixel coordinates + current zoom percentage.
- **Numeric Inspector Panel:** View and directly edit exact numbers for the selected box in either:
  - Corner mode: `xmin`, `ymin`, `xmax`, `ymax`
  - Center-size mode: `cx`, `cy`, `w`, `h`
- **Loupe / Magnifier:** Floating magnified view around the cursor for sub-pixel corner placement.
- **Pixel Grid:** Automatic or toggleable pixel boundary grid rendered cleanly at high zoom levels.

### Drawing Interactions
- **Dual Drawing Mode (Always Available):**
  - **Click-Drag:** Press at corner 1, drag, release at corner 2 (LabelImg style).
  - **2-Click:** Click corner 1, move freely (with Loupe/Crosshair), click corner 2 (CVAT/Roboflow style).
- **Post-Draw Class Assignment:**
  - By default, immediately assigns the currently active class so annotation stays fast.
  - Includes an optional setting to open a **Class Picker popup** after each box is drawn (classic LabelImg behavior).

---

## 6. Productivity, Shortcuts & UI

- **LabelImg-Compatible Shortcuts:**
  - `W`: Create bounding box (`DrawBBoxTool`)
  - `A` / `D`: Previous / Next image
  - `Ctrl+S`: Save current image / dataset
  - `Del`: Delete selected box(es)
  - `Ctrl+D`: Duplicate selected box(es)
  - `Ctrl+Z` / `Ctrl+Y` (`Ctrl+Shift+Z`): Full Undo / Redo (`QUndoStack`)
  - `1`–`9`: Quick-select active class
  - `Space` / Middle-mouse drag: Pan canvas; Mouse wheel: Smooth zoom centered on cursor
- **Image List & Auto-Save:**
  - Optional **Auto-Save** when switching images.
  - Search bar and status filter: **All / Labeled / Unlabeled**.
- **Visibility Controls:**
  - Toggle visibility per individual box (Label List panel) and per class (Class panel).
- **Class Management:**
  - Load classes from `classes.txt` or `data.yaml`.
  - Add, rename, recolor, and delete classes directly in the UI.
- **Language & Theme:**
  - **English** UI using standard CV/ML terminology.
  - **Dark Mode** by default, with a quick switch to **Light Mode**.
