"""Class registry for managing label classes, colors, visibility, and hotkeys (1-9)."""

from __future__ import annotations

from dataclasses import dataclass, replace
from typing import Iterator

# High-contrast, colorblind-friendly categorical palette for dark & light themes.
DEFAULT_COLOR_PALETTE: tuple[str, ...] = (
    "#FF5252",  # Coral Red
    "#40C4FF",  # Sky Blue
    "#69F0AE",  # Mint Green
    "#FFD740",  # Amber Gold
    "#E040FB",  # Vivid Purple
    "#FF6E40",  # Deep Orange
    "#18FFFF",  # Cyan
    "#B2FF59",  # Lime
    "#FF4081",  # Pink
    "#7C4DFF",  # Indigo Accent
    "#64FFDA",  # Teal Accent
    "#FFFF00",  # Bright Yellow
    "#448AFF",  # Royal Blue
    "#FFAB40",  # Warm Orange
    "#EEFF41",  # Chartreuse
    "#EA80FC",  # Soft Lavender
)


@dataclass
class LabelClass:
    """Definition of a single annotation class."""

    id: int
    name: str
    color: str = DEFAULT_COLOR_PALETTE[0]
    visible: bool = True

    def clone(self) -> LabelClass:
        return replace(self)


class ClassRegistry:
    """Ordered registry of `LabelClass` entries with ID, name, color, and 1-9 hotkey lookup."""

    def __init__(self, classes: list[LabelClass] | None = None) -> None:
        self._classes: list[LabelClass] = []
        self._by_id: dict[int, LabelClass] = {}
        self._by_name: dict[str, LabelClass] = {}
        if classes:
            for cls_item in classes:
                self.add(
                    name=cls_item.name,
                    class_id=cls_item.id,
                    color=cls_item.color,
                    visible=cls_item.visible,
                )

    def __len__(self) -> int:
        return len(self._classes)

    def __iter__(self) -> Iterator[LabelClass]:
        return iter(self._classes)

    def __bool__(self) -> bool:
        return bool(self._classes)

    def _next_id(self) -> int:
        if not self._by_id:
            return 0
        return max(self._by_id.keys()) + 1

    def _next_color(self) -> str:
        idx = len(self._classes) % len(DEFAULT_COLOR_PALETTE)
        return DEFAULT_COLOR_PALETTE[idx]

    def add(
        self,
        name: str,
        *,
        class_id: int | None = None,
        color: str | None = None,
        visible: bool = True,
    ) -> LabelClass:
        """Add a new class. Raises ValueError if name or ID is empty/duplicated."""
        clean_name = name.strip()
        if not clean_name:
            raise ValueError("Class name cannot be empty")
        if clean_name in self._by_name:
            raise ValueError(f"Class '{clean_name}' already exists")

        resolved_id = self._next_id() if class_id is None else int(class_id)
        if resolved_id < 0:
            raise ValueError(f"Class ID must be non-negative, got {resolved_id}")
        if resolved_id in self._by_id:
            raise ValueError(f"Class ID {resolved_id} already exists")

        resolved_color = color if color else self._next_color()
        label_class = LabelClass(
            id=resolved_id,
            name=clean_name,
            color=resolved_color,
            visible=visible,
        )
        self._classes.append(label_class)
        self._by_id[resolved_id] = label_class
        self._by_name[clean_name] = label_class
        return label_class

    def get_by_id(self, class_id: int) -> LabelClass | None:
        return self._by_id.get(int(class_id))

    def get_by_name(self, name: str) -> LabelClass | None:
        return self._by_name.get(name.strip())

    def get_or_create(self, name: str, *, class_id: int | None = None) -> LabelClass:
        """Return existing class matching `name` (or `class_id` if given), or create it."""
        clean_name = name.strip()
        existing = self._by_name.get(clean_name)
        if existing is not None:
            return existing
        if class_id is not None and int(class_id) in self._by_id:
            # ID collision with a different name — allocate a fresh ID.
            class_id = None
        return self.add(clean_name, class_id=class_id)

    def ensure_id(self, class_id: int, fallback_prefix: str = "class") -> LabelClass:
        """Return class with `class_id`, creating a placeholder name if missing."""
        cid = int(class_id)
        existing = self._by_id.get(cid)
        if existing is not None:
            return existing
        candidate = f"{fallback_prefix}_{cid}"
        suffix = 1
        while candidate in self._by_name:
            candidate = f"{fallback_prefix}_{cid}_{suffix}"
            suffix += 1
        return self.add(candidate, class_id=cid)

    def rename(self, class_id: int, new_name: str) -> LabelClass:
        """Rename an existing class in-place."""
        clean_name = new_name.strip()
        if not clean_name:
            raise ValueError("Class name cannot be empty")
        cls_item = self._by_id.get(int(class_id))
        if cls_item is None:
            raise KeyError(f"Unknown class ID: {class_id}")
        if clean_name == cls_item.name:
            return cls_item
        if clean_name in self._by_name:
            raise ValueError(f"Class '{clean_name}' already exists")
        del self._by_name[cls_item.name]
        cls_item.name = clean_name
        self._by_name[clean_name] = cls_item
        return cls_item

    def set_color(self, class_id: int, color: str) -> LabelClass:
        cls_item = self._by_id.get(int(class_id))
        if cls_item is None:
            raise KeyError(f"Unknown class ID: {class_id}")
        cls_item.color = color
        return cls_item

    def set_visible(self, class_id: int, visible: bool) -> LabelClass:
        cls_item = self._by_id.get(int(class_id))
        if cls_item is None:
            raise KeyError(f"Unknown class ID: {class_id}")
        cls_item.visible = bool(visible)
        return cls_item

    def remove(self, class_id: int) -> LabelClass | None:
        cls_item = self._by_id.pop(int(class_id), None)
        if cls_item is None:
            return None
        self._by_name.pop(cls_item.name, None)
        self._classes = [c for c in self._classes if c.id != cls_item.id]
        return cls_item

    def hotkey_class(self, number: int) -> LabelClass | None:
        """Return class bound to 1-based quick-select hotkey (1..9)."""
        if 1 <= number <= len(self._classes):
            return self._classes[number - 1]
        return None

    def index_of(self, class_id: int) -> int | None:
        """Return 0-based position of `class_id` in registry order."""
        for idx, cls_item in enumerate(self._classes):
            if cls_item.id == int(class_id):
                return idx
        return None

    def names(self) -> list[str]:
        return [c.name for c in self._classes]

    def all_classes(self) -> list[LabelClass]:
        return list(self._classes)

    def clear(self) -> None:
        self._classes.clear()
        self._by_id.clear()
        self._by_name.clear()

    def clone(self) -> ClassRegistry:
        return ClassRegistry([c.clone() for c in self._classes])
