from __future__ import annotations

import time
import unittest

from agent.tools import ToolRegistry
from core.state import MockStateProvider
from main import direct_command
from ui.assets import ASSETS_ROOT, AssetLibrary
from ui.audio_listener import CompanionController
from ui.overlay import ClanPlyOverlay
from ui.theme import DEFAULT_COMMAND_DECK, build_dynamic_deck


class RoyaleUITests(unittest.TestCase):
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
            app._on_card_command(DEFAULT_COMMAND_DECK[2])
            for _ in range(15):
                app.root.update()
                time.sleep(0.02)
            self.assertEqual(app.feedback._status, "dry_run")
            self.assertIsNotNone(app.feedback._elapsed_ms)
            self.assertGreaterEqual(app.feedback._elapsed_ms, 0.0)
        finally:
            app._close()


if __name__ == "__main__":
    unittest.main()
