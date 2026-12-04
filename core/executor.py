"""Dry-run-first input executor."""
from __future__ import annotations

import time
from typing import Any, Protocol


class MouseAdapter(Protocol):
    def click(self, x: int, y: int) -> None: ...


class DryRunExecutor:
    def deploy(self, state: dict[str, Any], slot: dict[str, Any], target: list[int], *, live: bool = False) -> dict[str, Any]:
        viewport = state["viewport"]
        card_xy = slot["center"]
        plan = {"card_desktop": [viewport["left"] + card_xy[0], viewport["top"] + card_xy[1]],
                "target_desktop": [viewport["left"] + target[0], viewport["top"] + target[1]]}
        if not live:
            return {"status": "dry_run", "reason": "no physical input sent", "plan": plan}
        return {"status": "error", "reason": "live adapter is not configured", "plan": plan}


class PyAutoGUIExecutor:
    """Explicit live executor. It rechecks game focus between the two clicks."""

    def __init__(self, mouse: MouseAdapter | None = None, *,
                 focus_checker: Any = None, pause: Any = time.sleep) -> None:
        self.mouse = mouse
        self.focus_checker = focus_checker or self._is_focused
        self.pause = pause

    @staticmethod
    def _is_focused(handle: int) -> bool:
        try:
            import win32gui
            return int(win32gui.GetForegroundWindow()) == int(handle)
        except (ImportError, OSError, TypeError, ValueError):
            return False

    def _click(self, x: int, y: int) -> None:
        if self.mouse is not None:
            self.mouse.click(x, y)
            return
        import pyautogui
        pyautogui.FAILSAFE = True
        # An emulator can miss a press/release delivered in the same frame.
        pyautogui.moveTo(x, y, _pause=False)
        self.pause(0.05)
        try:
            pyautogui.mouseDown(button='left', _pause=False)
            self.pause(0.10)
        finally:
            pyautogui.mouseUp(button='left', _pause=False)

    def deploy(self, state: dict[str, Any], slot: dict[str, Any], target: list[int], *, live: bool = False) -> dict[str, Any]:
        viewport = state["viewport"]
        card_xy = slot["center"]
        plan = {"card_desktop": [viewport["left"] + card_xy[0], viewport["top"] + card_xy[1]],
                "target_desktop": [viewport["left"] + target[0], viewport["top"] + target[1]]}
        if not live:
            return {"status": "dry_run", "reason": "no physical input sent", "plan": plan}

        if state.get("source") == "mock":
            return {"status": "rejected", "reason": "mock state cannot authorize live input", "plan": plan}
        handle = state.get("window_handle")
        if not isinstance(handle, int) or isinstance(handle, bool) or not self.focus_checker(handle):
            return {"status": "rejected", "reason": "game focus changed; no input sent", "plan": plan}
        try:
            self._click(*plan["card_desktop"])
            self.pause(0.15)
            if not self.focus_checker(handle):
                return {"status": "unverified", "reason": "focus changed after selecting the card; target not clicked", "plan": plan}
            self._click(*plan["target_desktop"])
        except Exception as exc:
            return {"status": "unverified", "reason": f"input stopped after a possible partial action: {type(exc).__name__}: {exc}", "plan": plan}
        return {"status": "unverified", "reason": "input sent once; game result needs a fresh visual check", "plan": plan}
