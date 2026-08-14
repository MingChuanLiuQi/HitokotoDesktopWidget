# -*- coding: utf-8 -*-
"""Start-with-Windows control backed by the HKCU Run registry key."""
from __future__ import annotations

import logging
import os
from pathlib import Path
import sys
from typing import Any

LOGGER = logging.getLogger(__name__)
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
RUN_VALUE = "HitokotoDesktopWidget"


def launch_command() -> str:
    """Return the quoted path used in the registry value."""
    if getattr(sys, "frozen", False):
        exe = sys.executable
    else:
        exe = sys.executable
        return f'"{exe}" "{Path(__file__).resolve().parent.parent / "run_widget.py"}"'
    return f'"{exe}"'


def _open_run_key(read_only: bool = True) -> Any:
    import winreg
    access = winreg.KEY_READ if read_only else (winreg.KEY_READ | winreg.KEY_WRITE)
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, access)


def autostart_enabled() -> bool:
    """Return True when the registry run key exists and matches our command."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        with _open_run_key(read_only=True) as key:
            value, _kind = winreg.QueryValueEx(key, RUN_VALUE)
            return isinstance(value, str) and value == launch_command()
    except OSError:
        return False


def set_autostart(enabled: bool) -> bool:
    """Enable or disable start-with-Windows; return the current state."""
    if sys.platform != "win32":
        return False
    try:
        import winreg
        if enabled:
            with _open_run_key(read_only=False) as key:
                winreg.SetValueEx(key, RUN_VALUE, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                with _open_run_key(read_only=False) as key:
                    winreg.DeleteValue(key, RUN_VALUE)
            except FileNotFoundError:
                pass
        return autostart_enabled() == enabled
    except OSError as exc:
        LOGGER.warning("Failed to update autostart registry entry: %s", exc)
        return False
