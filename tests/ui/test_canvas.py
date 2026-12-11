"""UI tests for Canvas drawing (Click-Drag & 2-Click), Zoom/Pan, Undo/Redo, and EXIF banner."""

from __future__ import annotations

from pathlib import Path

import pytest
from PyQt6.QtCore import QPointF, Qt

from src.config import AppSettings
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
