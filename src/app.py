"""Application bootstrap for Easy Label."""

from __future__ import annotations

import sys
from pathlib import Path

from PyQt6.QtWidgets import QApplication

from src.config.settings import AppSettings
from src.ui.main_window import MainWindow
from src.ui.themes import apply_theme


def create_application(argv: list[str] | None = None) -> QApplication:
    """Create or return the active QApplication configured for Easy Label."""
    existing = QApplication.instance()
    if isinstance(existing, QApplication):
        return existing
    app = QApplication(argv if argv is not None else sys.argv)
    app.setApplicationName("Easy Label")
    app.setOrganizationName("EasyLabel")
    return app


def run_app(argv: list[str] | None = None) -> int:
    """Launch the Easy Label desktop GUI."""
    args = list(argv) if argv is not None else sys.argv[1:]
    app = create_application([sys.argv[0], *args])
    settings = AppSettings.load()
    apply_theme(app, settings.theme)

    window = MainWindow(settings=settings)
    window.show()

    # Optional CLI positional argument: image folder to open immediately.
    if args:
        candidate = Path(args[0])
        if candidate.is_dir():
            window.open_image_folder(candidate)

    return app.exec()
