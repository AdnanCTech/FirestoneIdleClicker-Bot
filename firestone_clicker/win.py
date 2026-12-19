"""Find and focus the Firestone window (Windows only, ctypes user32 + psutil)."""

from __future__ import annotations

import ctypes
import ctypes.wintypes as wt
import sys

import psutil

PROCESS_NAMES = ("Firestone.exe",)
# Epic's launch link (catalog namespace : item id : app name, the same on every install).
# Starting FirestoneEos.exe directly skips the Epic login.
LAUNCH_URI = (
    "com.epicgames.launcher://apps/bda8d2133655435982b9118972792328%3Ae0aa26672dcb40c3a137ced30ed1f160"
    "%3A43d4ef20fcb94eb39a864d13164fe3ca?action=launch&silent=true"
)
Rect = tuple[int, int, int, int]  # screen x, y, w, h


class BadWindow(Exception):
    pass


if sys.platform == "win32":
    user32 = ctypes.windll.user32
    kernel32 = ctypes.windll.kernel32
    # Per-monitor v2 DPI awareness so client rects and mss captures are in physical pixels.
    user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4))
    _ENUM_PROC = ctypes.WINFUNCTYPE(ctypes.c_bool, wt.HWND, wt.LPARAM)
    kernel32.GetTickCount.restype = wt.DWORD  # the default c_int goes negative after 24.8 days
else:  # pragma: no cover
    user32 = kernel32 = None


def check_client(rect: Rect) -> None:
    _, _, w, h = rect
    if w != 1920 or not 1000 <= h <= 1040:
        raise BadWindow(f"client is {w}x{h}; need 1920x1009 (windowed, maximized, 1080p, 100% DPI)")


def _game_pids() -> set[int]:
    return {p.pid for p in psutil.process_iter(["name"]) if p.info["name"] in PROCESS_NAMES}


def launch_game() -> None:
    import os

    os.startfile(LAUNCH_URI)


def client_rect(hwnd: int) -> Rect:
    r = wt.RECT()
    user32.GetClientRect(hwnd, ctypes.byref(r))
    pt = wt.POINT(0, 0)
    user32.ClientToScreen(hwnd, ctypes.byref(pt))
    return (pt.x, pt.y, r.right - r.left, r.bottom - r.top)


def find_game_window() -> int | None:
    """HWND of the largest visible, unowned top-level window of Firestone.exe."""
    pids = _game_pids()
    if not pids:
        return None
    best: tuple[int, int] | None = None

    def cb(hwnd, _):
        nonlocal best
        pid = wt.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        if pid.value in pids and user32.IsWindowVisible(hwnd) and not user32.GetWindow(hwnd, 4):
            _, _, w, h = client_rect(hwnd)
            if best is None or w * h > best[1]:
                best = (hwnd, w * h)
        return True

    user32.EnumWindows(_ENUM_PROC(cb), 0)
    return best[0] if best else None


def activate(hwnd: int) -> None:
    if user32.IsIconic(hwnd):
        user32.ShowWindow(hwnd, 9)  # SW_RESTORE
    if user32.SetForegroundWindow(hwnd):
        return
    # Refused: attach to the foreground thread's input queue and retry.
    fg = user32.GetForegroundWindow()
    fg_thread = user32.GetWindowThreadProcessId(fg, None)
    me = kernel32.GetCurrentThreadId()
    user32.AttachThreadInput(me, fg_thread, True)
    user32.BringWindowToTop(hwnd)
    user32.SetForegroundWindow(hwnd)
    user32.AttachThreadInput(me, fg_thread, False)


def maximize(hwnd: int, timeout_s: float = 5.0) -> Rect:
    """Maximize and wait for the client to reach the reference size; Unity resizes lazily."""
    import time

    user32.ShowWindow(hwnd, 3)  # SW_MAXIMIZE
    end = time.monotonic() + timeout_s
    while True:
        rect = client_rect(hwnd)
        try:
            check_client(rect)
            time.sleep(1.5)  # let the swap chain settle before the first capture
            return rect
        except BadWindow:
            if time.monotonic() > end:
                raise
            time.sleep(0.25)


def is_fit(hwnd: int) -> bool:
    """Maximized at the reference client size."""
    try:
        check_client(client_rect(hwnd))
    except BadWindow:
        return False
    return bool(user32.IsZoomed(hwnd))


def is_foreground(hwnd: int) -> bool:
    return user32.GetForegroundWindow() == hwnd


def _elevated(pid: int) -> str:
    h = kernel32.OpenProcess(0x1000, False, pid)  # PROCESS_QUERY_LIMITED_INFORMATION
    if not h:
        return "unknown"
    try:
        token = wt.HANDLE()
        if not ctypes.windll.advapi32.OpenProcessToken(h, 0x0008, ctypes.byref(token)):  # TOKEN_QUERY
            return "unknown"
        try:
            value, size = wt.DWORD(), wt.DWORD()
            ok = ctypes.windll.advapi32.GetTokenInformation(  # 20 = TokenElevation
                token, 20, ctypes.byref(value), ctypes.sizeof(value), ctypes.byref(size)
            )
            return ("yes" if value.value else "no") if ok else "unknown"
        finally:
            kernel32.CloseHandle(token)
    finally:
        kernel32.CloseHandle(h)


def foreground_desc() -> str:
    """Title, exe and elevation of the foreground window, for the log."""
    fg = user32.GetForegroundWindow()
    if not fg:
        return "no foreground window"
    buf = ctypes.create_unicode_buffer(256)
    user32.GetWindowTextW(fg, buf, 256)
    pid = wt.DWORD()
    user32.GetWindowThreadProcessId(fg, ctypes.byref(pid))
    try:
        exe = psutil.Process(pid.value).name()
    except psutil.Error:
        exe = f"pid {pid.value}"
    return f"{buf.value!r} ({exe}, elevated: {_elevated(pid.value)})"


class _LastInput(ctypes.Structure):
    _fields_ = [("cbSize", wt.UINT), ("dwTime", wt.DWORD)]


def tick_ms() -> int:
    return kernel32.GetTickCount()


def last_input_ms() -> int:
    """GetTickCount value of the last keyboard or mouse input from anyone (the bot included)."""
    li = _LastInput(ctypes.sizeof(_LastInput), 0)
    user32.GetLastInputInfo(ctypes.byref(li))
    return li.dwTime


def ms_between(earlier: int, later: int) -> int:
    """later - earlier for two 32-bit tick counts, correct across the 49.7-day wrap."""
    d = (later - earlier) & 0xFFFFFFFF
    return d - 0x100000000 if d >= 0x80000000 else d
