import json
import time
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from pydantic import ValidationError
from vision.contracts import Observation
from agent.battle_pipeline import analyze_battle
from agent.planner import plan_move


def observation():
    return {"battle_active": True, "elixir": 7,
            "hand": [{"slot": i, "card": "Giant" if i == 1 else None,
                      "confidence": "high" if i == 1 else "low", "playable": i == 1} for i in range(1, 5)],
            "enemy_troops": [], "friendly_troops": [], "battle_situation": "quiet"}


def plan():
    return {"recommendation": {"slot": 1, "card": "Giant", "location": "middle",
                               "reason": "Build a push", "confidence": "high"}, "reason": "Clear hand"}


def test_openrouter_recommendation_is_used_without_a_second_model_call():
    extracted = {**observation(), **plan(), "model": "vision-test",
                 "elapsed_seconds": 1, "errors": []}
    extractor = Mock(return_value=extracted)
    captured = time.monotonic()
    result = analyze_battle(object(), [{"name": "Giant", "cost": 5}], captured_at=captured,
                            extractor=extractor)
    assert result["errors"] == []
    assert result["captured_at"] == captured
    assert result["pipeline"] == "openrouter"
    assert result["stages"]["openrouter"]["model"] == "vision-test"
    assert result["recommendation"]["card"] == "Giant"
    extractor.assert_called_once()


def test_default_vision_provider_uses_openrouter(monkeypatch):
    from vision import openrouter_vision
    monkeypatch.setenv("VISION_PROVIDER", "openrouter")
    extractor = Mock(return_value={**observation(), "model": "openrouter-test", "elapsed_seconds": 1})
    monkeypatch.setattr(openrouter_vision, "analyze_frame", extractor)
    result = analyze_battle(object(), [], captured_at=time.monotonic())
    extractor.assert_called_once()
    assert result["pipeline"] == "openrouter"
    assert result["stages"]["openrouter"]["model"] == "openrouter-test"


@pytest.mark.parametrize("failure", ["duplicate", "invalid", "offline"])
def test_extraction_failure_never_returns_a_recommendation(failure):
    obs = observation()
    if failure == "duplicate":
        obs["hand"][1]["slot"] = 1
    if failure == "invalid":
        obs["elixir"] = "seven"
    extractor = Mock(side_effect=TimeoutError()) if failure == "offline" else Mock(return_value=obs)
    result = analyze_battle(None, [], captured_at=time.monotonic(), extractor=extractor)
    assert result["errors"]
    assert result["recommendation"] is None


def test_inactive_battle_discards_model_recommendation():
    obs = observation()
    obs["battle_active"] = False
    result = analyze_battle(None, [], captured_at=time.monotonic(),
                            extractor=lambda *_: {**obs, **plan()})
    assert result["recommendation"] is None


def test_planner_receives_json_and_has_no_tools(monkeypatch):
    monkeypatch.setenv("GEMINI_MODEL", "test-model")
    client = Mock()
    client.models.generate_content.return_value = SimpleNamespace(text=json.dumps(plan()))
    result = plan_move(observation(), [{"name": "Giant", "cost": 5}], ["middle"], client=client)
    args = client.models.generate_content.call_args.kwargs
    assert json.loads(args["contents"])["observation"] == observation()
    assert args["config"].tools is None
    assert result["recommendation"]["card"] == "Giant"
    wrong = plan()
    wrong["recommendation"]["slot"] = 2
    client.models.generate_content.return_value = SimpleNamespace(text=json.dumps(wrong))
    with pytest.raises(ValueError, match="contradicts"):
        plan_move(observation(), [{"name": "Giant", "cost": 5}], ["middle"], client=client)


def test_invalid_openrouter_recommendation_fails_closed():
    invalid = plan()
    invalid["recommendation"]["location"] = "unknown"
    result = analyze_battle(None, [], captured_at=time.monotonic(),
                            extractor=lambda *_: {**observation(), **invalid})
    assert "OpenRouter analysis failed" in result["errors"][0]
    assert result["recommendation"] is None


def test_vision_cannot_include_a_move_in_its_observation():
    with pytest.raises(ValidationError):
        Observation.model_validate({**observation(), **plan()})


def test_ai_calibration_draft_cannot_be_loaded_for_live_input(tmp_path):
    from vision.calibration import load_profile
    path = tmp_path / "draft.json"
    path.write_text(json.dumps({"review_required": True}))
    with pytest.raises(ValueError, match="review"):
        load_profile(path, 620, 1028)


def test_only_same_frame_local_measurements_correct_vision():
    from core.state import MockStateProvider
    state = MockStateProvider().get_game_state()
    state["source"] = "vision"
    captured = state["captured_at"]
    result = analyze_battle(None, [], captured_at=captured, local_state=state,
                            extractor=lambda *_: {**observation(), **plan()})
    assert result["vision_observation"]["hand"][0]["card"] == "Giant"
    assert result["hand"][0]["card"] == "Valkyrie"
    assert "slot 1" in result["local_corrections"]
    stale = analyze_battle(None, [], captured_at=captured + 1, local_state=state,
                           extractor=lambda *_: {**observation(), **plan()})
    assert stale["hand"][0]["card"] == "Giant"
