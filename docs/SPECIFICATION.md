# Easy Label — Functional & UX Specification (v1)

This document captures the agreed product specification for **Easy Label v1**.

---

## 1. Annotation Geometry Scope

- **v1:**
  - 2D Axis-Aligned Bounding Box (`BBox2D`).
  - Ordered 2D Keypoints (`Keypoint2D` with `x`, `y`, and visibility `0 = Absent`, `1 = Occluded`, `2 = Visible`) governed by a configurable dataset `KeypointSchema` (built-in presets for **4-Corner** documents/cards/plates and **COCO-17** human pose, plus **Custom** 1–64 keypoint schemas with `dim=2` or `dim=3` and skeleton links).
- **Future Extensibility:** Data models and canvas item hierarchies are designed from day one to support Oriented Bounding Boxes (OBB) and Polygons without breaking v1 schemas or UI architecture.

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
  - **YOLO:** Normalized `cx cy w h` in `[0.0, 1.0]` with high-precision floats (default up to 10 decimal places, configurable).
  - **YOLO-Pose:** Normalized `cx cy w h x1 y1 [v1] ...` in `[0.0, 1.0]` with high-precision floats plus Ultralytics-compatible `data.yaml` (`kpt_shape`, `keypoint_names`, `skeleton`).
  - **COCO:** `[x, y, width, height]` and optional `[x1, y1, v1, ...]` keypoints as floating-point values, with 1-based category skeleton links.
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
2. **YOLO-Pose:** `.txt` per image (`class cx cy w h x1 y1 [v1] ...`) + Ultralytics-compatible `data.yaml` (`kpt_shape`, `keypoint_names`, `skeleton`).
3. **Pascal VOC:** `.xml` per image.
4. **COCO:** Single `.json` file for the dataset (`images`, `annotations`, `categories`, including keypoints & 1-based skeletons).

### Hybrid Storage & Auto-Discovery Workflow
1. **Smart Label Auto-Discovery:**
   - When opening an image folder, Easy Label scans standard label layouts (`labels/`, `annotations/`, `Annotations/`, Ultralytics `images/<split> -> labels/<split>`, Pascal VOC `JPEGImages -> Annotations`, and COCO `.json` files).
   - If multiple existing label sources are detected, a **Label Source Picker** dialog lets the user choose which source to load (or start empty).
2. **Direct Format Editing:**
   - Open an image folder and a label folder/file.
   - Select the active format (YOLO, YOLO-Pose, Pascal VOC, or COCO) to load and save directly in that format.
3. **Lossless Convert / Export:**
   - Convert or export the current dataset/session to any supported format via the lossless internal representation (`float64`), with configurable export options (e.g., VOC float vs. int, YOLO decimal precision).

---

## 5. Bounding Box Visual Aids & Precision Editing

All visual overlays can be toggled individually from the toolbar/menu or shortcuts:

### Box & Keypoint Overlays
- **Center Marker:** Center dot and/or mini crosshair at `(cx, cy)`.
- **Class Label Badge:** Class name (and optional ID) rendered cleanly with high contrast.
- **Dimensions Readout:** `W × H` display on or near the box.
- **Keypoints & Skeleton:** Color-coded keypoint markers with visibility styling (`Visible`, `Occluded`, `Absent`) and configurable skeleton edges.
- **Per-Class Color Coding:** Distinct, customizable color per class; highlighted state when hovered or selected.

### Precision Canvas Tools
- **Full-Canvas Crosshair:** Horizontal and vertical guide lines tracking the cursor across the entire viewport.
- **Live Coordinate Status Bar:** Real-time cursor position `(x, y)` in original image pixel coordinates + current zoom percentage.
- **Cursor-Centered Zoom with Overscroll:** Smooth mouse-wheel zoom anchored to the cursor position, with overscroll margins so image corners remain easy to annotate at high magnification.
- **Numeric Inspector Panel:** View and directly edit exact `float64` numbers for the selected annotation:
  - Bounding box corner mode: `xmin`, `ymin`, `xmax`, `ymax`
  - Bounding box center-size mode: `cx`, `cy`, `w`, `h`
  - Keypoint editor: per-keypoint `x`, `y`, and visibility (`Absent (0)` / `Occluded (1)` / `Visible (2)`)
- **Loupe / Magnifier:** Floating magnified view around the cursor for sub-pixel corner placement.
- **Pixel Grid:** Automatic or toggleable pixel boundary grid rendered cleanly at high zoom levels.

### Drawing Interactions
- **Dual Bounding Box Drawing Mode (`W`, Always Available):**
  - **Click-Drag:** Press at corner 1, drag, release at corner 2 (LabelImg style).
  - **2-Click:** Click corner 1, move freely (with Loupe/Crosshair), click corner 2 (CVAT/Roboflow style).
- **Ordered Keypoint Drawing Mode (`F`):**
  - *Left-click:* Place Visible (`2`) keypoint; *Shift + Left-click:* Place Occluded (`1`) keypoint; *Right-click:* Skip / Absent (`0`).
  - Supports both **standalone N-point sequence** (auto-computes a tight `float64` enclosing `BBox2D` on completion) and **attach-to-selected-BBox** (fills remaining unlabeled slots on the active box).
- **Post-Draw Class Assignment:**
  - By default, immediately assigns the currently active class so annotation stays fast.
  - Includes an optional setting to open a **Class Picker popup** after each box is drawn (classic LabelImg behavior).

---

## 6. Productivity, Shortcuts & UI

- **LabelImg-Compatible Shortcuts (`src/config/shortcuts.py`):**
  - `Ctrl+O` / `Ctrl+R`: Open image folder / Change label directory
  - `Ctrl+S` / `Ctrl+Shift+E`: Save current image/dataset / Convert & Export dataset
  - `A` / `D`: Previous / Next image
  - `Q`: Reject current image (with confirmation, moves image and associated label files to a `rejected/` folder and updates COCO JSON if applicable)
  - `W` / `F` / `V`: Draw Bounding Box / Draw Keypoints / Select tool
  - `E`: Delete selected annotation
  - `Ctrl+D`: Duplicate selected annotation
  - `Ctrl+Z` / `Ctrl+Y` (`Ctrl+Shift+Z`): Full Undo / Redo (`QUndoStack`)
  - `1`–`9`: Quick-select active class
  - `Space` / Middle-mouse drag: Pan canvas; Mouse wheel: Smooth cursor-centered zoom; `Ctrl+=` / `Ctrl+-` / `Ctrl+0` / `Ctrl+1`: Zoom In / Out / Fit / 100%
  - `C` / `T` / `M` / `P` / `X` / `L` / `G` / `S`: Toggle Center / Labels / Dimensions / Keypoints / Crosshair / Loupe / Pixel Grid / Snap-to-Pixel
- **Image List, Safe Rejection & Auto-Save:**
  - Optional **Auto-Save** when switching images.
  - Search bar and status filter: **All / Labeled / Unlabeled**.
  - Safe image rejection moves unwanted images and their labels into a `rejected/` folder rather than permanently deleting files.
- **Visibility Controls:**
  - Toggle visibility per individual box (Label List panel) and per class (Class panel).
- **Class Management:**
  - Load classes from `classes.txt` or `data.yaml`.
  - Add, rename, recolor, and delete classes directly in the UI.
- **Language & Theme:**
  - **English** UI using standard CV/ML terminology.
  - **Dark Mode** by default, with a quick switch to **Light Mode**.
