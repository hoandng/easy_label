"""Application configuration and shortcuts."""

from __future__ import annotations

from src.config.settings import (
    AppSettings,
    InspectorMode,
    ThemeName,
    default_config_path,
)
from src.config.shortcuts import DEFAULT_SHORTCUTS, ShortcutMap

__all__ = [
    "AppSettings",
    "DEFAULT_SHORTCUTS",
    "InspectorMode",
    "ShortcutMap",
    "ThemeName",
    "default_config_path",
]
