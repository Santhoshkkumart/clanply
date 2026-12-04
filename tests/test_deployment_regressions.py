"""Regression cases for physical-input boundaries; all input is simulated."""
import math
from unittest.mock import Mock

import pytest

from core.executor import PyAutoGUIExecutor
from core.state import MockStateProvider
from core.validator import validate_deployment, validate_slot_deployment
from ui.audio_listener import CommandOutcome
from ui.overlay import ClanPlyOverlay
from ui.theme import CommandCardSpec
import time


def live_state():
    state = MockStateProvider().get_game_state()
    state["source"] = "vision"
    return state


@pytest.mark.parametrize("change", [
    {"name": None, "cost": None, "confidence": 0},
    {"confidence": 0.4},
])
def test_recommendation_cannot_authorize_unknown_current_card(change):
    state = live_state()
    state["hand"][0].update(change)
    assert not validate_slot_deployment(state, 1, "middle", live=True,
                                        expected_card="Valkyrie", expected_cost=4)[0]


@pytest.mark.parametrize("change", [
    {"center": [-1000, 800]}, {"center": [720, 800]},
    {"center": None}, {"playable": False},
])
def test_named_and_slot_commands_reject_the_same_invalid_card(change):
    state = live_state()
    state["hand"][0].update(change)
    assert not validate_deployment(state, "Valkyrie", "middle", live=True)[0]
    assert not validate_slot_deployment(state, 1, "middle", live=True)[0]


def test_mock_state_is_rejected_even_when_executor_is_called_directly():
    state = MockStateProvider().get_game_state()
    mouse = Mock()
    executor = PyAutoGUIExecutor(mouse, focus_checker=lambda _: True)
    assert not validate_deployment(state, "Valkyrie", "middle", live=True)[0]
    assert executor.deploy(state, state["hand"][0], [360, 800], live=True)["status"] == "rejected"
    mouse.click.assert_not_called()


def test_fresh_known_recommendation_is_still_accepted():
    state = live_state()
    assert validate_slot_deployment(state, 1, "middle", live=True,
                                    expected_card="Valkyrie", expected_cost=4)[0]
    state["hand"][0].update(name="Giant", cost=5)
    assert "hand slot changed" in validate_slot_deployment(
        state, 1, "middle", live=True, expected_card="Valkyrie", expected_cost=4)[1]


@pytest.mark.parametrize("timestamp", [math.nan, math.inf, -math.inf])
def test_non_finite_timestamps_never_pass_freshness_check(timestamp):
    state = live_state()
    state["captured_at"] = timestamp
    assert not validate_deployment(state, "Valkyrie", "middle", live=True)[0]


def test_consumed_recommendation_callback_cannot_submit_again():
    app = ClanPlyOverlay.__new__(ClanPlyOverlay)
    app._busy = False
    app.live_mode = Mock(get=lambda: True)
    app._recommendation = None
    app._dispatch_command = Mock()
    spec = CommandCardSpec("Giant", 5, "Deploy", "middle", "middle", "play slot 1 at middle",
                           "blue", slot=1, generated_at=time.monotonic())
    app._on_card_command(spec)
    app._dispatch_command.assert_not_called()


def test_live_submission_consumes_recommendation_before_worker_runs():
    app = ClanPlyOverlay.__new__(ClanPlyOverlay)
    app._busy = False
    app._recommendation = None
    app._game_hwnd = 123
    app.live_mode = Mock(get=lambda: True)
    app.use_mock = Mock(get=lambda: False)
    app.use_gemini = Mock(get=lambda: False)
    for name in ("_cancel_reset_timer", "_refresh_deck", "send_btn", "mic_hub", "feedback", "controller"):
        setattr(app, name, Mock())
    app._dispatch_command("play slot 1 at middle", slot_hint=(1, "Giant", "middle", 5))
    assert app._recommendation is None
    assert app._recommendations_after > 0
    assert app._busy
    app.controller.run_command_async.assert_called_once()
