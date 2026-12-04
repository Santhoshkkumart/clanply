"""Dry-run-first input executor."""
from __future__ import annotations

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
