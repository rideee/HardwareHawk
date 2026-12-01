"""Application bootstrap: logging, Qt setup, theme, language."""

from __future__ import annotations

import logging
import os
import sys

# QtWebEngine must be imported before the QApplication instance is created.
from PySide6 import QtWebEngineWidgets  # noqa: F401
from PySide6.QtCore import Qt
from PySide6.QtGui import QColor, QFont, QPalette
from PySide6.QtWidgets import QApplication

from . import APP_NAME, __version__, i18n
from .paths import user_data_dir
from .settings import AppSettings
from .ui import theme


def _setup_logging() -> None:
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(user_data_dir() / "hardwarehawk.log", encoding="utf-8", mode="w")],
    )


def _dark_palette() -> QPalette:
    palette = QPalette()
    roles = {
        QPalette.ColorRole.Window: theme.BG,
        QPalette.ColorRole.WindowText: theme.TEXT,
        QPalette.ColorRole.Base: theme.SURFACE,
        QPalette.ColorRole.AlternateBase: theme.SURFACE_2,
        QPalette.ColorRole.Text: theme.TEXT,
        QPalette.ColorRole.Button: theme.SURFACE_3,
        QPalette.ColorRole.ButtonText: theme.TEXT,
        QPalette.ColorRole.Highlight: theme.ACCENT_DIM,
        QPalette.ColorRole.HighlightedText: "#031A14",
        QPalette.ColorRole.ToolTipBase: theme.SURFACE_3,
        QPalette.ColorRole.ToolTipText: theme.TEXT,
        QPalette.ColorRole.PlaceholderText: theme.FAINT,
        QPalette.ColorRole.Link: theme.ACCENT,
    }
    for role, color in roles.items():
        palette.setColor(role, QColor(color))
    return palette


def run() -> int:
    _setup_logging()
    logging.getLogger(__name__).info("%s %s starting", APP_NAME, __version__)

    # Tell Windows this is its own app (taskbar icon grouping instead of python.exe).
    try:
        import ctypes

        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"HardwareHawk.App.{__version__}")
    except (OSError, AttributeError):
        pass

    # Interface scale chosen in Settings; Qt multiplies it with the Windows display scaling.
    settings = AppSettings()
    scale = settings.ui_scale
    if scale != 100 and "QT_SCALE_FACTOR" not in os.environ:
        os.environ["QT_SCALE_FACTOR"] = f"{scale / 100:.2f}"

    QApplication.setHighDpiScaleFactorRoundingPolicy(Qt.HighDpiScaleFactorRoundingPolicy.PassThrough)
    app = QApplication(sys.argv)
    app.setApplicationName(APP_NAME)
    app.setApplicationVersion(__version__)
    app.setOrganizationName(APP_NAME)
    app.setStyle("Fusion")
    app.setPalette(_dark_palette())
    font = QFont("Segoe UI Variable Text")
    font.setPointSizeF(9.5)
    app.setFont(font)
    app.setStyleSheet(theme.STYLE_SHEET)

    i18n.set_language(settings.language)

    from .ui.main_window import MainWindow  # imported late so the theme is active first

    window = MainWindow(settings)
    window.show()
    return app.exec()
