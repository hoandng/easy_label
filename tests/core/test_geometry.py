"""Tests for float64 BBox2D geometry invariants, clamping, sub-pixel precision, and snap-to-pixel."""

from __future__ import annotations

import math

import pytest

from src.core.geometry import BBox2D, clamp_coord, snap_coord
from src.core.validation import clamp_and_validate_bbox, validate_bbox


def test_full_image_box_no_off_by_one() -> None:
    """Full-image box must cover [0.0, 0.0, W, H] exactly (never [1, 1, W, H] or [0, 0, W-1, H-1])."""
    w, h = 1920, 1080
    box = BBox2D(0.0, 0.0, float(w), float(h))
    assert box.width == 1920.0
    assert box.height == 1080.0
    assert box.cx == 960.0
    assert box.cy == 540.0
    assert box.to_yolo(w, h) == (0.5, 0.5, 1.0, 1.0)

    restored = BBox2D.from_yolo(0.5, 0.5, 1.0, 1.0, w, h)
    assert restored == box


def test_subpixel_precision_zero_rounding() -> None:
    """Sub-pixel coordinates must survive all conversions and translations without rounding."""
    box = BBox2D(12.375, 45.625, 112.875, 245.125)
    assert box.width == pytest.approx(100.5, abs=1e-12)
    assert box.height == pytest.approx(199.5, abs=1e-12)
    assert box.cx == pytest.approx(62.625, abs=1e-12)
    assert box.cy == pytest.approx(145.375, abs=1e-12)

    from_xywh = BBox2D.from_xywh(*box.to_xywh())
    from_cxcywh = BBox2D.from_cxcywh(*box.to_cxcywh())
    from_yolo = BBox2D.from_yolo(*box.to_yolo(640, 480), 640, 480)

    for candidate in (from_xywh, from_cxcywh, from_yolo):
        assert candidate.xmin == pytest.approx(box.xmin, abs=1e-11)
        assert candidate.ymin == pytest.approx(box.ymin, abs=1e-11)
        assert candidate.xmax == pytest.approx(box.xmax, abs=1e-11)
        assert candidate.ymax == pytest.approx(box.ymax, abs=1e-11)

    shifted = box.translated(0.125, -0.25)
    assert shifted == BBox2D(12.5, 45.375, 113.0, 244.875)


def test_clamping_and_translated_clamped() -> None:
    box = BBox2D(-10.5, -5.25, 650.75, 490.5)
    clamped = box.clamp(640.0, 480.0)
    assert clamped == BBox2D(0.0, 0.0, 640.0, 480.0)

    small = BBox2D(10.5, 20.5, 50.5, 60.5)
    moved = small.translated_clamped(-100.0, 500.0, 640.0, 480.0)
    # Width & height preserved exactly even when pushed against borders
    assert moved.xmin == 0.0
    assert moved.xmax == pytest.approx(40.0, abs=1e-12)
    assert moved.ymax == 480.0
    assert moved.ymin == pytest.approx(440.0, abs=1e-12)


def test_snap_to_pixel_is_strictly_opt_in() -> None:
    box = BBox2D(12.375, 24.625, 99.875, 150.125)
    assert snap_coord(12.375, enabled=False) == 12.375
    assert snap_coord(12.375, enabled=True) == 12.0
    assert clamp_coord(-3.5, 100.0) == 0.0
    assert clamp_coord(105.5, 100.0) == 100.0

    snapped = box.snap_to_pixel()
    assert snapped == BBox2D(12.0, 25.0, 100.0, 150.0)


def test_validation_rejects_degenerate_and_non_finite() -> None:
    zero_area = BBox2D(10.0, 10.0, 10.0, 50.0)
    assert not zero_area.is_valid()
    assert clamp_and_validate_bbox(zero_area, 100.0, 100.0) is None

    inverted = BBox2D(50.0, 50.0, 10.0, 10.0)
    assert not inverted.is_valid()
    assert any(i.code == "inverted_or_zero_area" for i in validate_bbox(inverted, 100.0, 100.0))

    nan_box = BBox2D(math.nan, 0.0, 10.0, 10.0)
    assert not nan_box.is_valid()
    assert clamp_and_validate_bbox(nan_box, 100.0, 100.0) is None

    oob_outside = BBox2D(150.0, 150.0, 200.0, 200.0)
    assert clamp_and_validate_bbox(oob_outside, 100.0, 100.0) is None


def test_iou_calculation() -> None:
    a = BBox2D(0.0, 0.0, 10.0, 10.0)
    b = BBox2D(5.0, 0.0, 15.0, 10.0)
    # Intersection = 50, Union = 100 + 100 - 50 = 150 -> IoU = 1/3
    assert a.iou(b) == pytest.approx(1.0 / 3.0, abs=1e-12)
    assert a.iou(BBox2D(20.0, 20.0, 30.0, 30.0)) == 0.0
