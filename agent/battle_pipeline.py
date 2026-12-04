"""OpenRouter reads the screenshot and recommends a move; local code validates it."""
import os
import time
from dotenv import load_dotenv
from config.paths import ROOT
from core.state import validate_snapshot
from vision.contracts import Move, Observation


def _vision_provider() -> str:
    load_dotenv(ROOT / ".env", override=False)
    provider = os.getenv("VISION_PROVIDER", "openrouter").strip().lower()
    if provider != "openrouter":
        raise ValueError("VISION_PROVIDER must be 'openrouter' for battle recommendations")
    return provider


def analyze_battle(frame, deck: list[dict], *, captured_at: float, local_state=None,
                   extractor=None) -> dict:
    report = {"captured_at": captured_at, "errors": [], "recommendation": None,
              "pipeline": "openrouter", "stages": {}}
    stage = "OpenRouter analysis"
    try:
        report["pipeline"] = _vision_provider()
        if extractor is None:
            from vision.openrouter_vision import analyze_frame
            extractor = analyze_frame
        extracted = extractor(frame, deck)
        if extracted.get("errors"):
            raise ValueError("OpenRouter returned extraction errors")
        observation_data = {key: extracted[key] for key in Observation.model_fields
                            if key in extracted}
        observation_data.setdefault("friendly_troops", [])
        observation = Observation.model_validate(observation_data).model_dump()

        # Only measurements from the exact source frame may correct extraction.
        if (local_state is not None and not validate_snapshot(local_state)
                and local_state.get("captured_at") == captured_at
                and not local_state.get("errors") and local_state.get("source") != "mock"):
            report["vision_observation"] = observation
            observation = Observation.model_validate(observation).model_dump()
            corrections = []
            if local_state["elixir"] is not None and local_state["elixir_confidence"] >= .85:
                observation["elixir"] = local_state["elixir"]
                corrections.append("elixir")
            for local in local_state["hand"]:
                if local.get("name") and local.get("cost") is not None and local["confidence"] >= .85:
                    observation["hand"][local["slot"] - 1] = {
                        "slot": local["slot"], "card": local["name"], "confidence": "high",
                        "playable": local.get("playable") is True
                                    and observation["elixir"] is not None
                                    and local["cost"] <= observation["elixir"]}
                    corrections.append(f"slot {local['slot']}")
            report["local_corrections"] = corrections
        else:
            report["vision_observation"] = observation

        report.update(observation)
        report["stages"]["openrouter"] = {
            key: extracted.get(key) for key in ("model", "elapsed_seconds")}
        if observation["battle_active"]:
            recommendation = extracted.get("recommendation")
            if recommendation is not None:
                recommendation = Move.model_validate(recommendation).model_dump()
            report["recommendation"] = recommendation
        report["elapsed_seconds"] = round(time.monotonic() - captured_at, 3)
    except Exception as exc:
        report["errors"] = [f"{stage} failed: {type(exc).__name__}"]
        if isinstance(exc, (ValueError, RuntimeError)):
            report["errors"] = [f"{stage} failed: {str(exc)[:160]}"]
        report["recommendation"] = None
        report["elapsed_seconds"] = round(time.monotonic() - captured_at, 3)
    return report
