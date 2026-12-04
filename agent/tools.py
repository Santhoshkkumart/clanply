"""Small explicit tool registry; never dispatches arbitrary code."""
from __future__ import annotations

from typing import Any, Callable
from core.validator import validate_deployment, validate_slot_deployment
from core.executor import DryRunExecutor, PyAutoGUIExecutor
from core.state import StateProvider

TOOLS = [
    {"name": "get_game_state", "description": "Read current authoritative hand and elixir.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "get_visual_report", "description": "Read an OpenRouter observation and display-only recommendation; never executes input.",
     "parameters": {"type": "object", "properties": {}}},
    {"name": "deploy_card", "description": "Deploy a card at a named legal location.",
     "parameters": {"type": "object", "properties": {"card": {"type": "string"}, "location": {"type": "string"}}, "required": ["card", "location"]}},
    {"name": "deploy_slot", "description": "Deploy the player-selected card slot 1-4 at a named legal location.",
     "parameters": {"type": "object", "properties": {"slot": {"type": "integer"}, "location": {"type": "string"}}, "required": ["slot", "location"]}},
    {"name": "wait", "description": "Wait briefly before reading state again.",
     "parameters": {"type": "object", "properties": {"milliseconds": {"type": "integer"}}, "required": ["milliseconds"]}},
    {"name": "recommend_move", "description": "Show a suggestion without clicking.",
     "parameters": {"type": "object", "properties": {"card": {"type": "string"}, "location": {"type": "string"}, "reason": {"type": "string"}}, "required": ["card", "location", "reason"]}},
]


class ToolRegistry:
    def __init__(self, provider: StateProvider, executor: DryRunExecutor | None = None,
                 *, live: bool = False, emergency_stop: bool = False) -> None:
        self.provider = provider
        self.executor = executor or (PyAutoGUIExecutor() if live else DryRunExecutor())
        self.live = live
        self.emergency_stop = emergency_stop
        self.deployments = 0
        self.dispatch_map: dict[str, Callable[..., dict[str, Any]]] = {
            "get_game_state": self.get_game_state,
            "get_visual_report": self.get_visual_report,
            "deploy_card": self.deploy_card,
            "deploy_slot": self.deploy_slot,
            "wait": self.wait,
            "recommend_move": self.recommend_move,
        }

    def dispatch(self, name: str, args: dict[str, Any]) -> dict[str, Any]:
        fn = self.dispatch_map.get(name)
        if not fn:
            return {"status": "rejected", "reason": f"unknown tool: {name}"}
        if not isinstance(args, dict):
            return {"status": "rejected", "reason": "tool arguments must be an object"}
        try:
            return fn(**args)
        except (TypeError, ValueError) as exc:
            return {"status": "rejected", "reason": f"invalid arguments: {exc}"}

    def get_game_state(self) -> dict[str, Any]:
        state = self.provider.get_game_state()
        return {"status": "success", "state": state}

    def deploy_card(self, card: str, location: str) -> dict[str, Any]:
        if not isinstance(card, str) or not card.strip() or not isinstance(location, str) or not location.strip():
            return {"status": "rejected", "reason": "card and location must be non-empty strings"}
        if self.deployments >= 2:
            return {"status": "rejected", "reason": "deployment limit reached for this command"}
        state = self.provider.get_game_state()
        ok, reason, details = validate_deployment(state, card, location,
                                                  live=self.live, emergency_stop=self.emergency_stop)
        if not ok:
            return {"status": "rejected", "reason": reason}
        self.deployments += 1
        return self.executor.deploy(state, details["slot"], details["target"], live=self.live)

    def get_visual_report(self) -> dict[str, Any]:
        return {"status": "success", "report": self.provider.get_visual_report()}

    def deploy_slot(self, slot: int, location: str, expected_cost: int | None = None,
                    expected_card: str | None = None) -> dict[str, Any]:
        if isinstance(slot, bool) or not isinstance(slot, int) or not isinstance(location, str) or not location.strip():
            return {"status": "rejected", "reason": "slot must be 1-4 and location must be non-empty"}
        if self.deployments >= 2:
            return {"status": "rejected", "reason": "deployment limit reached for this command"}
        state = self.provider.get_game_state()
        ok, reason, details = validate_slot_deployment(state, slot, location,
                                                       emergency_stop=self.emergency_stop,
                                                       expected_cost=expected_cost,
                                                       expected_card=expected_card,
                                                       live=self.live)
        if not ok:
            return {"status": "rejected", "reason": reason}
        self.deployments += 1
        return self.executor.deploy(state, details["slot"], details["target"], live=self.live)

    def wait(self, milliseconds: int) -> dict[str, Any]:
        if isinstance(milliseconds, bool) or not isinstance(milliseconds, int) or not 0 <= milliseconds <= 5000:
            return {"status": "rejected", "reason": "wait must be between 0 and 5000 ms"}
        return {"status": "dry_run", "reason": "wait not performed in dry-run mode", "milliseconds": milliseconds}

    def recommend_move(self, card: str, location: str, reason: str) -> dict[str, Any]:
        return {"status": "success", "recommendation": {"card": card, "location": location, "reason": reason}}
