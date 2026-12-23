"""Windows 窗口控制：隐藏 / 恢复工具专用 Edge 窗口。

只操作工具自己启动的 Edge 窗口（启动时带 ``--window-position=-32000,-32000``，位于屏幕外），
不会读写或影响用户日常使用的 Microsoft Edge。
"""
from __future__ import annotations

import logging
import sys
import time
from typing import Optional

log = logging.getLogger(__name__)

OFFSCREEN_LIMIT = -30000  # 窗口左上角小于该值视为我们的屏幕外窗口
WINDOW_CLASS = "Chrome_WidgetWin_1"

_SW_HIDE = 0
_SW_SHOWNORMAL = 1
_SW_RESTORE = 9
_HWND_TOP = 0
_SWP_SHOWWINDOW = 0x0040
_SPI_GETWORKAREA = 0x0030

IS_WINDOWS = sys.platform == "win32"

if IS_WINDOWS:
    import ctypes
    from ctypes import wintypes

    _user32 = ctypes.WinDLL("user32", use_last_error=True)
    _WNDENUMPROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wintypes.HWND, wintypes.LPARAM)

    _user32.EnumWindows.argtypes = [_WNDENUMPROC, wintypes.LPARAM]
    _user32.EnumWindows.restype = wintypes.BOOL
    _user32.GetClassNameW.argtypes = [wintypes.HWND, wintypes.LPWSTR, ctypes.c_int]
    _user32.GetClassNameW.restype = ctypes.c_int
    _user32.GetWindowRect.argtypes = [wintypes.HWND, ctypes.POINTER(wintypes.RECT)]
    _user32.GetWindowRect.restype = wintypes.BOOL
    _user32.IsWindow.argtypes = [wintypes.HWND]
    _user32.IsWindow.restype = wintypes.BOOL
    _user32.IsWindowVisible.argtypes = [wintypes.HWND]
    _user32.IsWindowVisible.restype = wintypes.BOOL
    _user32.ShowWindow.argtypes = [wintypes.HWND, ctypes.c_int]
    _user32.ShowWindow.restype = wintypes.BOOL
    _user32.SetWindowPos.argtypes = [
        wintypes.HWND,
        wintypes.HWND,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint,
    ]
    _user32.SetWindowPos.restype = wintypes.BOOL
    _user32.SetForegroundWindow.argtypes = [wintypes.HWND]
    _user32.SetForegroundWindow.restype = wintypes.BOOL
    _user32.BringWindowToTop.argtypes = [wintypes.HWND]
    _user32.BringWindowToTop.restype = wintypes.BOOL
    _user32.GetSystemMetrics.argtypes = [ctypes.c_int]
    _user32.GetSystemMetrics.restype = ctypes.c_int
    _user32.SystemParametersInfoW.argtypes = [
        wintypes.UINT,
        wintypes.UINT,
        ctypes.c_void_p,
        wintypes.UINT,
    ]
    _user32.SystemParametersInfoW.restype = wintypes.BOOL
else:  # pragma: no cover - 仅 Windows 支持
    wintypes = None  # type: ignore[assignment]
    _user32 = None
    _WNDENUMPROC = None  # type: ignore[assignment]


def _iter_browser_windows() -> list[tuple[int, int, int, int, int, int, bool]]:
    """返回所有浏览器顶层窗口：(hwnd, pid, left, top, right, bottom, visible)。"""
    if not IS_WINDOWS or _user32 is None:
        return []
    found: list[tuple[int, int, int, int, int, int, bool]] = []

    def _cb(hwnd, _lparam):
        try:
            cls = ctypes.create_unicode_buffer(64)
            if _user32.GetClassNameW(hwnd, cls, 64) and cls.value == WINDOW_CLASS:
                rect = wintypes.RECT()
                pid = wintypes.DWORD(0)
                if _user32.GetWindowRect(hwnd, ctypes.byref(rect)):
                    _user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
                    found.append(
                        (
                            int(hwnd or 0),
                            int(pid.value),
                            int(rect.left),
                            int(rect.top),
                            int(rect.right),
                            int(rect.bottom),
                            bool(_user32.IsWindowVisible(hwnd)),
                        )
                    )
        except Exception:
            pass
        return True

    try:
        _user32.EnumWindows(_WNDENUMPROC(_cb), 0)
    except Exception:
        log.warning("枚举窗口失败", exc_info=True)
    return found


def find_offscreen_window() -> Optional[int]:
    """查找位于屏幕外的工具专用 Edge 窗口句柄（启动参数 --window-position=-32000,-32000）。"""
    for hwnd, _pid, left, top, right, bottom, _visible in _iter_browser_windows():
        if left <= OFFSCREEN_LIMIT and top <= OFFSCREEN_LIMIT and (right - left) > 200 and (bottom - top) > 200:
            return hwnd
    return None


def centered_window_position(width: int = 1380, height: int = 920) -> tuple[int, int]:
    """返回主屏工作区居中放置窗口时的左上角坐标（用于打开可见的普通登录窗口）。"""
    if not IS_WINDOWS or _user32 is None:
        return 80, 60
    left, top, right, bottom = _work_area()
    work_w = max(640, right - left)
    work_h = max(480, bottom - top)
    w = min(width, work_w)
    h = min(height, work_h)
    return left + (work_w - w) // 2, top + (work_h - h) // 2


def is_window(hwnd: Optional[int]) -> bool:
    if not IS_WINDOWS or _user32 is None or not hwnd:
        return False
    try:
        return bool(_user32.IsWindow(hwnd))
    except Exception:
        return False


def is_window_visible(hwnd: Optional[int]) -> bool:
    if not IS_WINDOWS or _user32 is None or not hwnd:
        return False
    try:
        return bool(_user32.IsWindowVisible(hwnd))
    except Exception:
        return False


def hide_window(hwnd: Optional[int]) -> bool:
    """隐藏窗口（同时从任务栏移除）。"""
    if not IS_WINDOWS or _user32 is None or not is_window(hwnd):
        return False
    try:
        _user32.ShowWindow(hwnd, _SW_HIDE)
        return not _user32.IsWindowVisible(hwnd)
    except Exception:
        log.warning("隐藏 Edge 窗口失败", exc_info=True)
        return False


def _work_area() -> tuple[int, int, int, int]:
    rect = wintypes.RECT()
    try:
        if _user32.SystemParametersInfoW(_SPI_GETWORKAREA, 0, ctypes.byref(rect), 0):
            return int(rect.left), int(rect.top), int(rect.right), int(rect.bottom)
    except Exception:
        pass
    return 0, 0, int(_user32.GetSystemMetrics(0)), int(_user32.GetSystemMetrics(1))


def reveal_window(hwnd: Optional[int], width: int = 1380, height: int = 920) -> bool:
    """把隐藏/屏幕外的 Edge 窗口移回屏幕中央并置前。"""
    if not IS_WINDOWS or _user32 is None or not is_window(hwnd):
        return False
    try:
        left, top, right, bottom = _work_area()
        work_w = max(640, right - left)
        work_h = max(480, bottom - top)
        w = min(width, work_w)
        h = min(height, work_h)
        x = left + (work_w - w) // 2
        y = top + (work_h - h) // 2
        _user32.ShowWindow(hwnd, _SW_SHOWNORMAL)
        _user32.ShowWindow(hwnd, _SW_RESTORE)
        _user32.SetWindowPos(hwnd, _HWND_TOP, x, y, w, h, _SWP_SHOWWINDOW)
        _user32.BringWindowToTop(hwnd)
        _user32.SetForegroundWindow(hwnd)
        return True
    except Exception:
        log.warning("恢复 Edge 窗口失败", exc_info=True)
        return False


def find_browser_executable() -> Optional[str]:
    """查找本机 Microsoft Edge（优先）或 Chrome 的可执行文件，用于打开普通登录窗口。"""
    if not IS_WINDOWS:
        return None
    import os
    import shutil
    import winreg

    candidates: list[str] = []
    for exe in ("msedge.exe", "chrome.exe"):
        for hive in (winreg.HKEY_LOCAL_MACHINE, winreg.HKEY_CURRENT_USER):
            try:
                with winreg.OpenKey(hive, r"SOFTWARE\Microsoft\Windows\CurrentVersion\App Paths\\" + exe) as key:
                    value = winreg.QueryValue(key, None)
                    if value:
                        candidates.append(str(value).strip('"'))
            except OSError:
                pass
    env = os.environ
    for base in (env.get("ProgramFiles(x86)"), env.get("ProgramFiles"), env.get("LOCALAPPDATA")):
        if base:
            candidates.append(os.path.join(base, r"Microsoft\Edge\Application\msedge.exe"))
            candidates.append(os.path.join(base, r"Google\Chrome\Application\chrome.exe"))
    for name in ("msedge", "chrome"):
        found = shutil.which(name)
        if found:
            candidates.append(found)
    for candidate in candidates:
        try:
            if candidate and candidate.lower().endswith(".exe") and os.path.isfile(candidate):
                return candidate
        except OSError:
            continue
    return None


def wait_for_offscreen_window(timeout: float = 2.5) -> Optional[int]:
    """等待工具专用 Edge 窗口出现（启动后窗口创建有少量延迟）。"""
    deadline = time.time() + timeout
    while time.time() < deadline:
        hwnd = find_offscreen_window()
        if hwnd:
            return hwnd
        time.sleep(0.2)
    return find_offscreen_window()
