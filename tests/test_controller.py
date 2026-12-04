from __future__ import annotations

import time
import unittest
from types import SimpleNamespace

from agent.tools import TOOLS, ToolRegistry
from agent.gemini import GeminiAgent, MAX_MODEL_TURNS
from core.state import MockStateProvider
from core.validator import validate_deployment


class CountingProvider(MockStateProvider):
    def __init__(self, state=None):
        super().__init__(state)
        self.reads = 0

    def get_game_state(self):
        self.reads += 1
        return super().get_game_state()


class SpyExecutor:
    def __init__(self):
        self.calls = []

    def deploy(self, state, slot, target, *, live=False):
        self.calls.append((state, slot, target, live))
        return {"status": "dry_run", "reason": "test spy; no input sent"}


def fake_response(*, call=None, text="done"):
    parts = [] if call is None else [SimpleNamespace(function_call=SimpleNamespace(name=call[0], args=call[1]))]
    return SimpleNamespace(candidates=[SimpleNamespace(content=SimpleNamespace(parts=parts))], text=text)


class FakeModels:
    def __init__(self, responses):
        self.responses = list(responses)
        self.calls = []

    def generate_content(self, **kwargs):
        self.calls.append(kwargs)
        response = self.responses.pop(0)
        if isinstance(response, Exception):
            raise response
        return response


class FakeGeminiClient:
    def __init__(self, responses):
        self.models = FakeModels(responses)


class ControllerSafetyTests(unittest.TestCase):
    def setUp(self):
        self.provider = CountingProvider()
        self.executor = SpyExecutor()
        self.tools = ToolRegistry(self.provider, self.executor)

    def test_valid_request_is_dry_run_and_translates_viewport_target(self):
        result = self.tools.dispatch("deploy_card", {"card": "Valkyrie", "location": "middle"})
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(len(self.executor.calls), 1)
        state, slot, target, live = self.executor.calls[0]
        self.assertFalse(live)
        self.assertEqual(slot["center"], [180, 1120])
        self.assertEqual(target, [360, 800])
        self.assertEqual(state["viewport"]["left"] + target[0], 460)

    def test_unknown_card_and_unknown_elixir_reject(self):
        state = self.provider.get_game_state()
        state["hand"][0].update(name=None, cost=None, confidence=0.0)
        ok, reason, _ = validate_deployment(state, "Valkyrie", "middle")
        self.assertFalse(ok)
        self.assertIn("not confidently present", reason)
        state = self.provider.get_game_state()
        state["elixir"] = None
        ok, reason, _ = validate_deployment(state, "Valkyrie", "middle")
        self.assertFalse(ok)
        self.assertIn("elixir", reason)

    def test_low_elixir_and_insufficient_elixir_reject(self):
        state = self.provider.get_game_state()
        state["elixir_confidence"] = 0.2
        self.assertFalse(validate_deployment(state, "Valkyrie", "middle")[0])
        state = self.provider.get_game_state()
        state["elixir"] = 2
        ok, reason, _ = validate_deployment(state, "Valkyrie", "middle")
        self.assertFalse(ok)
        self.assertEqual(reason, "insufficient elixir")

    def test_stale_bad_focus_viewport_and_location_reject(self):
        state = self.provider.get_game_state()
        state["captured_at"] = time.monotonic() - 2
        self.assertIn("stale", validate_deployment(state, "Valkyrie", "middle")[1])
        state = self.provider.get_game_state()
        state["window_focused"] = False
        self.assertIn("not focused", validate_deployment(state, "Valkyrie", "middle")[1])
        state = self.provider.get_game_state()
        state["viewport"]["width"] = 0
        self.assertIn("invalid game state", validate_deployment(state, "Valkyrie", "middle")[1])
        state = self.provider.get_game_state()
        self.assertIn("unknown location", validate_deployment(state, "Valkyrie", "arbitrary")[1])

    def test_malformed_state_and_tool_arguments_fail_closed(self):
        self.assertIn("snapshot must be an object", validate_deployment(None, "Valkyrie", "middle")[1])
        self.assertEqual(self.tools.dispatch("not_registered", {} )["status"], "rejected")
        self.assertEqual(self.tools.dispatch("deploy_card", ["Valkyrie"])["status"], "rejected")
        self.assertEqual(self.tools.dispatch("deploy_card", {"card": "Valkyrie"})["status"], "rejected")
        state = self.provider.get_game_state()
        state["hand"][0]["cost"] = "4"
        self.assertIn("invalid game state", validate_deployment(state, "Valkyrie", "middle")[1])
        state = self.provider.get_game_state()
        state["positions"]["middle"] = ["360", 800]
        self.assertIn("invalid game state", validate_deployment(state, "Valkyrie", "middle")[1])

    def test_recommendation_does_not_deploy_and_each_deploy_reads_fresh_state(self):
        before = len(self.executor.calls)
        self.tools.dispatch("recommend_move", {"card": "Valkyrie", "location": "middle", "reason": "fixture"})
        self.assertEqual(len(self.executor.calls), before)
        self.tools.dispatch("deploy_card", {"card": "Valkyrie", "location": "middle"})
        self.tools.dispatch("deploy_card", {"card": "Fireball", "location": "right_bridge"})
        self.assertEqual(self.provider.reads, 2)
        self.assertEqual(len(self.executor.calls), 2)
        self.assertEqual(self.tools.dispatch("deploy_card", {"card": "Valkyrie", "location": "middle"})["status"], "rejected")

    def test_emergency_stop_and_wait_do_not_trigger_execution(self):
        stopped = ToolRegistry(self.provider, self.executor, emergency_stop=True)
        result = stopped.dispatch("deploy_card", {"card": "Valkyrie", "location": "middle"})
        self.assertIn("emergency stop", result["reason"])
        wait = self.tools.dispatch("wait", {"milliseconds": 500})
        self.assertEqual(wait["status"], "dry_run")
        self.assertEqual(self.executor.calls, [])

    def test_direct_parser_never_requests_qwen(self):
        calls = []
        original = self.provider.get_visual_report
        self.provider.get_visual_report = lambda: calls.append(True) or original()
        result = __import__("main").direct_command("Valkyrie middle", self.tools)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(calls, [])

    def test_explicit_slot_text_deploys_the_player_selected_slot(self):
        result = __import__("main").direct_command("play slot 2 at left bridge", self.tools)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(self.executor.calls[-1][1]["slot"], 2)
        self.assertEqual(self.executor.calls[-1][2], [160, 600])

    def test_slot_deployment_rejects_non_playable_slot(self):
        state = self.provider.get_game_state()
        state["hand"][1]["playable"] = False
        provider = CountingProvider(state)
        tools = ToolRegistry(provider, self.executor)
        result = tools.dispatch("deploy_slot", {"slot": 2, "location": "left_bridge"})
        self.assertEqual(result["status"], "rejected")
        self.assertIn("does not appear playable", result["reason"])

    def test_slot_deployment_rejects_recommendation_if_recognized_hand_changed(self):
        state = self.provider.get_game_state()
        state["hand"][1].update(name="Giant", confidence=0.95, cost=5)
        provider = CountingProvider(state)
        tools = ToolRegistry(provider, self.executor)
        result = tools.dispatch("deploy_slot", {
            "slot": 2, "location": "left_bridge", "expected_cost": 3,
            "expected_card": "Cannon",
        })
        self.assertEqual(result["status"], "rejected")
        self.assertIn("hand slot changed", result["reason"])

    def test_live_executor_rechecks_focus_before_each_click(self):
        from core.executor import PyAutoGUIExecutor
        class Mouse:
            def __init__(self): self.clicks = []
            def click(self, x, y): self.clicks.append((x, y))
        mouse = Mouse()
        focus_reads = []
        def focused(_handle):
            focus_reads.append(True)
            return len(focus_reads) == 1
        executor = PyAutoGUIExecutor(mouse, focus_checker=focused, pause=lambda _seconds: None)
        state = self.provider.get_game_state()
        state["source"] = "vision"
        result = executor.deploy(state, state["hand"][0], [360, 800], live=True)
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(len(mouse.clicks), 1)
        self.assertEqual(mouse.clicks[0], (280, 1170))

    def test_live_executor_sends_card_then_target_when_all_checks_pass(self):
        from core.executor import PyAutoGUIExecutor
        class Mouse:
            def __init__(self): self.clicks = []
            def click(self, x, y): self.clicks.append((x, y))
        mouse = Mouse()
        executor = PyAutoGUIExecutor(mouse, focus_checker=lambda _handle: True,
                                     pause=lambda _seconds: None)
        state = self.provider.get_game_state()
        state["source"] = "vision"
        result = executor.deploy(state, state["hand"][0], [360, 800], live=True)
        self.assertEqual(result["status"], "unverified")
        self.assertEqual(mouse.clicks, [(280, 1170), (460, 850)])

    def test_live_executor_dry_run_never_clicks(self):
        from core.executor import PyAutoGUIExecutor
        class Mouse:
            def __init__(self): self.clicks = []
            def click(self, x, y): self.clicks.append((x, y))
        mouse = Mouse()
        executor = PyAutoGUIExecutor(mouse, focus_checker=lambda _handle: True)
        state = self.provider.get_game_state()
        result = executor.deploy(state, state["hand"][0], [360, 800], live=False)
        self.assertEqual(result["status"], "dry_run")
        self.assertEqual(mouse.clicks, [])

    def test_model_tool_declarations_match_dispatch_allowlist(self):
        self.assertEqual({tool["name"] for tool in TOOLS}, set(self.tools.dispatch_map))

    def test_gemini_function_call_uses_registry_then_returns_text(self):
        client = FakeGeminiClient([fake_response(call=("get_game_state", {})), fake_response(text="I have the current state.")])
        result = GeminiAgent("test-model", client=client).run("Check the game state", self.tools)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["text"], "I have the current state.")
        self.assertEqual(len(client.models.calls), 2)
        self.assertEqual(result["turns"], 2)

    def test_unexpected_tool_and_malformed_args_are_rejected_by_registry(self):
        client = FakeGeminiClient([
            fake_response(call=("arbitrary_python", {})),
            fake_response(call=("deploy_card", {"card": "Valkyrie"})),
            fake_response(text="No action was taken."),
        ])
        result = GeminiAgent("test-model", client=client).run("Do something", self.tools)
        self.assertEqual(result["status"], "success")
        self.assertEqual(result["tool_results"][0]["result"]["status"], "rejected")
        self.assertEqual(result["tool_results"][1]["result"]["status"], "rejected")
        self.assertEqual(self.executor.calls, [])

    def test_gemini_request_error_and_turn_limit_are_bounded(self):
        failed = GeminiAgent("test-model", client=FakeGeminiClient([TimeoutError()])).run("test", self.tools)
        self.assertEqual(failed["status"], "error")
        responses = [fake_response(call=("get_game_state", {})) for _ in range(MAX_MODEL_TURNS)]
        limited = GeminiAgent("test-model", client=FakeGeminiClient(responses)).run("test", self.tools)
        self.assertIn("turn limit", limited["reason"])
        self.assertEqual(len(limited["tool_results"]), MAX_MODEL_TURNS)


if __name__ == "__main__":
    unittest.main()
