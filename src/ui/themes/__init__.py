"""Theme loader and SVG icon helper for Dark and Light modes."""

from __future__ import annotations

from pathlib import Path

from PyQt6.QtCore import QByteArray, Qt
from PyQt6.QtGui import QIcon, QPainter, QPixmap
from PyQt6.QtWidgets import QApplication

try:
    from PyQt6.QtSvg import QSvgRenderer
except ImportError:  # pragma: no cover
    QSvgRenderer = None  # type: ignore[assignment]

THEMES_DIR = Path(__file__).resolve().parent
ICONS_DIR = THEMES_DIR.parent.parent / "assets" / "icons"

CANVAS_BACKGROUNDS: dict[str, str] = {
    "dark": "#14161A",
    "light": "#E5E9F0",
}


def load_theme_qss(theme_name: str) -> str:
    """Return the QSS stylesheet text for `'dark'` or `'light'`."""
    filename = "light.qss" if theme_name.lower() == "light" else "dark.qss"
    qss_path = THEMES_DIR / filename
    return qss_path.read_text(encoding="utf-8") if qss_path.is_file() else ""


def apply_theme(app: QApplication, theme_name: str) -> None:
    """Apply Dark or Light QSS theme to the active QApplication."""
    app.setStyleSheet(load_theme_qss(theme_name))


def load_svg_icon(name: str, *, theme_name: str = "dark", size: int = 20) -> QIcon:
    """Render an SVG icon from `assets/icons/` tinted cleanly for the active theme."""
    svg_path = ICONS_DIR / f"{name}.svg"
    if not svg_path.is_file():
        return QIcon()
    if QSvgRenderer is None:
        return QIcon(str(svg_path))
    stroke_color = "#E6EDF3" if theme_name.lower() != "light" else "#1E293B"
    svg_text = svg_path.read_text(encoding="utf-8").replace("currentColor", stroke_color)
    renderer = QSvgRenderer(QByteArray(svg_text.encode("utf-8")))
    pixmap = QPixmap(size, size)
    pixmap.fill(Qt.GlobalColor.transparent)
    painter = QPainter(pixmap)
    renderer.render(painter)
    painter.end()
    return QIcon(pixmap)
