"""ClanPly Phase 1 text command CLI. Physical input is not enabled."""
from __future__ import annotations

import argparse
import json
import re
import time
from typing import Any

from agent.gemini import GeminiAgent, check_api
from agent.tools import ToolRegistry
from core.executor import PyAutoGUIExecutor
from core.state import MockStateProvider, VisionStateProvider


def direct_command(text: str, registry: ToolRegistry) -> dict[str, Any]:
    """Conservative deterministic parser for tests and --no-llm diagnostics."""
    state = registry.provider.get_game_state()
    normalized = text.casefold().strip()
    slot_command = re.fullmatch(
        r"(?:play|drop|deploy)\s+(?:card\s+)?(?:slot\s+)?([1-4])\s+(?:at|in|on)\s+(?:the\s+)?(.+)",
        normalized,
    )
    if slot_command:
        slot_number = int(slot_command.group(1))
        target_text = slot_command.group(2).replace(" ", "_")
        locations = [name for name in (registry.provider.get_game_state().get("positions") or {})
                     if name.casefold() == target_text]
        if len(locations) != 1:
            return {"status": "rejected", "reason": "command does not name exactly one known target"}
        return registry.dispatch("deploy_slot", {"slot": slot_number, "location": locations[0]})
    normalized = re.sub(r"^(drop|play|deploy|send|cast)\s+", "", normalized)
    matches: list[tuple[str, str]] = []
    for target in (state.get("positions") or {}):
        phrase = target.replace("_", " ").casefold()
        pattern = rf"(?:\s+(?:in|at|on)\s+(?:the\s+)?)?{re.escape(phrase)}$"
        match = re.search(pattern, normalized)
        if not match:
            continue
        card = normalized[:match.start()].strip()
        if card:
            matches.append((card, target))
    if len(matches) != 1:
        return {"status": "rejected", "reason": "command is ambiguous or does not name a known target"}
    card_text, location = matches[0]
    known = [slot.get("name") for slot in state.get("hand", []) if isinstance(slot, dict) and slot.get("name")]
    cards = [name for name in known if name.casefold() == card_text]
    if len(cards) != 1:
        return {"status": "rejected", "reason": "command does not name exactly one known card in hand"}
    return registry.dispatch("deploy_card", {"card": cards[0], "location": location})


def execute_command(text: str, *, registry: ToolRegistry | None = None, no_llm: bool = False,
                    gemini: GeminiAgent | None = None) -> dict[str, Any]:
    """Reusable Phase 1 entry point for typed text or a future transcript."""
    registry = registry or ToolRegistry(VisionStateProvider())
    if no_llm:
        return direct_command(text, registry)
    try:
        agent = gemini or GeminiAgent()
    except (ValueError, ImportError) as exc:
        return {"status": "error", "reason": str(exc)}
    return agent.run(text, registry)


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true", help="use synthetic fixture state")
    parser.add_argument("--dry-run", action="store_true", help="validate and print plan without sending input")
    parser.add_argument("--live", action="store_true", help="send one explicit typed move if every live safety check passes")
    parser.add_argument("--no-llm", action="store_true", help="use the conservative deterministic parser")
    parser.add_argument("--check-api", action="store_true", help="send one short Gemini connectivity request")
    parser.add_argument("--command", default="")
    args = parser.parse_args()
    if args.check_api:
        result = check_api()
        print(json.dumps(result, indent=2))
        return 0 if result.get("status") == "success" else 1
    if args.live and args.dry_run:
        parser.error("choose either --live or --dry-run")
    if args.live and args.mock:
        parser.error("--mock cannot be combined with --live")
    if not args.dry_run and not args.live:
        parser.error("choose --dry-run or explicitly arm --live")
    if args.live and not args.no_llm:
        parser.error("--live requires --no-llm so only the exact typed card and target can be executed")
    if not args.command.strip():
        parser.error("--command is required")
    provider = MockStateProvider() if args.mock else VisionStateProvider()
    registry = ToolRegistry(provider,
                            executor=PyAutoGUIExecutor() if args.live else None,
                            live=args.live)
    started = time.perf_counter()
    result = execute_command(args.command, registry=registry, no_llm=args.no_llm)
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    mode = "MOCK/DRY-RUN" if args.mock else ("VISION/LIVE" if args.live else "VISION/DRY-RUN")
    print(json.dumps({"mode": mode,
                      "llm": "disabled" if args.no_llm else "Gemini", "elapsed_ms": elapsed_ms,
                      "result": result}, indent=2))
    return 0 if result.get("status") in {"success", "dry_run"} else 1


if __name__ == "__main__":
    raise SystemExit(main())
