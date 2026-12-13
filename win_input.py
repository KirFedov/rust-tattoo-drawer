"""Win32 DPI awareness and low-level mouse input helpers via ctypes."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import threading
import time
from typing import Callable, Iterable, Sequence

# Virtual key codes
VK_ESCAPE = 0x1B
VK_F6 = 0x75
VK_F8 = 0x77

# SendInput constants
INPUT_MOUSE = 0
MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

# System metrics for the virtual desktop (multi-monitor aware)
SM_XVIRTUALSCREEN = 76
SM_YVIRTUALSCREEN = 77
SM_CXVIRTUALSCREEN = 78
SM_CYVIRTUALSCREEN = 79

ULONG_PTR = ctypes.c_uint64 if ctypes.sizeof(ctypes.c_void_p) == 8 else ctypes.c_uint32


class MOUSEINPUT(ctypes.Structure):
    _fields_ = [
        ("dx", wintypes.LONG),
        ("dy", wintypes.LONG),
        ("mouseData", wintypes.DWORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class KEYBDINPUT(ctypes.Structure):
    _fields_ = [
        ("wVk", wintypes.WORD),
        ("wScan", wintypes.WORD),
        ("dwFlags", wintypes.DWORD),
        ("time", wintypes.DWORD),
        ("dwExtraInfo", ULONG_PTR),
    ]


class HARDWAREINPUT(ctypes.Structure):
    _fields_ = [
        ("uMsg", wintypes.DWORD),
        ("wParamL", wintypes.WORD),
        ("wParamH", wintypes.WORD),
    ]


class _INPUT_UNION(ctypes.Union):
    _fields_ = [
        ("mi", MOUSEINPUT),
        ("ki", KEYBDINPUT),
        ("hi", HARDWAREINPUT),
    ]


class INPUT(ctypes.Structure):
    _anonymous_ = ("_input",)
    _fields_ = [
        ("type", wintypes.DWORD),
        ("_input", _INPUT_UNION),
    ]


user32 = ctypes.WinDLL("user32", use_last_error=True)
user32.SendInput.argtypes = (wintypes.UINT, ctypes.POINTER(INPUT), ctypes.c_int)
user32.SendInput.restype = wintypes.UINT
user32.GetSystemMetrics.argtypes = (ctypes.c_int,)
user32.GetSystemMetrics.restype = ctypes.c_int
user32.GetAsyncKeyState.argtypes = (ctypes.c_int,)
user32.GetAsyncKeyState.restype = ctypes.c_short


def enable_dpi_awareness() -> None:
    """Enable Per-Monitor V2 DPI awareness before creating any Tk windows."""
    try:
        # DPI_AWARENESS_CONTEXT_PER_MONITOR_AWARE_V2 == (DPI_AWARENESS_CONTEXT)-4
        user32.SetProcessDpiAwarenessContext.argtypes = (ctypes.c_void_p,)
        user32.SetProcessDpiAwarenessContext.restype = wintypes.BOOL
        if user32.SetProcessDpiAwarenessContext(ctypes.c_void_p(-4)):
            return
    except Exception:
        pass

    try:
        user32.SetProcessDPIAware()
    except Exception:
        pass


def get_virtual_screen_bounds() -> tuple[int, int, int, int]:
    """Return (vx, vy, vw, vh) for the entire virtual desktop in physical pixels."""
    vx = user32.GetSystemMetrics(SM_XVIRTUALSCREEN)
    vy = user32.GetSystemMetrics(SM_YVIRTUALSCREEN)
    vw = user32.GetSystemMetrics(SM_CXVIRTUALSCREEN)
    vh = user32.GetSystemMetrics(SM_CYVIRTUALSCREEN)
    return vx, vy, max(1, vw), max(1, vh)


def pixel_to_absolute(
    x: float,
    y: float,
    bounds: tuple[int, int, int, int] | None = None,
) -> tuple[int, int]:
    """Convert physical screen pixel coordinates into clamped [0..65535] virtual desktop units."""
    vx, vy, vw, vh = bounds if bounds is not None else get_virtual_screen_bounds()
    ax = round(((x - vx) * 65535.0) / max(1, vw - 1))
    ay = round(((y - vy) * 65535.0) / max(1, vh - 1))
    ax = max(0, min(65535, int(ax)))
    ay = max(0, min(65535, int(ay)))
    return ax, ay


def _send_mouse_event(dx: int, dy: int, flags: int) -> None:
    inp = INPUT(
        type=INPUT_MOUSE,
        mi=MOUSEINPUT(
            dx=dx,
            dy=dy,
            mouseData=0,
            dwFlags=flags,
            time=0,
            dwExtraInfo=0,
        ),
    )
    user32.SendInput(1, ctypes.byref(inp), ctypes.sizeof(INPUT))


def move_mouse(x: float, y: float, bounds: tuple[int, int, int, int] | None = None) -> None:
    """Move the cursor to physical screen pixel (x, y)."""
    ax, ay = pixel_to_absolute(x, y, bounds=bounds)
    _send_mouse_event(ax, ay, MOUSEEVENTF_MOVE | MOUSEEVENTF_ABSOLUTE | MOUSEEVENTF_VIRTUALDESK)


def mouse_down() -> None:
    """Press the left mouse button."""
    _send_mouse_event(0, 0, MOUSEEVENTF_LEFTDOWN)


def mouse_up() -> None:
    """Release the left mouse button."""
    _send_mouse_event(0, 0, MOUSEEVENTF_LEFTUP)


def is_key_pressed(vk_code: int) -> bool:
    """Return True if the specified virtual key is currently held down."""
    return bool(user32.GetAsyncKeyState(vk_code) & 0x8000)


def _should_abort(stop_event: threading.Event | None) -> bool:
    if stop_event is not None and stop_event.is_set():
        return True
    return is_key_pressed(VK_ESCAPE) or is_key_pressed(VK_F8)


def _sleep_interruptible(seconds: float, stop_event: threading.Event | None) -> bool:
    """Sleep for `seconds`, returning True if aborted early."""
    if seconds <= 0:
        return _should_abort(stop_event)
    end = time.perf_counter() + seconds
    while True:
        if _should_abort(stop_event):
            return True
        remaining = end - time.perf_counter()
        if remaining <= 0:
            return False
        time.sleep(min(0.01, remaining))


Stroke = Sequence[tuple[float, float]]


def draw_strokes(
    strokes: Iterable[Stroke],
    rect: tuple[int, int, int, int],
    step_px: float = 2.5,
    step_delay_ms: float = 4.0,
    down_delay_ms: float = 12.0,
    stroke_pause_ms: float = 18.0,
    stop_event: threading.Event | None = None,
    progress_cb: Callable[[int, int], None] | None = None,
) -> str:
    """Draw normalized polylines inside `rect` = (rx, ry, rw, rh).

    Returns "done" when all strokes finish, or "stopped" if aborted via
    `stop_event`, ESC, or F8. Guarantees `mouse_up()` on exit.
    """
    stroke_list = [s for s in strokes if len(s) >= 2]
    total = len(stroke_list)
    if total == 0:
        return "done"

    rx, ry, rw, rh = rect
    step_px = max(1.0, float(step_px))
    step_delay = max(0.0, float(step_delay_ms) / 1000.0)
    down_delay = max(0.0, float(down_delay_ms) / 1000.0)
    stroke_pause = max(0.0, float(stroke_pause_ms) / 1000.0)
    bounds = get_virtual_screen_bounds()

    def to_screen(pt: tuple[float, float]) -> tuple[float, float]:
        nx, ny = pt
        return rx + nx * rw, ry + ny * rh

    try:
        for idx, stroke in enumerate(stroke_list, start=1):
            if _should_abort(stop_event):
                return "stopped"

            if progress_cb is not None:
                progress_cb(idx, total)

            sx, sy = to_screen(stroke[0])
            move_mouse(sx, sy, bounds=bounds)
            if _sleep_interruptible(0.008, stop_event):
                return "stopped"

            mouse_down()
            if _sleep_interruptible(down_delay, stop_event):
                return "stopped"

            prev_x, prev_y = sx, sy
            for v in stroke[1:]:
                nx, ny = to_screen(v)
                dx = nx - prev_x
                dy = ny - prev_y
                dist = math.hypot(dx, dy)
                if dist < 0.2:
                    continue

                steps = max(1, int(math.ceil(dist / step_px)))
                for s in range(1, steps + 1):
                    if _should_abort(stop_event):
                        return "stopped"
                    t = s / steps
                    move_mouse(prev_x + dx * t, prev_y + dy * t, bounds=bounds)
                    if _sleep_interruptible(step_delay, stop_event):
                        return "stopped"

                prev_x, prev_y = nx, ny

            if _sleep_interruptible(down_delay, stop_event):
                return "stopped"
            mouse_up()

            if _sleep_interruptible(stroke_pause, stop_event):
                return "stopped"

        return "done"
    finally:
        mouse_up()
