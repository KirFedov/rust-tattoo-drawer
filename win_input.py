"""Win32 DPI awareness and low-level mouse/keyboard input helpers via ctypes."""

from __future__ import annotations

import ctypes
from ctypes import wintypes
import math
import threading
import time
from typing import Any, Callable, Iterable, Sequence

# Virtual key codes
VK_ESCAPE = 0x1B
VK_F6 = 0x75
VK_F7 = 0x76
VK_F8 = 0x77
VK_F9 = 0x78
VK_F10 = 0x79
VK_A = 0x41
VK_D = 0x44
VK_E = 0x45
VK_Q = 0x51

# SendInput constants
INPUT_MOUSE = 0
INPUT_KEYBOARD = 1

MOUSEEVENTF_MOVE = 0x0001
MOUSEEVENTF_LEFTDOWN = 0x0002
MOUSEEVENTF_LEFTUP = 0x0004
MOUSEEVENTF_RIGHTDOWN = 0x0008
MOUSEEVENTF_RIGHTUP = 0x0010
MOUSEEVENTF_MIDDLEDOWN = 0x0020
MOUSEEVENTF_MIDDLEUP = 0x0040
MOUSEEVENTF_VIRTUALDESK = 0x4000
MOUSEEVENTF_ABSOLUTE = 0x8000

KEYEVENTF_KEYUP = 0x0002
KEYEVENTF_SCANCODE = 0x0008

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
user32.MapVirtualKeyW.argtypes = (wintypes.UINT, wintypes.UINT)
user32.MapVirtualKeyW.restype = wintypes.UINT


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


def _send_key_event(vk_code: int, key_up_flag: bool) -> None:
    scan = user32.MapVirtualKeyW(vk_code, 0)
    flags = KEYEVENTF_SCANCODE | (KEYEVENTF_KEYUP if key_up_flag else 0)
    inp = INPUT(
        type=INPUT_KEYBOARD,
        ki=KEYBDINPUT(
            wVk=0,
            wScan=scan,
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


def right_mouse_down() -> None:
    """Press the right mouse button."""
    _send_mouse_event(0, 0, MOUSEEVENTF_RIGHTDOWN)


def right_mouse_up() -> None:
    """Release the right mouse button."""
    _send_mouse_event(0, 0, MOUSEEVENTF_RIGHTUP)


def middle_mouse_down() -> None:
    """Press the middle mouse button."""
    _send_mouse_event(0, 0, MOUSEEVENTF_MIDDLEDOWN)


def middle_mouse_up() -> None:
    """Release the middle mouse button."""
    _send_mouse_event(0, 0, MOUSEEVENTF_MIDDLEUP)


def key_down(vk_code: int) -> None:
    """Press a keyboard key by hardware scan code."""
    _send_key_event(vk_code, key_up_flag=False)


def key_up(vk_code: int) -> None:
    """Release a keyboard key by hardware scan code."""
    _send_key_event(vk_code, key_up_flag=True)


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


def _wait_if_paused(
    pause_event: threading.Event | None,
    stop_event: threading.Event | None,
) -> bool:
    """Wait while `pause_event` is set; return True if aborted."""
    if pause_event is None or not pause_event.is_set():
        return _should_abort(stop_event)
    mouse_up()
    while pause_event.is_set():
        if _should_abort(stop_event):
            return True
        time.sleep(0.05)
    return _should_abort(stop_event)


def click_point(
    x: float,
    y: float,
    hold_ms: float = 25.0,
    settle_ms: float = 65.0,
    stop_event: threading.Event | None = None,
    bounds: tuple[int, int, int, int] | None = None,
) -> bool:
    """Move to (x, y) and click LMB. Returns False if aborted."""
    if _should_abort(stop_event):
        return False
    b = bounds if bounds is not None else get_virtual_screen_bounds()
    try:
        move_mouse(x, y, bounds=b)
        if _sleep_interruptible(0.015, stop_event):
            return False
        mouse_down()
        if _sleep_interruptible(max(0.0, hold_ms / 1000.0), stop_event):
            return False
        mouse_up()
        if _sleep_interruptible(max(0.0, settle_ms / 1000.0), stop_event):
            return False
        return True
    finally:
        mouse_up()


def rotate_character(
    method: str,
    direction: int,
    amount: int,
    center_xy: tuple[int, int],
    settle_ms: int = 300,
    stop_event: threading.Event | None = None,
) -> bool:
    """Rotate the target character in Rust using mouse drag or keyboard hold.

    Returns False if aborted, True otherwise.
    """
    if _should_abort(stop_event):
        return False

    dir_sign = 1 if direction >= 0 else -1
    amount = max(10, int(amount))
    method = method.lower().strip()
    bounds = get_virtual_screen_bounds()

    if method in ("rmb_drag", "mmb_drag"):
        down_fn = right_mouse_down if method == "rmb_drag" else middle_mouse_down
        up_fn = right_mouse_up if method == "rmb_drag" else middle_mouse_up
        cx, cy = center_xy
        total_dx = dir_sign * amount
        steps = max(1, int(math.ceil(abs(total_dx) / 4.0)))
        try:
            move_mouse(cx, cy, bounds=bounds)
            if _sleep_interruptible(0.02, stop_event):
                return False
            down_fn()
            if _sleep_interruptible(0.025, stop_event):
                return False
            for s in range(1, steps + 1):
                if _should_abort(stop_event):
                    return False
                move_mouse(cx + (total_dx * s) / steps, cy, bounds=bounds)
                if _sleep_interruptible(0.003, stop_event):
                    return False
            if _sleep_interruptible(0.02, stop_event):
                return False
            up_fn()
        finally:
            up_fn()
    elif method in ("keys_ad", "keys_qe"):
        if method == "keys_ad":
            vk = VK_D if dir_sign > 0 else VK_A
        else:
            vk = VK_E if dir_sign > 0 else VK_Q
        try:
            key_down(vk)
            if _sleep_interruptible(amount / 1000.0, stop_event):
                return False
            key_up(vk)
        finally:
            key_up(vk)
    else:
        return True

    return not _sleep_interruptible(max(0.0, settle_ms / 1000.0), stop_event)


Stroke = Sequence[tuple[float, float]]


def _draw_stroke_list(
    stroke_list: Sequence[Stroke],
    rect: tuple[int, int, int, int],
    step_px: float,
    step_delay: float,
    down_delay: float,
    stroke_pause: float,
    bounds: tuple[int, int, int, int],
    pause_event: threading.Event | None,
    stop_event: threading.Event | None,
    on_stroke: Callable[[int, int], None] | None,
) -> str:
    total = len(stroke_list)
    rx, ry, rw, rh = rect

    def to_screen(pt: tuple[float, float]) -> tuple[float, float]:
        nx, ny = pt
        return rx + nx * rw, ry + ny * rh

    for idx, stroke in enumerate(stroke_list, start=1):
        if _wait_if_paused(pause_event, stop_event):
            return "stopped"

        if on_stroke is not None:
            on_stroke(idx, total)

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
                if _wait_if_paused(pause_event, stop_event):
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
    if not stroke_list:
        return "done"

    bounds = get_virtual_screen_bounds()
    try:
        return _draw_stroke_list(
            stroke_list=stroke_list,
            rect=rect,
            step_px=max(1.0, float(step_px)),
            step_delay=max(0.0, float(step_delay_ms) / 1000.0),
            down_delay=max(0.0, float(down_delay_ms) / 1000.0),
            stroke_pause=max(0.0, float(stroke_pause_ms) / 1000.0),
            bounds=bounds,
            pause_event=None,
            stop_event=stop_event,
            on_stroke=progress_cb,
        )
    finally:
        mouse_up()


def draw_color_layers(
    sections: Sequence[Sequence[tuple[tuple[int, int] | None, Sequence[Stroke]]]],
    rect: tuple[int, int, int, int],
    step_px: float = 2.5,
    step_delay_ms: float = 4.0,
    down_delay_ms: float = 12.0,
    stroke_pause_ms: float = 18.0,
    palette_click_delay_ms: float = 75.0,
    rotation_settings: Any = None,
    pause_event: threading.Event | None = None,
    stop_event: threading.Event | None = None,
    progress_cb: Callable[[int, int, int, int, int, int], None] | None = None,
) -> str:
    """Draw multi-section, multi-color layers with automatic palette selection and rotation.

    `progress_cb(sec_idx, total_secs, layer_idx, total_layers, stroke_idx, total_strokes)`
    """
    if not sections:
        return "done"

    bounds = get_virtual_screen_bounds()
    step_px_f = max(1.0, float(step_px))
    step_delay = max(0.0, float(step_delay_ms) / 1000.0)
    down_delay = max(0.0, float(down_delay_ms) / 1000.0)
    stroke_pause = max(0.0, float(stroke_pause_ms) / 1000.0)
    rx, ry, rw, rh = rect
    center_xy = (rx + rw // 2, ry + rh // 2)
    total_secs = len(sections)

    try:
        for sec_idx, layers in enumerate(sections, start=1):
            non_empty = [
                (swatch_xy, [s for s in strokes if len(s) >= 2])
                for swatch_xy, strokes in layers
            ]
            non_empty = [(sw, st) for sw, st in non_empty if st]
            total_layers = len(non_empty)

            for layer_idx, (swatch_xy, stroke_list) in enumerate(non_empty, start=1):
                if _wait_if_paused(pause_event, stop_event):
                    return "stopped"

                if swatch_xy is not None:
                    sx, sy = swatch_xy
                    if not click_point(
                        sx,
                        sy,
                        hold_ms=25.0,
                        settle_ms=palette_click_delay_ms,
                        stop_event=stop_event,
                        bounds=bounds,
                    ):
                        return "stopped"

                def _on_stroke(s_idx: int, s_total: int) -> None:
                    if progress_cb is not None:
                        progress_cb(sec_idx, total_secs, layer_idx, total_layers, s_idx, s_total)

                res = _draw_stroke_list(
                    stroke_list=stroke_list,
                    rect=rect,
                    step_px=step_px_f,
                    step_delay=step_delay,
                    down_delay=down_delay,
                    stroke_pause=stroke_pause,
                    bounds=bounds,
                    pause_event=pause_event,
                    stop_event=stop_event,
                    on_stroke=_on_stroke,
                )
                if res != "done":
                    return res

            if (
                sec_idx < total_secs
                and rotation_settings is not None
                and getattr(rotation_settings, "enabled", False)
            ):
                if _wait_if_paused(pause_event, stop_event):
                    return "stopped"
                if not rotate_character(
                    method=rotation_settings.method,
                    direction=rotation_settings.direction,
                    amount=rotation_settings.amount,
                    center_xy=center_xy,
                    settle_ms=rotation_settings.settle_ms,
                    stop_event=stop_event,
                ):
                    return "stopped"

        return "done"
    finally:
        mouse_up()
