# -*- coding: utf-8 -*-
"""Windows wallpaper analysis utility for intelligent text color matching."""
from __future__ import annotations

import os
import winreg
from typing import Tuple

from PySide6.QtGui import QColor, QImage


def get_wallpaper_path() -> str:
    """Retrieve current Windows wallpaper image path from registry."""
    try:
        key = winreg.OpenKey(winreg.HKEY_CURRENT_USER, r"Control Panel\Desktop")
        val, _ = winreg.QueryValueEx(key, "Wallpaper")
        winreg.CloseKey(key)
        if val and os.path.exists(val):
            return val
    except Exception:
        pass
    return ""


def detect_wallpaper_luminance(sample_bottom_area: bool = True) -> float:
    """Calculate the average perceptual luminance (0-255) of the desktop wallpaper."""
    path = get_wallpaper_path()
    if not path or not os.path.exists(path):
        return 50.0  # Default to dark assumption

    img = QImage(path)
    if img.isNull() or img.width() <= 0 or img.height() <= 0:
        return 50.0

    w = img.width()
    h = img.height()

    y_start = int(h * 0.65) if sample_bottom_area else 0
    y_end = h
    x_start = int(w * 0.15) if sample_bottom_area else 0
    x_end = int(w * 0.85) if sample_bottom_area else w

    step_x = max(1, w // 40)
    step_y = max(1, h // 40)

    total_lum = 0.0
    count = 0

    for y in range(y_start, y_end, step_y):
        for x in range(x_start, x_end, step_x):
            c = QColor(img.pixel(x, y))
            lum = 0.299 * c.red() + 0.587 * c.green() + 0.114 * c.blue()
            total_lum += lum
            count += 1

    return total_lum / max(1, count)


def suggest_palette_for_wallpaper() -> Tuple[str, str, str]:
    """Return recommended (theme_name, text_color, attr_color) based on desktop wallpaper."""
    lum = detect_wallpaper_luminance(sample_bottom_area=True)
    if lum > 140:
        # Bright / light wallpaper -> suggest dark text
        return ("settings.preset_dark", "#1F2937", "#4B5563")
    elif lum > 100:
        # Medium / warm wallpaper -> suggest gold
        return ("settings.preset_gold", "#FFE082", "#FFEBB2")
    else:
        # Dark wallpaper -> suggest pure white
        return ("settings.preset_white", "#FFFFFF", "#DCDCE6")
