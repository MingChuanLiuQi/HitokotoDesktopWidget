# -*- coding: utf-8 -*-
"""Small helpers for the application icon and bundled assets.

The UI deliberately uses the native Windows look: no custom stylesheet, no
palette overrides, no accent buttons.  Native Qt widgets follow the system
theme (light or dark) automatically and keep the classic Win32 appearance the
dialog layout was designed around.
"""
from __future__ import annotations

import sys
from pathlib import Path
from PySide6.QtGui import QIcon


def asset_path(name: str) -> Path:
    """Resolve a bundled asset in source and PyInstaller builds."""
    if getattr(sys, "frozen", False):
        base = Path(getattr(sys, "_MEIPASS", Path(sys.executable).parent))
    else:
        base = Path(__file__).resolve().parent.parent
    return base / "assets" / name


_CACHED_ICON: QIcon | None = None


def app_icon() -> QIcon:
    """The application icon (cached singleton used for tray and windows)."""
    global _CACHED_ICON
    if _CACHED_ICON is None or _CACHED_ICON.isNull():
        icon = QIcon(str(asset_path("app.ico")))
        if icon.isNull():
            icon = QIcon.fromTheme("dialog-information")
        _CACHED_ICON = icon
    return _CACHED_ICON
