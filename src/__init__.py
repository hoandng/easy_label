"""Easy Label — High-precision desktop image annotation tool in PyQt6."""

from __future__ import annotations

__version__ = "0.1.0"


def main() -> int:
    """Launch the Easy Label desktop application."""
    from src.app import run_app

    return run_app()
