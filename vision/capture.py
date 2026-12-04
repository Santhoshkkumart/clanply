"""Visible Windows client-area capture for the game window."""
from __future__ import annotations

from dataclasses import asdict, dataclass
from typing import Any
import time


@dataclass(frozen=True)
class WindowInfo:
    handle: int
    title: str
    client: dict[str, int]
    focused: bool
    minimized: bool


def _windows_modules() -> tuple[Any, Any, Any]:
    try:
        import win32gui
        import win32con
        import win32ui
    except ImportError as exc:
        raise RuntimeError("Windows capture requires pywin32") from exc
    return win32gui, win32con, win32ui


def enumerate_windows() -> list[WindowInfo]:
    """Return visible top-level windows and their physical client rectangles."""
    gui, _, _ = _windows_modules()
    rows: list[WindowInfo] = []
    foreground = gui.GetForegroundWindow()

    def visit(hwnd: int, _ctx: object) -> bool:
        if not gui.IsWindowVisible(hwnd):
            return True
        title = gui.GetWindowText(hwnd).strip()
        if not title:
            return True
        try:
            left, top, right, bottom = gui.GetClientRect(hwnd)
            sx, sy = gui.ClientToScreen(hwnd, (left, top))
            ex, ey = gui.ClientToScreen(hwnd, (right, bottom))
            rows.append(WindowInfo(hwnd, title, {"left": sx, "top": sy, "width": ex-sx, "height": ey-sy}, hwnd == foreground, bool(gui.IsIconic(hwnd))))
        except Exception:
            pass
        return True

    gui.EnumWindows(visit, None)
    return sorted(rows, key=lambda w: (not w.focused, w.title.casefold()))


def capture_window(handle: int) -> tuple[Any, dict[str, Any]]:
    """Capture visible client pixels using MSS; return BGR frame and metadata."""
    windows = {w.handle: w for w in enumerate_windows()}
    info = windows.get(int(handle))
    if info is None or info.minimized:
        raise RuntimeError("window is missing or minimized")
    if not info.focused:
        raise RuntimeError("game window is not focused; refusing an uncertain or occluded capture")
    try:
        import mss
        import numpy as np
        import win32gui
        import win32con
        import cv2
    except ImportError as exc:
        raise RuntimeError("Capture requires mss, numpy, opencv-python and pywin32") from exc
    # Refresh bounds immediately before capture to account for window movement.
    l, t, r, b = win32gui.GetClientRect(info.handle)
    sx, sy = win32gui.ClientToScreen(info.handle, (l, t))
    ex, ey = win32gui.ClientToScreen(info.handle, (r, b))
    bounds = {"left": sx, "top": sy, "width": ex-sx, "height": ey-sy}
    if bounds["width"] <= 0 or bounds["height"] <= 0:
        raise RuntimeError("window has an empty client area")
    center = (sx + bounds["width"] // 2, sy + bounds["height"] // 2)
    hit = win32gui.WindowFromPoint(center)
    root = win32gui.GetAncestor(hit, win32con.GA_ROOT) if hit else 0
    if root != info.handle:
        raise RuntimeError("game viewport is occluded at its center; refusing capture")
    with mss.MSS() as sct:
        raw = np.asarray(sct.grab(bounds))
    captured_at = time.monotonic()
    frame = cv2.cvtColor(raw, cv2.COLOR_BGRA2BGR)
    meta = asdict(info)
    meta.update(client=bounds, viewport=bounds, focused=win32gui.GetForegroundWindow() == info.handle, shape=list(frame.shape), captured_at=captured_at)
    return frame, meta


def capture_selected(selector: str | None = None) -> tuple[Any, dict[str, Any]]:
    options = enumerate_windows()
    if selector:
        selected = [w for w in options if selector.casefold() in w.title.casefold() or str(w.handle) == selector]
    else:
        selected = [w for w in options if w.title.casefold().startswith('clash royale -') and not w.minimized]
    if not selected:
        raise RuntimeError("No matching visible window; pass --window with part of its title or HWND")
    if len(selected) > 1:
        raise RuntimeError("Window title is ambiguous: " + "; ".join(f"{w.handle}: {w.title}" for w in selected))
    return capture_window(selected[0].handle)
