"""UI tests for Canvas drawing (Click-Drag & 2-Click), Zoom/Pan, Undo/Redo, and EXIF banner."""

from __future__ import annotations

from pathlib import Path

from PIL import Image
import pytest
from PyQt6.QtCore import QPointF, Qt

from src.config import AppSettings
from src.core import BBox2D, BBoxAnnotation, ClassRegistry, ImageRecord
from src.formats import PascalVocFormat, YoloFormat
from src.ui.dialogs import LabelSourcePickerDialog
from src.ui.main_window import MainWindow


def _viewport_pos(window: MainWindow, scene_x: float, scene_y: float):
    return window.view.mapFromScene(QPointF(scene_x, scene_y))


def test_canvas_click_drag_and_undo_redo(qtbot, sample_image_dir: Path) -> None:
    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(sample_image_dir)
    window.view.zoom_actual()

    # Switch to Draw Box tool
    window.view.set_tool("draw_bbox")
    assert window.view.active_tool_name == "draw_bbox"

    # Perform Click-Drag gesture from (50, 40) to (250, 180)
    vp = window.view.viewport()
    p1 = _viewport_pos(window, 50.0, 40.0)
    p2 = _viewport_pos(window, 250.0, 180.0)

    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=p1)
    qtbot.mouseMove(vp, pos=p2)
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=p2)

    rec = window.workspace.current_record
    assert rec is not None
    assert len(rec.annotations) == 1
    assert len(window.scene.all_items()) == 1
    assert window.label_panel.list_widget.count() == 1

    created = rec.annotations[0].geometry.bounding_box()
    assert created.xmin == pytest.approx(50.0, abs=1.5)
    assert created.ymin == pytest.approx(40.0, abs=1.5)
    assert created.xmax == pytest.approx(250.0, abs=1.5)
    assert created.ymax == pytest.approx(180.0, abs=1.5)

    # Undo removes annotation across all views
    window.undo_stack.undo()
    assert len(rec.annotations) == 0
    assert len(window.scene.all_items()) == 0
    assert window.label_panel.list_widget.count() == 0

    # Redo restores annotation identically
    window.undo_stack.redo()
    assert len(rec.annotations) == 1
    assert len(window.scene.all_items()) == 1
    assert rec.annotations[0].geometry.bounding_box() == created


def test_canvas_two_click_drawing_and_zoom_invariance(qtbot, sample_image_dir: Path) -> None:
    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(sample_image_dir)
    window.view.zoom_actual()
    window.view.set_tool("draw_bbox")

    vp = window.view.viewport()
    p1 = _viewport_pos(window, 60.0, 60.0)
    p2 = _viewport_pos(window, 160.0, 140.0)

    # First click (no drag) -> enters 2-click mode
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=p1)
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=p1)

    # Move & second click -> finalizes box
    qtbot.mouseMove(vp, pos=p2)
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=p2)
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=p2)

    rec = window.workspace.current_record
    assert rec is not None and len(rec.annotations) == 1
    before_zoom = rec.annotations[0].geometry.bounding_box()

    # Zooming in/out/fit must NEVER alter stored float64 coordinates
    window.view.zoom_in()
    window.view.zoom_in()
    window.view.zoom_out()
    window.view.fit_to_view()

    after_zoom = rec.annotations[0].geometry.bounding_box()
    assert after_zoom == before_zoom


def test_exif_warning_banner_and_visual_toggles(qtbot, sample_image_dir: Path) -> None:
    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(sample_image_dir)

    # Image 0 is normal PNG -> banner hidden
    assert not window.exif_banner.isVisible()

    # Image 2 is EXIF-rotated JPEG (Orientation=6) -> banner visible and dims transposed
    window.load_image_at_index(2)
    assert window.exif_banner.isVisible()
    rec = window.workspace.current_record
    assert rec is not None and (rec.width, rec.height) == (100, 200)

    # Toggle visual aids & theme cleanly
    window.center_toggle_act.toggle()
    window.labels_toggle_act.toggle()
    window.dims_toggle_act.toggle()
    window.crosshair_toggle_act.toggle()
    window.grid_toggle_act.toggle()
    window.loupe_toggle_act.toggle()
    window.snap_toggle_act.toggle()
    window.toggle_theme()
    assert window.settings.theme == "light"
    window.toggle_theme()
    assert window.settings.theme == "dark"


def test_select_move_resize_duplicate_delete_and_high_zoom_overlays(
    qtbot, sample_image_dir: Path, tmp_path: Path
) -> None:
    label_dir = tmp_path / "autosave_labels"
    settings = AppSettings(auto_save=True, show_loupe=True, show_pixel_grid=True)
    window = MainWindow(settings=settings, persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(sample_image_dir, label_target=label_dir, format_name="yolo")
    window.view.zoom_actual()

    # Add a box via DrawBBoxTool
    window.view.set_tool("draw_bbox")
    vp = window.view.viewport()
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 100.0, 100.0))
    qtbot.mouseMove(vp, pos=_viewport_pos(window, 200.0, 200.0))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 200.0, 200.0))

    rec = window.workspace.current_record
    assert rec is not None and len(rec.annotations) == 1
    orig = rec.annotations[0].geometry.bounding_box()

    # SelectTool drag-move box by (+30, +20)
    window.view.set_tool("select")
    start_pt = _viewport_pos(window, 150.0, 150.0)
    end_pt = _viewport_pos(window, 180.0, 170.0)
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=start_pt)
    qtbot.mouseMove(vp, pos=end_pt)
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=end_pt)

    moved = rec.annotations[0].geometry.bounding_box()
    assert moved.xmin == pytest.approx(orig.xmin + 30.0, abs=1.5)
    assert moved.ymin == pytest.approx(orig.ymin + 20.0, abs=1.5)
    assert moved.width == pytest.approx(orig.width, abs=1e-6)
    assert moved.height == pytest.approx(orig.height, abs=1e-6)

    # Undo move restores exact original coordinates
    window.undo_stack.undo()
    assert rec.annotations[0].geometry.bounding_box() == orig

    # Duplicate selected box & delete it
    window.duplicate_selected_annotation()
    assert len(rec.annotations) == 2
    window.delete_selected_annotation()
    assert len(rec.annotations) == 1

    # Zoom to 1200% and move cursor to exercise PixelGridOverlay + LoupeOverlay + CrosshairOverlay
    window.view.set_zoom(12.0)
    qtbot.mouseMove(vp, pos=_viewport_pos(window, 120.0, 120.0))
    window.view.viewport().repaint()

    # Switching image triggers Auto-Save of img_1.txt
    window.next_image()
    assert window.workspace.current_index == 1
    assert (label_dir / "img_1.txt").is_file()
    assert (label_dir / "classes.txt").is_file()


def test_settings_json_persistence(tmp_path: Path) -> None:
    cfg = tmp_path / "settings.json"
    s = AppSettings(theme="light", snap_to_pixel=True, voc_float_mode=False, yolo_precision=12)
    s.save(cfg)
    loaded = AppSettings.load(cfg)
    assert loaded.theme == "light"
    assert loaded.snap_to_pixel is True
    assert loaded.voc_float_mode is False
    assert loaded.yolo_precision == 12


def test_mainwindow_auto_discovers_voc_and_smart_format_switch(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    """Opening a folder with pre-existing VOC labels auto-switches format and renders boxes."""
    voc_root = tmp_path / "voc_ds"
    jpeg_dir = voc_root / "JPEGImages"
    ann_dir = voc_root / "Annotations"
    jpeg_dir.mkdir(parents=True)
    ann_dir.mkdir(parents=True)

    img_path = jpeg_dir / "img1.png"
    Image.new("RGB", (640, 480)).save(img_path)

    reg = ClassRegistry()
    person = reg.add("person")
    rec = ImageRecord(
        image_path=img_path,
        width=640,
        height=480,
        annotations=[BBoxAnnotation(class_id=person.id, geometry=BBox2D(40.5, 50.5, 240.5, 350.5))],
    )
    PascalVocFormat().save_image(rec, ann_dir / "img1.xml", reg)

    # Start MainWindow with default active_format='yolo'
    window = MainWindow(settings=AppSettings(active_format="yolo", auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()

    window.open_image_folder(jpeg_dir)

    assert window.workspace.active_format_name == "pascal_voc"
    assert window.format_combo.currentData() == "pascal_voc"
    assert len(window.scene.all_items()) == 1
    assert window.label_panel.list_widget.count() == 1
    assert window.scene.all_items()[0].geometry_model() == BBox2D(40.5, 50.5, 240.5, 350.5)

    # Now also add a YOLO label in sibling labels/ folder and test smart format switch on toolbar
    yolo_dir = voc_root / "labels"
    yolo_dir.mkdir()
    yolo_reg = ClassRegistry()
    cat = yolo_reg.add("cat")
    yolo_rec = ImageRecord(
        image_path=img_path,
        width=640,
        height=480,
        annotations=[
            BBoxAnnotation(class_id=cat.id, geometry=BBox2D(10.0, 10.0, 110.0, 110.0)),
            BBoxAnnotation(class_id=cat.id, geometry=BBox2D(200.0, 200.0, 300.0, 300.0)),
        ],
    )
    YoloFormat().save_image(yolo_rec, yolo_dir / "img1.txt", yolo_reg)
    (yolo_dir / "classes.txt").write_text("cat\n", encoding="utf-8")

    # Session has no dirty edits -> switching toolbar format to YOLO auto-loads the 2 YOLO boxes
    yolo_idx = window.format_combo.findData("yolo")
    window.format_combo.setCurrentIndex(yolo_idx)
    assert window.workspace.active_format_name == "yolo"
    assert len(window.scene.all_items()) == 2
    assert window.workspace.dataset.classes.names() == ["cat"]

    # Mark record dirty -> switching format back to Pascal VOC must preserve in-memory edits
    window.workspace.current_record.dirty = True
    voc_idx = window.format_combo.findData("pascal_voc")
    window.format_combo.setCurrentIndex(voc_idx)
    assert window.workspace.active_format_name == "pascal_voc"
    assert len(window.scene.all_items()) == 2  # Kept dirty in-memory boxes

    # Explicit Reload Labels from Disk replaces dirty boxes with the 1 VOC box on disk
    window.reload_labels_from_disk(confirm_dirty=False)
    assert len(window.scene.all_items()) == 1
    assert window.workspace.dataset.classes.names() == ["person"]

    # Opening folder again when BOTH YOLO & VOC exist invokes LabelSourcePickerDialog
    called = {"count": 0}

    def fake_exec(self_dlg) -> int:
        called["count"] += 1
        # Select the YOLO entry explicitly
        for r in range(self_dlg.list_widget.count()):
            if "YOLO" in self_dlg.list_widget.item(r).text():
                self_dlg.list_widget.setCurrentRow(r)
                break
        return int(LabelSourcePickerDialog.DialogCode.Accepted)

    monkeypatch.setattr(LabelSourcePickerDialog, "exec", fake_exec)
    window.open_image_folder(jpeg_dir)
    assert called["count"] == 1
    assert window.workspace.active_format_name == "yolo"
    assert len(window.scene.all_items()) == 2


def test_mainwindow_yolo_missing_classes_status_hint(qtbot, tmp_path: Path) -> None:
    img_dir = tmp_path / "raw_yolo"
    img_dir.mkdir()
    Image.new("RGB", (200, 100)).save(img_dir / "sample.png")
    (img_dir / "sample.txt").write_text("0 0.5 0.5 0.4 0.4\n", encoding="utf-8")

    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(img_dir)

    assert len(window.scene.all_items()) == 1
    assert window.workspace.missing_classes_file is True
    assert "classes.txt/data.yaml" in window.status_message_lbl.text()


def test_draw_four_corner_cccd_keypoints_drag_visibility_save_and_reload(
    qtbot, tmp_path: Path
) -> None:
    """End-to-end 4-corner CCCD workflow: click 4 corners -> auto-BBox -> drag -> save -> reload."""
    img_dir = tmp_path / "cccd_images"
    img_dir.mkdir()
    Image.new("RGB", (640, 480), color=(30, 50, 70)).save(img_dir / "cccd_01.png")

    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(img_dir)
    window.view.zoom_actual()

    # Switch to Keypoint tool (K) — default schema is 4 Corners (CCCD)
    window.view.set_tool("draw_keypoint")
    assert window.view.active_tool_name == "draw_keypoint"

    vp = window.view.viewport()
    corners = [(100.0, 80.0), (500.0, 90.0), (490.0, 340.0), (110.0, 330.0)]
    for idx, (cx, cy) in enumerate(corners):
        pt = _viewport_pos(window, cx, cy)
        mods = Qt.KeyboardModifier.ShiftModifier if idx == 2 else Qt.KeyboardModifier.NoModifier
        qtbot.mousePress(vp, Qt.MouseButton.LeftButton, mods, pos=pt)
        qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, mods, pos=pt)

    rec = window.workspace.current_record
    assert rec is not None
    assert len(rec.annotations) == 1
    ann = rec.annotations[0]
    assert len(ann.keypoints) == 4
    # Corner #3 (index 2) was Shift+Clicked -> Occluded (1)
    assert ann.keypoints[0].visibility == 2
    assert ann.keypoints[2].visibility == 1
    # Auto-upgraded from plain yolo to yolo_pose so keypoints won't be lost on save!
    assert window.workspace.active_format_name == "yolo_pose"
    assert window.format_combo.currentData() == "yolo_pose"
    # Tight BBox encloses all 4 corners
    b = ann.geometry.bounding_box()
    assert b.xmin == pytest.approx(100.0, abs=1.5)
    assert b.ymin == pytest.approx(80.0, abs=1.5)
    assert b.xmax == pytest.approx(500.0, abs=1.5)
    assert b.ymax == pytest.approx(340.0, abs=1.5)

    # Drag corner #1 in SelectTool and verify Undo restores it
    window.view.set_tool("select")
    orig_kp0 = ann.keypoints[0]
    p_start = _viewport_pos(window, orig_kp0.x, orig_kp0.y)
    p_end = _viewport_pos(window, 70.0, 60.0)
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=p_start)
    qtbot.mouseMove(vp, pos=p_end)
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=p_end)
    assert ann.keypoints[0].x == pytest.approx(70.0, abs=1.5)
    assert ann.keypoints[0].y == pytest.approx(60.0, abs=1.5)

    window.undo_stack.undo()
    assert ann.keypoints[0] == orig_kp0

    # Right-click corner #1 toggles Visible (2) -> Occluded (1)
    qtbot.mousePress(vp, Qt.MouseButton.RightButton, pos=p_start)
    qtbot.mouseRelease(vp, Qt.MouseButton.RightButton, pos=p_start)
    assert ann.keypoints[0].visibility == 1
    window.undo_stack.undo()
    assert ann.keypoints[0].visibility == 2

    # Save YOLO-Pose (.txt + data.yaml) and reload in a fresh MainWindow
    window.save_current_image()
    assert (img_dir / "cccd_01.txt").is_file()
    assert (img_dir / "data.yaml").is_file()

    window2 = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window2)
    window2.show()
    window2.open_image_folder(img_dir)
    assert window2.workspace.active_format_name == "yolo_pose"
    assert len(window2.scene.all_items()) == 1
    assert len(window2.scene.all_items()[0].keypoints_model()) == 4


def test_attach_keypoints_to_selected_bbox(qtbot, tmp_path: Path) -> None:
    """Drawing a BBox first then clicking with Keypoint tool attaches points to that selected box."""
    img_dir = tmp_path / "attach_kpts"
    img_dir.mkdir()
    Image.new("RGB", (400, 300)).save(img_dir / "card.png")

    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(img_dir)
    window.view.zoom_actual()

    # 1. Draw a box first
    vp = window.view.viewport()
    window.view.set_tool("draw_bbox")
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 50.0, 50.0))
    qtbot.mouseMove(vp, pos=_viewport_pos(window, 250.0, 200.0))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 250.0, 200.0))

    rec = window.workspace.current_record
    assert rec is not None and len(rec.annotations) == 1
    assert window.scene.selected_id == rec.annotations[0].id

    # 2. Switch to Keypoint tool and click 2 corners inside the selected box
    window.view.set_tool("draw_keypoint")
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 60.0, 60.0))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 60.0, 60.0))
    qtbot.mousePress(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 240.0, 65.0))
    qtbot.mouseRelease(vp, Qt.MouseButton.LeftButton, pos=_viewport_pos(window, 240.0, 65.0))

    assert len(rec.annotations) == 1
    assert sum(1 for kp in rec.annotations[0].keypoints if kp.is_labeled) == 2


def test_mainwindow_delete_image_and_label_with_confirmation(
    qtbot, tmp_path: Path, monkeypatch
) -> None:
    from PyQt6.QtWidgets import QMessageBox

    img_dir = tmp_path / "del_test"
    img_dir.mkdir()
    img1 = img_dir / "pic_1.png"
    img2 = img_dir / "pic_2.png"
    Image.new("RGB", (320, 240)).save(img1)
    Image.new("RGB", (320, 240)).save(img2)

    lbl1 = img_dir / "pic_1.txt"
    lbl2 = img_dir / "pic_2.txt"
    lbl1.write_text("0 0.5 0.5 0.4 0.4\n", encoding="utf-8")
    lbl2.write_text("0 0.5 0.5 0.2 0.2\n", encoding="utf-8")
    (img_dir / "classes.txt").write_text("card\n", encoding="utf-8")

    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(img_dir)

    assert len(window.workspace.dataset.images) == 2
    assert window.file_panel.list_widget.count() == 2

    rejected_dir = tmp_path / "rejected"

    # 1. Cancel confirmation -> nothing moved
    monkeypatch.setattr(QMessageBox, "warning", lambda *a, **kw: QMessageBox.StandardButton.No)
    assert window.delete_image_at_index(0, confirm=True) is False
    assert img1.is_file() and lbl1.is_file()
    assert not rejected_dir.exists()

    # 2. Confirm deletion of pic_1 -> moves pic_1.png + pic_1.txt to sibling 'rejected', loads pic_2.png
    captured_messages: list[str] = []

    def _confirm_yes(parent, title, text, *args, **kwargs):
        captured_messages.append(text)
        return QMessageBox.StandardButton.Yes

    monkeypatch.setattr(QMessageBox, "warning", _confirm_yes)
    assert window.delete_image_at_index(0, confirm=True) is True
    assert captured_messages and "rejected" in captured_messages[0].lower()
    assert not img1.exists()
    assert not lbl1.exists()
    assert (rejected_dir / "pic_1.png").is_file()
    assert (rejected_dir / "pic_1.txt").is_file()
    assert (img_dir / "classes.txt").is_file()
    assert not (rejected_dir / "classes.txt").exists()
    assert len(window.workspace.dataset.images) == 1
    assert window.workspace.current_record is not None
    assert window.workspace.current_record.filename == "pic_2.png"
    assert window.file_panel.list_widget.count() == 1
    assert len(window.scene.all_items()) == 1

    # 3. Delete last remaining image -> moves pic_2 to 'rejected' and clears canvas cleanly
    assert window.delete_image_at_index(0, confirm=True) is True
    assert not img2.exists()
    assert not lbl2.exists()
    assert (rejected_dir / "pic_2.png").is_file()
    assert (rejected_dir / "pic_2.txt").is_file()
    assert len(window.workspace.dataset.images) == 0
    assert window.scene.image_width == 0
    assert len(window.scene.all_items()) == 0
    assert window.status_image_lbl.text() == "0 images"


def test_zoom_near_bottom_edge_keeps_target_under_cursor_and_allows_overscroll(
    qtbot, tmp_path: Path
) -> None:
    """Zooming into the bottom edge of an image keeps that point anchored and allows centering it."""
    from PyQt6.QtCore import QPoint
    from PyQt6.QtGui import QWheelEvent

    img_dir = tmp_path / "zoom_edge"
    img_dir.mkdir()
    img_path = img_dir / "tall.png"
    Image.new("RGB", (600, 800), color=(40, 80, 120)).save(img_path)

    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    qtbot.waitExposed(window)
    window.open_image_folder(img_dir)

    view = window.view
    vp = view.viewport()
    vp_rect = vp.rect()

    # Target a point right near the very bottom of the image (y = 796 out of 800).
    bottom_scene_pt = QPointF(300.0, 796.0)
    vp_before = QPointF(view.mapFromScene(bottom_scene_pt))
    assert vp_rect.contains(vp_before.toPoint())

    # Zoom in 6 wheel steps directly at that bottom-edge viewport position.
    zoom_before = view.zoom_factor
    for _ in range(6):
        wheel_ev = QWheelEvent(
            vp_before,
            vp.mapToGlobal(vp_before),
            QPoint(0, 0),
            QPoint(0, 120),
            Qt.MouseButton.NoButton,
            Qt.KeyboardModifier.NoModifier,
            Qt.ScrollPhase.NoScrollPhase,
            False,
        )
        view.wheelEvent(wheel_ev)

    assert view.zoom_factor > zoom_before * 2.0

    # The bottom-edge target point must remain anchored under the cursor and inside the viewport.
    vp_after = QPointF(view.mapFromScene(bottom_scene_pt))
    assert vp.rect().contains(vp_after.toPoint())
    assert abs(vp_after.x() - vp_before.x()) <= 3.0
    assert abs(vp_after.y() - vp_before.y()) <= 3.0

    # Overscroll padding must allow pulling the very bottom edge (y = 800) to the viewport center.
    view.centerOn(QPointF(300.0, 800.0))
    bottom_centered_vp = QPointF(view.mapFromScene(QPointF(300.0, 800.0)))
    assert abs(bottom_centered_vp.y() - vp.rect().height() * 0.5) <= 2.5
