from __future__ import annotations

import time
import unittest
from unittest.mock import patch

from agent.tools import ToolRegistry
from core.state import MockStateProvider
from main import direct_command
from ui.assets import ASSETS_ROOT, AssetLibrary
from ui.audio_listener import CommandOutcome, CompanionController
from ui.overlay import ClanPlyOverlay, VISION_POLL_INTERVAL_MS
from ui.theme import DEFAULT_COMMAND_DECK, build_dynamic_deck


class RoyaleUITests(unittest.TestCase):
    @patch.object(ClanPlyOverlay, "_find_game_window", return_value=(None, None, False))
    def test_get_ready_and_deploy_controls_use_safe_refresh_floor(self, _window):
        self.assertEqual(VISION_POLL_INTERVAL_MS, 3500)
        app = ClanPlyOverlay()
        try:
            self.assertEqual(app.ready_button.cget("text"), "Get Ready")
            self.assertEqual(app.deploy_button.cget("state"), "disabled")
            self.assertIn("Typed AI only parses typed commands", app.mode_hint.cget("text"))
            self.assertIsNotNone(app._window_icon)
        finally:
            app._close()

    def test_battle_ready_phrase_is_recognized_as_analysis_trigger(self):
        self.assertTrue(ClanPlyOverlay._is_battle_ready_phrase("Get ready for battle"))
        self.assertTrue(ClanPlyOverlay._is_battle_ready_phrase("Get ready for battle!"))
        self.assertTrue(ClanPlyOverlay._is_battle_ready_phrase("  READY-for battle  "))
        self.assertFalse(ClanPlyOverlay._is_battle_ready_phrase("play Giant at left bridge"))

    def test_assets_directory_has_required_artwork(self):
        required = [
            "characters/king.png",
            "characters/pekka.png",
            "emblems/crown_shield.png",
            "emblems/bottom_crest.png",
            "cards/giant.png",
            "cards/hog_rider.png",
            "cards/valkyrie.png",
            "cards/fireball.png",
            "cards/skeleton_army.png",
            "cards/arrows.png",
            "locations/middle.png",
            "locations/left_bridge.png",
            "locations/right_bridge.png",
            "locations/right_lane.png",
        ]
        for rel in required:
            self.assertTrue((ASSETS_ROOT / rel).exists(), f"missing UI asset: {rel}")

    def test_dynamic_deck_uses_live_hand_and_falls_back(self):
        defaults = build_dynamic_deck(None)
        self.assertEqual(len(defaults), 6)
        hand = [
            {"slot": 1, "name": "Knight", "cost": 3, "confidence": 0.94},
            {"slot": 2, "name": "Musketeer", "cost": 4, "confidence": 0.91},
            {"slot": 3, "name": None, "cost": None, "confidence": 0.2},
            {"slot": 4, "name": "Fireball", "cost": 4, "confidence": 0.89},
        ]
        dynamic = build_dynamic_deck(hand)
        self.assertEqual(len(dynamic), 6)
        self.assertEqual([c.card for c in dynamic[:3]], ["Knight", "Musketeer", "Fireball"])

    def test_direct_command_supports_send_and_cast_verbs(self):
        reg = ToolRegistry(MockStateProvider())
        res = direct_command("Cast Fireball on right bridge", reg)
        self.assertEqual(res["status"], "dry_run")
        self.assertEqual(res["plan"]["target_desktop"], [660, 650])

    def test_companion_outcome_extraction_preserves_measured_latency(self):
        raw = {
            "status": "success",
            "tool_results": [
                {
                    "tool": "deploy_card",
                    "args": {"card": "Valkyrie", "location": "middle"},
                    "result": {"status": "dry_run", "reason": "no physical input sent", "plan": {"card_desktop": [1, 2]}},
                }
            ],
        }
        outcome = CompanionController._extract_outcome("Drop Valkyrie in middle", raw, 18.4, None)
        self.assertEqual(outcome.status, "dry_run")
        self.assertEqual(outcome.card, "Valkyrie")
        self.assertEqual(outcome.location, "middle")
        self.assertEqual(outcome.elapsed_ms, 18.4)

    def test_overlay_renders_controls_and_executes_card_command(self):
        app = ClanPlyOverlay()
        try:
            app.root.geometry("500x840+80+80")
            app.root.update()
            self.assertIsNotNone(AssetLibrary().get_card("Valkyrie", 40))

            # Exercise pin, opacity, collapse/expand, and listening state visuals
            app._toggle_pin()
            self.assertFalse(app._pinned)
            app._cycle_opacity()
            self.assertEqual(app._opacity_idx, 1)
            app._toggle_collapse()
            self.assertTrue(app._collapsed)
            app._toggle_collapse()
            self.assertFalse(app._collapsed)

            app.mic_hub.set_state("listening", "Listening...")
            app.mic_hub.step_animation(0.75)
            app.mic_hub.set_state("processing", "Processing...")
            app.mic_hub.step_animation(0.2)

            # Execute a real mock dry-run card command
            app.use_mock.set(True)
            app._on_card_command(DEFAULT_COMMAND_DECK[2])
            for _ in range(15):
                app.root.update()
                time.sleep(0.02)
            self.assertEqual(app.feedback._status, "dry_run")
            app.use_mock.set(False)
            app._handle_command_outcome(CommandOutcome(
                command="Deploy Giant at middle", status="dry_run",
                reason="no physical input sent", elapsed_ms=1.0,
            ))
            self.assertIn("Preview only", app.feedback._reason)
            self.assertIsNotNone(app.feedback._elapsed_ms)
            self.assertGreaterEqual(app.feedback._elapsed_ms, 0.0)
        finally:
            app._close()


if __name__ == "__main__":
    unittest.main()
