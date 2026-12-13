"""Tests for core models, ClassRegistry, validation, and strict layer isolation."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from src.core import (
    BBox2D,
    BBoxAnnotation,
    ClassRegistry,
    ImageRecord,
    validate_image_record,
)


def test_class_registry_crud_and_hotkeys() -> None:
    reg = ClassRegistry()
    c0 = reg.add("person")
    c1 = reg.add("car")
    assert c0.id == 0
    assert c1.id == 1
    assert reg.hotkey_class(1) == c0
    assert reg.hotkey_class(2) == c1
    assert reg.hotkey_class(9) is None

    with pytest.raises(ValueError):
        reg.add("person")

    reg.rename(c1.id, "vehicle")
    assert reg.get_by_name("vehicle") == c1
    assert reg.get_by_name("car") is None

    reg.set_color(c0.id, "#123456")
    reg.set_visible(c0.id, False)
    assert reg.get_by_id(c0.id).color == "#123456"
    assert reg.get_by_id(c0.id).visible is False

    removed = reg.remove(c0.id)
    assert removed == c0
    assert len(reg) == 1
    assert reg.hotkey_class(1) == c1


def test_image_record_operations_and_validation() -> None:
    reg = ClassRegistry()
    cls = reg.add("apple")

    rec = ImageRecord(image_path=Path("sample.png"), width=100, height=100)
    ann = BBoxAnnotation(class_id=cls.id, geometry=BBox2D(10.0, 20.0, 50.0, 80.0))
    rec.add_annotation(ann)
    assert rec.has_annotations
    assert rec.get_annotation(ann.id) is ann
    assert validate_image_record(rec, reg) == []

    # Unknown class should raise validation error
    bad_ann = BBoxAnnotation(class_id=999, geometry=BBox2D(1.0, 1.0, 5.0, 5.0))
    rec.add_annotation(bad_ann)
    issues = validate_image_record(rec, reg)
    assert any(i.code == "unknown_class" for i in issues)

    removed = rec.remove_annotation(bad_ann.id)
    assert removed is not None and removed[1].id == bad_ann.id


def test_pure_layer_dependency_rules() -> None:
    """Enforce AGENTS.md architectural boundary: core/ and formats/ must NEVER import PyQt6 or ui/."""
    src_root = Path(__file__).resolve().parents[2] / "src"

    core_files = list((src_root / "core").rglob("*.py"))
    assert core_files
    forbidden_for_core = ("PyQt6", "src.formats", "src.services", "src.ui")
    for py_file in core_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_for_core), f"{py_file} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_for_core), f"{py_file} imports {node.module}"

    format_files = list((src_root / "formats").rglob("*.py"))
    assert format_files
    forbidden_for_formats = ("PyQt6", "src.services", "src.ui")
    for py_file in format_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_for_formats), f"{py_file} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_for_formats), f"{py_file} imports {node.module}"

    service_files = list((src_root / "services").rglob("*.py"))
    assert service_files
    forbidden_for_services = ("PyQt6.QtWidgets", "src.ui")
    for py_file in service_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_for_services), f"{py_file} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_for_services), f"{py_file} imports {node.module}"

    config_files = list((src_root / "config").rglob("*.py"))
    assert config_files
    forbidden_for_config = ("src.ui",)
    for py_file in config_files:
        tree = ast.parse(py_file.read_text(encoding="utf-8"))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    assert not alias.name.startswith(forbidden_for_config), f"{py_file} imports {alias.name}"
            elif isinstance(node, ast.ImportFrom) and node.module:
                assert not node.module.startswith(forbidden_for_config), f"{py_file} imports {node.module}"
