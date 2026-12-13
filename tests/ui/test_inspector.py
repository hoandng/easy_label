"""UI tests for numeric Inspector editing synchronized with Canvas and QUndoStack."""

from __future__ import annotations

from pathlib import Path

import pytest

from src.config import AppSettings
from src.core import KPT_OCCLUDED, KPT_VISIBLE, BBox2D, BBoxAnnotation, Keypoint2D
from src.ui.commands import AddAnnotationCommand
from src.ui.main_window import MainWindow


def test_inspector_subpixel_edit_xyxy_and_cxcywh(qtbot, sample_image_dir: Path) -> None:
    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(sample_image_dir)

    rec = window.workspace.current_record
    assert rec is not None
    cls_0 = window.workspace.dataset.classes.all_classes()[0]
    cls_1 = window.workspace.dataset.classes.add("second_class")
    window.class_panel.sync_classes(window.workspace.dataset.classes, cls_0.id)

    initial_bbox = BBox2D(12.375, 24.625, 112.375, 124.625)
    ann = BBoxAnnotation(class_id=cls_0.id, geometry=initial_bbox)
    window.undo_stack.push(AddAnnotationCommand(rec, ann, window._sync_all))

    # Inspector displays exact sub-pixel coordinates in xyxy mode
    insp = window.inspector_panel
    assert insp.mode == "xyxy"
    assert insp.spin_0.value() == pytest.approx(12.375, abs=1e-4)
    assert insp.spin_1.value() == pytest.approx(24.625, abs=1e-4)
    assert insp.spin_2.value() == pytest.approx(112.375, abs=1e-4)
    assert insp.spin_3.value() == pytest.approx(124.625, abs=1e-4)

    # Edit via Inspector spinboxes and commit -> goes through QUndoStack
    insp.spin_0.setValue(20.125)
    insp.spin_2.setValue(220.625)
    insp.apply_btn.click()

    updated = rec.get_annotation(ann.id).geometry.bounding_box()
    assert updated.xmin == pytest.approx(20.125, abs=1e-4)
    assert updated.xmax == pytest.approx(220.625, abs=1e-4)
    assert window.scene.get_item(ann.id).geometry_model() == updated

    # Switch Inspector to Center (cx, cy, w, h) mode and edit center
    insp.set_mode("cxcywh")
    assert insp.mode == "cxcywh"
    insp.spin_0.setValue(100.0)
    insp.spin_1.setValue(100.0)
    insp.spin_2.setValue(50.0)
    insp.spin_3.setValue(40.0)
    insp.apply_btn.click()

    centered = rec.get_annotation(ann.id).geometry.bounding_box()
    assert centered == BBox2D(75.0, 80.0, 125.0, 120.0)

    # Undo reverts center edit back to previous xyxy edit
    window.undo_stack.undo()
    assert rec.get_annotation(ann.id).geometry.bounding_box() == updated

    # Change class via Inspector combo -> undoable
    insp.class_combo.setCurrentIndex(1)
    assert rec.get_annotation(ann.id).class_id == cls_1.id
    window.undo_stack.undo()
    assert rec.get_annotation(ann.id).class_id == cls_0.id


def test_inspector_blur_without_edit_preserves_full_float64(qtbot, sample_image_dir: Path) -> None:
    """Focusing & leaving an Inspector spinbox without editing must NOT truncate float64 coords."""
    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(sample_image_dir)

    rec = window.workspace.current_record
    assert rec is not None
    cls_0 = window.workspace.dataset.classes.all_classes()[0]
    high_prec = BBox2D(12.3754321, 24.6259876, 112.1112223, 224.9998887)
    ann = BBoxAnnotation(class_id=cls_0.id, geometry=high_prec)
    window.undo_stack.push(AddAnnotationCommand(rec, ann, window._sync_all))

    # Simulate editingFinished without modifying value
    window.inspector_panel.spin_0.editingFinished.emit()
    assert rec.get_annotation(ann.id).geometry.bounding_box() == high_prec


def test_inspector_keypoint_subpixel_edit_and_undo(qtbot, sample_image_dir: Path) -> None:
    window = MainWindow(settings=AppSettings(auto_save=False), persist_settings=False)
    qtbot.addWidget(window)
    window.show()
    window.open_image_folder(sample_image_dir)

    rec = window.workspace.current_record
    assert rec is not None
    cls_0 = window.workspace.dataset.classes.all_classes()[0]
    kpts = [
        Keypoint2D(10.0, 20.0, KPT_VISIBLE, name="top_left"),
        Keypoint2D(210.0, 20.0, KPT_VISIBLE, name="top_right"),
        Keypoint2D(210.0, 120.0, KPT_VISIBLE, name="bottom_right"),
        Keypoint2D(10.0, 120.0, KPT_VISIBLE, name="bottom_left"),
    ]
    ann = BBoxAnnotation(
        class_id=cls_0.id,
        geometry=BBox2D(10.0, 20.0, 210.0, 120.0),
        keypoints=kpts,
    )
    window.undo_stack.push(AddAnnotationCommand(rec, ann, window._sync_all))

    insp = window.inspector_panel
    assert insp.kpt_group.isVisible()
    assert insp.kp_list.count() == 4

    # Select keypoint #2 (index 1) and edit sub-pixel coordinates + visibility
    insp.kp_list.setCurrentRow(1)
    insp.kp_x_spin.setValue(215.375)
    insp.kp_y_spin.setValue(25.625)
    insp.kp_apply_btn.click()

    updated_kp = rec.get_annotation(ann.id).keypoints[1]
    assert updated_kp.x == pytest.approx(215.375, abs=1e-4)
    assert updated_kp.y == pytest.approx(25.625, abs=1e-4)

    # Toggle visibility to Occluded via Inspector combo -> Undo restores
    occ_idx = insp.kp_vis_combo.findData(KPT_OCCLUDED)
    insp.kp_vis_combo.setCurrentIndex(occ_idx)
    assert rec.get_annotation(ann.id).keypoints[1].visibility == KPT_OCCLUDED

    window.undo_stack.undo()
    assert rec.get_annotation(ann.id).keypoints[1].visibility == KPT_VISIBLE
    window.undo_stack.undo()
    assert rec.get_annotation(ann.id).keypoints[1].x == pytest.approx(210.0, abs=1e-4)
