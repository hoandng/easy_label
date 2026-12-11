"""Pure-Python geometry primitives in original image pixel float64 space.

Coordinate convention:
- Continuous extent `[0.0, W] x [0.0, H]` where pixel `(i, j)` covers `[i, i + 1] x [j, j + 1]`.
- A full-image bounding box is `(0.0, 0.0, float(W), float(H))`.
- Zero intermediate integer rounding is performed by geometry operations.
"""

from __future__ import annotations

import math
from abc import ABC, abstractmethod
from dataclasses import dataclass


class Geometry(ABC):
    """Abstract base class for extensible annotation geometries (BBox2D, future OBB/Polygon)."""

    @property
    @abstractmethod
    def geometry_type(self) -> str:
        """Short identifier for this geometry type."""

    @abstractmethod
    def bounding_box(self) -> BBox2D:
        """Return the axis-aligned bounding envelope of this geometry."""

    @abstractmethod
    def clamp(self, image_width: float, image_height: float) -> Geometry:
        """Return a copy clamped to `[0.0, image_width] x [0.0, image_height]`."""

    @abstractmethod
    def translated(self, dx: float, dy: float) -> Geometry:
        """Return a copy shifted by `(dx, dy)` in image-space float64."""

    @abstractmethod
    def snap_to_pixel(self) -> Geometry:
        """Return a copy with coordinates rounded to integer pixel edges."""

    @abstractmethod
    def is_valid(self, min_size: float = 0.0) -> bool:
        """Return True if the geometry is finite and non-degenerate."""


@dataclass(frozen=True, slots=True)
class BBox2D(Geometry):
    """2D Axis-Aligned Bounding Box in original image pixel coordinates (`float64`)."""

    xmin: float
    ymin: float
    xmax: float
    ymax: float

    def __post_init__(self) -> None:
        # Ensure pure Python float (IEEE 754 float64) without rounding.
        object.__setattr__(self, "xmin", float(self.xmin))
        object.__setattr__(self, "ymin", float(self.ymin))
        object.__setattr__(self, "xmax", float(self.xmax))
        object.__setattr__(self, "ymax", float(self.ymax))

    @property
    def geometry_type(self) -> str:
        return "bbox2d"

    @property
    def width(self) -> float:
        return self.xmax - self.xmin

    @property
    def height(self) -> float:
        return self.ymax - self.ymin

    @property
    def cx(self) -> float:
        return (self.xmin + self.xmax) * 0.5

    @property
    def cy(self) -> float:
        return (self.ymin + self.ymax) * 0.5

    @property
    def center(self) -> tuple[float, float]:
        return (self.cx, self.cy)

    @property
    def area(self) -> float:
        w = self.width
        h = self.height
        if w <= 0.0 or h <= 0.0:
            return 0.0
        return w * h

    @classmethod
    def from_points(cls, x1: float, y1: float, x2: float, y2: float) -> BBox2D:
        """Create a normalized BBox2D from any two opposite corner points."""
        fx1, fy1, fx2, fy2 = float(x1), float(y1), float(x2), float(y2)
        return cls(
            xmin=min(fx1, fx2),
            ymin=min(fy1, fy2),
            xmax=max(fx1, fx2),
            ymax=max(fy1, fy2),
        )

    @classmethod
    def from_xyxy(cls, xmin: float, ymin: float, xmax: float, ymax: float) -> BBox2D:
        """Create a BBox2D from `(xmin, ymin, xmax, ymax)` without altering order."""
        return cls(float(xmin), float(ymin), float(xmax), float(ymax))

    @classmethod
    def from_xywh(cls, x: float, y: float, width: float, height: float) -> BBox2D:
        """Create a BBox2D from top-left `(x, y, width, height)` (COCO convention)."""
        fx, fy, fw, fh = float(x), float(y), float(width), float(height)
        return cls(xmin=fx, ymin=fy, xmax=fx + fw, ymax=fy + fh)

    @classmethod
    def from_cxcywh(cls, cx: float, cy: float, width: float, height: float) -> BBox2D:
        """Create a BBox2D from center `(cx, cy, width, height)`."""
        fcx, fcy, fw, fh = float(cx), float(cy), float(width), float(height)
        half_w = fw * 0.5
        half_h = fh * 0.5
        return cls(
            xmin=fcx - half_w,
            ymin=fcy - half_h,
            xmax=fcx + half_w,
            ymax=fcy + half_h,
        )

    @classmethod
    def from_yolo(
        cls,
        cx_norm: float,
        cy_norm: float,
        w_norm: float,
        h_norm: float,
        image_width: float,
        image_height: float,
    ) -> BBox2D:
        """Create a BBox2D from normalized YOLO `(cx, cy, w, h)` in `[0.0, 1.0]`."""
        iw = float(image_width)
        ih = float(image_height)
        if iw <= 0.0 or ih <= 0.0:
            raise ValueError(f"Image dimensions must be positive, got ({iw}, {ih})")
        cx = float(cx_norm) * iw
        cy = float(cy_norm) * ih
        w = float(w_norm) * iw
        h = float(h_norm) * ih
        return cls.from_cxcywh(cx, cy, w, h)

    def to_xyxy(self) -> tuple[float, float, float, float]:
        return (self.xmin, self.ymin, self.xmax, self.ymax)

    def to_xywh(self) -> tuple[float, float, float, float]:
        return (self.xmin, self.ymin, self.width, self.height)

    def to_cxcywh(self) -> tuple[float, float, float, float]:
        return (self.cx, self.cy, self.width, self.height)

    def to_yolo(
        self,
        image_width: float,
        image_height: float,
    ) -> tuple[float, float, float, float]:
        """Convert to normalized YOLO `(cx, cy, w, h)` in `[0.0, 1.0]` with full float64 precision."""
        iw = float(image_width)
        ih = float(image_height)
        if iw <= 0.0 or ih <= 0.0:
            raise ValueError(f"Image dimensions must be positive, got ({iw}, {ih})")
        return (
            self.cx / iw,
            self.cy / ih,
            self.width / iw,
            self.height / ih,
        )

    def bounding_box(self) -> BBox2D:
        return self

    def clamp(self, image_width: float, image_height: float) -> BBox2D:
        """Clamp box coordinates to `[0.0, image_width] x [0.0, image_height]`."""
        iw = float(image_width)
        ih = float(image_height)
        if iw < 0.0 or ih < 0.0:
            raise ValueError(f"Image dimensions must be non-negative, got ({iw}, {ih})")
        xmin = min(max(self.xmin, 0.0), iw)
        ymin = min(max(self.ymin, 0.0), ih)
        xmax = min(max(self.xmax, 0.0), iw)
        ymax = min(max(self.ymax, 0.0), ih)
        return BBox2D(xmin=xmin, ymin=ymin, xmax=xmax, ymax=ymax)

    def translated(self, dx: float, dy: float) -> BBox2D:
        """Return a new box shifted by `(dx, dy)` in image-space float64."""
        fdx = float(dx)
        fdy = float(dy)
        return BBox2D(
            xmin=self.xmin + fdx,
            ymin=self.ymin + fdy,
            xmax=self.xmax + fdx,
            ymax=self.ymax + fdy,
        )

    def translated_clamped(
        self,
        dx: float,
        dy: float,
        image_width: float,
        image_height: float,
    ) -> BBox2D:
        """Translate while preserving box width/height and keeping it inside image bounds."""
        iw = float(image_width)
        ih = float(image_height)
        w = self.width
        h = self.height
        new_xmin = self.xmin + float(dx)
        new_ymin = self.ymin + float(dy)
        if w <= iw:
            new_xmin = min(max(new_xmin, 0.0), iw - w)
        else:
            new_xmin = 0.0
        if h <= ih:
            new_ymin = min(max(new_ymin, 0.0), ih - h)
        else:
            new_ymin = 0.0
        return BBox2D(
            xmin=new_xmin,
            ymin=new_ymin,
            xmax=min(new_xmin + w, iw),
            ymax=min(new_ymin + h, ih),
        )

    def snap_to_pixel(self) -> BBox2D:
        """Round coordinates to integer pixel edges (strictly opt-in interactive helper)."""
        return BBox2D(
            xmin=float(round(self.xmin)),
            ymin=float(round(self.ymin)),
            xmax=float(round(self.xmax)),
            ymax=float(round(self.ymax)),
        )

    def contains_point(self, x: float, y: float) -> bool:
        fx, fy = float(x), float(y)
        return self.xmin <= fx <= self.xmax and self.ymin <= fy <= self.ymax

    def iou(self, other: BBox2D) -> float:
        """Compute Intersection over Union with another BBox2D."""
        inter_xmin = max(self.xmin, other.xmin)
        inter_ymin = max(self.ymin, other.ymin)
        inter_xmax = min(self.xmax, other.xmax)
        inter_ymax = min(self.ymax, other.ymax)
        inter_w = max(0.0, inter_xmax - inter_xmin)
        inter_h = max(0.0, inter_ymax - inter_ymin)
        inter_area = inter_w * inter_h
        if inter_area <= 0.0:
            return 0.0
        union_area = self.area + other.area - inter_area
        if union_area <= 0.0:
            return 0.0
        return inter_area / union_area

    def is_valid(self, min_size: float = 0.0) -> bool:
        """Return True iff all coordinates are finite and width/height exceed `min_size`."""
        coords = (self.xmin, self.ymin, self.xmax, self.ymax)
        if not all(math.isfinite(c) for c in coords):
            return False
        return (
            self.xmax > self.xmin
            and self.ymax > self.ymin
            and self.width > min_size
            and self.height > min_size
        )


def snap_coord(value: float, enabled: bool) -> float:
    """Optionally snap a single image-space coordinate to an integer pixel edge."""
    fval = float(value)
    return float(round(fval)) if enabled else fval


def clamp_coord(value: float, maximum: float) -> float:
    """Clamp a single coordinate to `[0.0, maximum]`."""
    return min(max(float(value), 0.0), float(maximum))
