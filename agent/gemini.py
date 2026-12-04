"""Bounded manual Gemini function-calling loop for dry-run commands."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any

from dotenv import load_dotenv
from google import genai
from google.genai import types

from agent.tools import TOOLS, ToolRegistry

SYSTEM_INSTRUCTION = (
    "You interpret one typed Clash Royale instruction and may call only the declared tools. "
    "Use viewport-relative named locations; never invent pixel coordinates or code. "
    "Use get_game_state before proposing or deploying. Recommendations are display-only. "
    "Do not treat visual reports as authoritative for hand, elixir, or coordinates. "
    "If the instruction is ambiguous or state is uncertain, ask for clarification or explain that no action was taken."
)
MAX_MODEL_TURNS = 4


def _declarations() -> list[types.FunctionDeclaration]:
    return [types.FunctionDeclaration(name=item["name"], description=item["description"], parameters=item["parameters"]) for item in TOOLS]


class GeminiAgent:
    def __init__(self, model: str | None = None, *, client: Any | None = None, timeout_ms: int = 20_000) -> None:
        load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
        self.model = (model or os.getenv("GEMINI_MODEL", "")).strip()
        api_key = os.getenv("GEMINI_API_KEY", "").strip()
        if not self.model:
            raise ValueError("GEMINI_MODEL is not configured")
        if client is None:
            if not api_key:
                raise ValueError("GEMINI_API_KEY is not configured")
            client = genai.Client(api_key=api_key, http_options=types.HttpOptions(timeout=timeout_ms))
        self.client = client
        self.config = types.GenerateContentConfig(
            system_instruction=SYSTEM_INSTRUCTION,
            tools=[types.Tool(function_declarations=_declarations())],
            automatic_function_calling=types.AutomaticFunctionCallingConfig(disable=True),
            max_output_tokens=512,
            temperature=0,
        )

    def run(self, command: str, registry: ToolRegistry, *, max_turns: int = MAX_MODEL_TURNS) -> dict[str, Any]:
        if not isinstance(command, str) or not command.strip():
            return {"status": "rejected", "reason": "command must be non-empty text"}
        history: list[Any] = [command.strip()]
        tool_results: list[dict[str, Any]] = []
        for turn in range(max(1, min(int(max_turns), MAX_MODEL_TURNS))):
            try:
                response = self.client.models.generate_content(model=self.model, contents=history, config=self.config)
            except Exception as exc:
                return {"status": "error", "reason": f"Gemini request failed: {type(exc).__name__}", "turns": turn + 1}
            candidates = getattr(response, "candidates", None) or []
            content = getattr(candidates[0], "content", None) if candidates else None
            if content is None:
                return {"status": "error", "reason": "Gemini returned no candidate", "turns": turn + 1}
            history.append(content)
            parts = getattr(content, "parts", None) or []
            calls = [getattr(part, "function_call", None) for part in parts]
            calls = [call for call in calls if call is not None]
            if not calls:
                return {"status": "success", "text": (getattr(response, "text", None) or "").strip(),
                        "turns": turn + 1, "tool_results": tool_results}
            responses = []
            for call in calls:
                name = getattr(call, "name", "")
                args = getattr(call, "args", {}) or {}
                result = registry.dispatch(name, dict(args) if isinstance(args, dict) else args)
                tool_results.append({"name": name, "result": result})
                responses.append(types.Part.from_function_response(name=name, response=result))
            history.append(types.Content(role="user", parts=responses))
        return {"status": "error", "reason": "Gemini turn limit reached", "turns": max(1, min(int(max_turns), MAX_MODEL_TURNS)), "tool_results": tool_results}


def check_api(model: str | None = None) -> dict[str, Any]:
    """Make one small, non-game API request; never display or return the key."""
    load_dotenv(Path(__file__).resolve().parents[1] / ".env", override=False)
    key = os.getenv("GEMINI_API_KEY", "").strip()
    selected = (model or os.getenv("GEMINI_MODEL", "")).strip()
    if not key or not selected:
        return {"status": "blocked", "reason": "API key or model is missing", "model": selected or None}
    import time
    started = time.monotonic()
    try:
        client = genai.Client(api_key=key, http_options=types.HttpOptions(timeout=20_000))
        response = client.models.generate_content(
            model=selected,
            contents="Reply with exactly OK.",
            config=types.GenerateContentConfig(max_output_tokens=8, temperature=0),
        )
        return {"status": "success" if (response.text or "").strip() else "error",
                "model": selected, "response": (response.text or "").strip()[:80],
                "elapsed_seconds": round(time.monotonic() - started, 2)}
    except Exception as exc:
        return {"status": "error", "model": selected, "error_type": type(exc).__name__,
                "code": getattr(exc, "code", None), "elapsed_seconds": round(time.monotonic() - started, 2)}
