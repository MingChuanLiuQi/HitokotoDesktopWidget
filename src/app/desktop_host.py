# -*- coding: utf-8 -*-
"""Windows desktop-host integration.

Explorer does not expose a supported API for inserting an arbitrary HWND
between the wallpaper and normal application windows.  The implementation
below isolates the commonly used Progman/WorkerW technique so failures can be
detected and retried without leaking Shell details into the Qt UI code.
"""
from __future__ import annotations

from dataclasses import dataclass
import ctypes
from ctypes import wintypes
from contextlib import contextmanager
import logging
import sys
from typing import Any, Callable

LOGGER = logging.getLogger(__name__)

if sys.platform != "win32":
    class _SIZE(ctypes.Structure):
        pass

    class _BLENDFUNCTION(ctypes.Structure):
        pass

    class _BITMAPINFOHEADER(ctypes.Structure):
        pass

    class _BITMAPINFO(ctypes.Structure):
        pass

    user32 = None
    kernel32 = None
    gdi32 = None
    _GetWindowLongPtr = None
    _SetWindowLongPtr = None
else:
    class _SIZE(ctypes.Structure):
        _fields_ = [("cx", wintypes.LONG), ("cy", wintypes.LONG)]

    class _BLENDFUNCTION(ctypes.Structure):
        _fields_ = [
            ("BlendOp", wintypes.BYTE),
            ("BlendFlags", wintypes.BYTE),
            ("SourceConstantAlpha", wintypes.BYTE),
            ("AlphaFormat", wintypes.BYTE),
        ]

    class _BITMAPINFOHEADER(ctypes.Structure):
        _fields_ = [
            ("biSize", wintypes.DWORD),
            ("biWidth", wintypes.LONG),
            ("biHeight", wintypes.LONG),
            ("biPlanes", wintypes.WORD),
            ("biBitCount", wintypes.WORD),
            ("biCompression", wintypes.DWORD),
            ("biSizeImage", wintypes.DWORD),
            ("biXPelsPerMeter", wintypes.LONG),
            ("biYPelsPerMeter", wintypes.LONG),
            ("biClrUsed", wintypes.DWORD),
            ("biClrImportant", wintypes.DWORD),
        ]

    class _BITMAPINFO(ctypes.Structure):
        _fields_ = [
            ("bmiHeader", _BITMAPINFOHEADER),
            ("bmiColors", wintypes.DWORD * 3),
        ]

    user32 = ctypes.WinDLL("user32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    gdi32 = ctypes.WinDLL("gdi32", use_last_error=True)

    _GetWindowLongPtr = getattr(user32, "GetWindowLongPtrW", user32.GetWindowLongW)
    _SetWindowLongPtr = getattr(user32, "SetWindowLongPtrW", user32.SetWindowLongW)
    _GetWindowLongPtr.restype = wintypes.LONG if ctypes.sizeof(ctypes.c_void_p) == 4 else ctypes.c_int64
    _GetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int]
    _SetWindowLongPtr.restype = wintypes.LONG if ctypes.sizeof(ctypes.c_void_p) == 4 else ctypes.c_int64
    _SetWindowLongPtr.argtypes = [wintypes.HWND, ctypes.c_int, _SetWindowLongPtr.restype]

GWL_STYLE = -16
GWL_EXSTYLE = -20

WS_CHILD = 0x40000000
WS_POPUP = 0x80000000
WS_VISIBLE = 0x10000000

WS_EX_TRANSPARENT = 0x00000020
WS_EX_TOOLWINDOW = 0x00000080
WS_EX_APPWINDOW = 0x00040000
WS_EX_LAYERED = 0x00080000
WS_EX_NOACTIVATE = 0x08000000
WS_EX_NOREDIRECTIONBITMAP = 0x00200000

SWP_NOSIZE = 0x0001
SWP_NOMOVE = 0x0002
SWP_NOZORDER = 0x0004
SWP_NOACTIVATE = 0x0010
SWP_SHOWWINDOW = 0x0040
SWP_FRAMECHANGED = 0x0020

HWND_TOP = 0
HWND_BOTTOM = 1

SMTO_NORMAL = 0x0000
WM_SPAWN_WORKER = 0x052C
ERROR_ALREADY_EXISTS = 183

AC_SRC_OVER = 0x00
AC_SRC_ALPHA = 0x01
ULW_ALPHA = 0x00000002
BI_RGB = 0
DIB_RGB_COLORS = 0

WNDENUMPROC = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)


@dataclass(frozen=True, slots=True)
class DesktopLayout:
    mode: str
    progman: int
    parent: int
    defview: int
    workerw: int


def enable_per_monitor_dpi_awareness() -> None:
    """Opt into PMv2 before QApplication creates any HWND."""
    if sys.platform != "win32":
        return
    try:
        user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        try:
            ctypes.windll.shcore.SetProcessDpiAwareness(2)
        except Exception:
            pass


@contextmanager
def per_monitor_dpi_context():
    """Keep native coordinate calls PMv2 even after cross-process SetParent."""
    if sys.platform != "win32":
        yield
        return
    old_ctx = None
    try:
        if hasattr(user32, "GetThreadDpiAwarenessContext") and hasattr(user32, "SetThreadDpiAwarenessContext"):
            old_ctx = user32.GetThreadDpiAwarenessContext()
            user32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))
    except Exception:
        pass
    try:
        yield
    finally:
        if old_ctx is not None:
            try:
                user32.SetThreadDpiAwarenessContext(old_ctx)
            except Exception:
                pass


def taskbar_created_message() -> int:
    if sys.platform != "win32":
        return 0
    return int(user32.RegisterWindowMessageW("TaskbarCreated") or 0)


def current_explorer_pid() -> int | None:
    if sys.platform != "win32":
        return None
    progman = int(user32.FindWindowW("Progman", None) or 0)
    if not progman:
        return None
    pid = wintypes.DWORD(0)
    user32.GetWindowThreadProcessId(progman, ctypes.byref(pid))
    return int(pid.value) if pid.value else None


def _request_workerw(progman: int) -> None:
    result = ctypes.c_ulong(0)
    user32.SendMessageTimeoutW(
        progman,
        WM_SPAWN_WORKER,
        0xD,
        1,
        SMTO_NORMAL,
        1000,
        ctypes.byref(result),
    )
    user32.SendMessageTimeoutW(
        progman,
        WM_SPAWN_WORKER,
        0xD,
        0,
        SMTO_NORMAL,
        1000,
        ctypes.byref(result),
    )


def _find_first_child(parent: int, class_name: str) -> int:
    if not parent:
        return 0
    return int(user32.FindWindowExW(parent, 0, class_name, None) or 0)


def _iter_children(parent: int, class_name: str) -> list[int]:
    results: list[int] = []
    if not parent:
        return results
    child = 0
    while True:
        child = int(user32.FindWindowExW(parent, child, class_name, None) or 0)
        if not child:
            break
        results.append(child)
    return results


def discover_desktop_layout() -> DesktopLayout | None:
    """Inspect Explorer's current desktop tree without relying on build numbers."""
    if sys.platform != "win32":
        return None

    progman = int(user32.FindWindowW("Progman", None) or 0)
    if not progman:
        return None

    _request_workerw(progman)

    progman_exstyle = int(_GetWindowLongPtr(progman, GWL_EXSTYLE) or 0)
    raised_desktop = bool(progman_exstyle & WS_EX_NOREDIRECTIONBITMAP)

    top_hosts: list[tuple[int, int]] = []

    def enum_proc(hwnd: int, _lparam: int) -> bool:
        defview = _find_first_child(int(hwnd), "SHELLDLL_DefView")
        if defview:
            top_hosts.append((int(hwnd), defview))
        return True

    cb = WNDENUMPROC(enum_proc)
    user32.EnumWindows(cb, 0)

    if raised_desktop:
        defview = _find_first_child(progman, "SHELLDLL_DefView")
        workers = [
            worker
            for worker in _iter_children(progman, "WorkerW")
            if not _find_first_child(worker, "SHELLDLL_DefView")
        ]
        worker = workers[-1] if workers else 0
        if defview and worker and int(user32.GetParent(defview) or 0) == progman and int(user32.GetParent(worker) or 0) == progman:
            return DesktopLayout(
                mode="raised",
                progman=progman,
                parent=defview,
                defview=defview,
                workerw=worker,
            )

    for host, defview in top_hosts:
        worker = int(user32.FindWindowExW(0, host, "WorkerW", None) or 0)
        if not worker:
            continue
        return DesktopLayout(
            mode="classic",
            progman=progman,
            parent=worker,
            defview=defview,
            workerw=worker,
        )

    return None


class NamedMutex:
    def __init__(self, name: str) -> None:
        self._name = name
        self._handle = None
        self.acquired = False
        if sys.platform != "win32":
            self.acquired = True
            return
        handle = kernel32.CreateMutexW(None, True, name)
        if not handle:
            return
        if ctypes.get_last_error() == ERROR_ALREADY_EXISTS:
            kernel32.CloseHandle(handle)
            return
        self._handle = handle
        self.acquired = True

    def close(self) -> None:
        if self._handle:
            kernel32.ReleaseMutex(self._handle)
            kernel32.CloseHandle(self._handle)
            self._handle = None
            self.acquired = False


class DesktopHost:
    def __init__(self, hwnd_provider: Callable[[], int]) -> None:
        self._hwnd_provider = hwnd_provider
        self.layout: DesktopLayout | None = None
        self.explorer_pid: int | None = None
        self._layered_surface_ready = False

    @property
    def hwnd(self) -> int:
        return int(self._hwnd_provider() or 0)

    def widget_exists(self) -> bool:
        if sys.platform != "win32":
            return True
        h = self.hwnd
        return bool(h and user32.IsWindow(h))

    def is_attached(self) -> bool:
        if sys.platform != "win32":
            return True
        if not self.widget_exists() or self.layout is None:
            return False
        return int(user32.GetParent(self.hwnd) or 0) == self.layout.parent

    def attach(self) -> bool:
        if sys.platform != "win32":
            return True
        hwnd = self.hwnd
        if not hwnd or not user32.IsWindow(hwnd):
            LOGGER.warning("Cannot attach non-existent widget HWND")
            return False

        layout = discover_desktop_layout()
        if not layout:
            LOGGER.warning("Could not discover desktop layout")
            return False

        with per_monitor_dpi_context():
            style = int(_GetWindowLongPtr(hwnd, GWL_STYLE) or 0)
            style = (style | WS_CHILD | WS_VISIBLE) & ~WS_POPUP

            exstyle = int(_GetWindowLongPtr(hwnd, GWL_EXSTYLE) or 0)
            exstyle = (exstyle | WS_EX_LAYERED | WS_EX_TRANSPARENT | WS_EX_TOOLWINDOW | WS_EX_NOACTIVATE) & ~WS_EX_APPWINDOW

            ctypes.set_last_error(0)
            _SetWindowLongPtr(hwnd, GWL_STYLE, style)
            _SetWindowLongPtr(hwnd, GWL_EXSTYLE, exstyle)

            user32.SetParent(hwnd, layout.parent)
            if int(user32.GetParent(hwnd) or 0) != layout.parent:
                LOGGER.warning("SetParent failed with Win32 error %s", ctypes.get_last_error())
                return False

            flags = SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE | SWP_FRAMECHANGED
            if not user32.SetWindowPos(hwnd, HWND_TOP, 0, 0, 0, 0, flags):
                LOGGER.warning("Initial SetWindowPos failed with Win32 error %s", ctypes.get_last_error())

            if layout.mode == "raised" and layout.workerw:
                user32.SetWindowPos(
                    layout.workerw,
                    HWND_BOTTOM,
                    0,
                    0,
                    0,
                    0,
                    SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
                )

        self.layout = layout
        self.explorer_pid = current_explorer_pid()
        self._layered_surface_ready = False
        LOGGER.info(
            "Attached widget using %s layout: hwnd=0x%X parent=0x%X defview=0x%X worker=0x%X explorer_pid=%s",
            layout.mode,
            hwnd,
            layout.parent,
            layout.defview,
            layout.workerw,
            self.explorer_pid,
        )
        return True

    def place(
        self,
        global_x: int,
        global_y: int,
        width: int,
        height: int,
        device_pixel_ratio: float = 1.0,
    ) -> bool:
        if sys.platform != "win32":
            return True
        if not self.widget_exists() or self.layout is None:
            return False

        with per_monitor_dpi_context():
            scale = max(1.0, float(device_pixel_ratio or 1.0))
            point = wintypes.POINT(
                int(round(global_x * scale)),
                int(round(global_y * scale)),
            )
            ctypes.windll.user32.MapWindowPoints(
                0,
                self.layout.parent,
                ctypes.byref(point),
                1,
            )

            placed = bool(
                user32.SetWindowPos(
                    self.hwnd,
                    HWND_TOP,
                    int(point.x),
                    int(point.y),
                    max(1, int(round(width * scale))),
                    max(1, int(round(height * scale))),
                    SWP_NOACTIVATE | SWP_SHOWWINDOW,
                )
            )

        if not placed:
            LOGGER.warning("Place SetWindowPos failed with Win32 error %s", ctypes.get_last_error())
        return placed

    def _reset_layered_state(self) -> bool:
        hwnd = self.hwnd
        if not hwnd:
            return False
        exstyle = int(_GetWindowLongPtr(hwnd, GWL_EXSTYLE) or 0)
        with per_monitor_dpi_context():
            if exstyle & WS_EX_LAYERED:
                _SetWindowLongPtr(hwnd, GWL_EXSTYLE, exstyle & ~WS_EX_LAYERED)
            _SetWindowLongPtr(hwnd, GWL_EXSTYLE, exstyle | WS_EX_LAYERED)
            user32.SetWindowPos(
                hwnd,
                0,
                0,
                0,
                0,
                0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOZORDER | SWP_NOACTIVATE | SWP_FRAMECHANGED,
            )
        return bool(int(_GetWindowLongPtr(hwnd, GWL_EXSTYLE) or 0) & WS_EX_LAYERED)

    def present(self, image: Any) -> bool:
        if sys.platform != "win32":
            return True
        if not self.widget_exists():
            return False

        width = int(image.width())
        height = int(image.height())
        if width <= 0 or height <= 0:
            return False

        source_bytes = image.constBits()
        source_stride = int(image.bytesPerLine())

        screen_dc = user32.GetDC(0)
        if not screen_dc:
            return False

        memory_dc = gdi32.CreateCompatibleDC(screen_dc)
        bitmap = 0
        old_bitmap = 0

        if not memory_dc:
            user32.ReleaseDC(0, screen_dc)
            return False

        try:
            bmi = _BITMAPINFO()
            bmi.bmiHeader.biSize = ctypes.sizeof(_BITMAPINFOHEADER)
            bmi.bmiHeader.biWidth = width
            bmi.bmiHeader.biHeight = -height
            bmi.bmiHeader.biPlanes = 1
            bmi.bmiHeader.biBitCount = 32
            bmi.bmiHeader.biCompression = BI_RGB

            bits = ctypes.c_void_p()
            bitmap = gdi32.CreateDIBSection(
                screen_dc,
                ctypes.byref(bmi),
                DIB_RGB_COLORS,
                ctypes.byref(bits),
                None,
                0,
            )
            if not bitmap or not bits.value:
                LOGGER.warning("CreateDIBSection failed with Win32 error %s", ctypes.get_last_error())
                return False

            old_bitmap = gdi32.SelectObject(memory_dc, bitmap)
            if not old_bitmap:
                LOGGER.warning("SelectObject failed with Win32 error %s", ctypes.get_last_error())
                return False

            source_address = 0
            try:
                source_address = int(source_bytes)
            except (TypeError, ValueError):
                source_address = 0

            destination_stride = width * 4
            if source_stride == destination_stride and source_address:
                ctypes.memmove(bits.value, source_address, destination_stride * height)
            elif source_stride == destination_stride:
                data = source_bytes.tobytes() if hasattr(source_bytes, "tobytes") else bytes(source_bytes)
                ctypes.memmove(bits.value, data, destination_stride * height)
            else:
                source = source_bytes.tobytes() if hasattr(source_bytes, "tobytes") else bytes(source_bytes)
                for row in range(height):
                    start = row * source_stride
                    ctypes.memmove(
                        bits.value + row * destination_stride,
                        source[start : start + destination_stride],
                        destination_stride,
                    )

            size = _SIZE(width, height)
            source_point = wintypes.POINT(0, 0)
            blend = _BLENDFUNCTION(AC_SRC_OVER, 0, 255, AC_SRC_ALPHA)

            ctypes.set_last_error(0)
            updated = bool(
                user32.UpdateLayeredWindow(
                    self.hwnd,
                    screen_dc,
                    None,
                    ctypes.byref(size),
                    memory_dc,
                    ctypes.byref(source_point),
                    0,
                    ctypes.byref(blend),
                    ULW_ALPHA,
                )
            )

            if not updated:
                rect = wintypes.RECT()
                user32.GetWindowRect(self.hwnd, ctypes.byref(rect))
                LOGGER.warning(
                    "UpdateLayeredWindow failed: hwnd=0x%X parent=0x%X size=%sx%s style=0x%X exstyle=0x%X rect=(%s,%s,%s,%s) layout=%s error=%s",
                    self.hwnd,
                    int(user32.GetParent(self.hwnd) or 0),
                    width,
                    height,
                    int(_GetWindowLongPtr(self.hwnd, GWL_STYLE) or 0),
                    int(_GetWindowLongPtr(self.hwnd, GWL_EXSTYLE) or 0),
                    rect.left,
                    rect.top,
                    rect.right,
                    rect.bottom,
                    self.layout.mode if self.layout else "none",
                    ctypes.get_last_error(),
                )
            else:
                if not self._layered_surface_ready:
                    self._layered_surface_ready = True
                    rect = wintypes.RECT()
                    user32.GetWindowRect(self.hwnd, ctypes.byref(rect))
                    LOGGER.info(
                        "Presented layered widget: hwnd=0x%X parent=0x%X size=%sx%s rect=(%s,%s,%s,%s) layout=%s",
                        self.hwnd,
                        int(user32.GetParent(self.hwnd) or 0),
                        width,
                        height,
                        rect.left,
                        rect.top,
                        rect.right,
                        rect.bottom,
                        self.layout.mode if self.layout else "none",
                    )
            return updated
        except (AttributeError, RuntimeError, TypeError, ValueError) as exc:
            LOGGER.exception("Unable to prepare layered image: %s", exc)
            return False
        finally:
            if memory_dc and old_bitmap:
                gdi32.SelectObject(memory_dc, old_bitmap)
            if bitmap:
                gdi32.DeleteObject(bitmap)
            if memory_dc:
                gdi32.DeleteDC(memory_dc)
            user32.ReleaseDC(0, screen_dc)

    def shell_changed(self) -> bool:
        if not self.is_attached():
            return True
        pid = current_explorer_pid()
        return bool(pid and self.explorer_pid and pid != self.explorer_pid)
