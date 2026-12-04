"""ClanPly Phase 1 diagnostic CLI (dry-run only)."""
from __future__ import annotations

import argparse
import json
import re
import time

from agent.tools import ToolRegistry
from core.state import MockStateProvider


def direct_command(text: str, registry: ToolRegistry) -> dict:
    match = re.search(r"(?:drop|play|deploy)\s+(\w+(?:\s+\w+)?)\s+(?:in|at|on)\s+(?:the\s+)?([a-z_]+(?:\s+[a-z_]+)?)", text, re.I)
    if not match:
        return {"status": "rejected", "reason": "diagnostic parser could not identify card and location"}
    return registry.dispatch("deploy_card", {"card": match.group(1), "location": match.group(2).lower().replace(" ", "_")})


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--mock", action="store_true")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--no-llm", action="store_true")
    parser.add_argument("--command", default="")
    args = parser.parse_args()
    if not args.mock or not args.dry_run:
        parser.error("current Phase 1 scaffold supports --mock --dry-run only")
    provider = MockStateProvider()
    registry = ToolRegistry(provider)
    started = time.perf_counter()
    result = direct_command(args.command, registry) if args.command else registry.get_game_state()
    print(json.dumps({"mode": "MOCK/DRY-RUN", "llm": "disabled" if args.no_llm else "not configured",
                      "elapsed_ms": round((time.perf_counter() - started) * 1000, 2), "result": result}, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
