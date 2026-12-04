from __future__ import annotations

import json
import time
import unittest

from core.state import MockStateProvider
from ui.recommendations import make_recommendation
from vision.openrouter_vision import _parse_report


DECK = [
    {"name": "Barbarians", "cost": 5}, {"name": "Cannon", "cost": 3},
    {"name": "Mega Minion", "cost": 3}, {"name": "Arrows", "cost": 3},
    {"name": "Goblin Cage", "cost": 4}, {"name": "Giant", "cost": 5},
    {"name": "Mini P.E.K.K.A", "cost": 4}, {"name": "Fireball", "cost": 4},
]


def report(*, age: float = 0.0, confidence: str = "high") -> dict:
    return {
        "captured_at": time.monotonic() - age,
        "battle_active": True,
        "elixir": 7,
        "hand": [
            {"slot": 2, "card": "Cannon", "confidence": "high", "playable": True},
        ],
        "enemy_troops": [],
        "battle_situation": "defend left",
        "recommendation": {"slot": 2, "card": "Cannon", "location": "left_bridge",
                           "reason": "Stop the incoming push.", "confidence": confidence},
        "errors": [],
    }


class RecommendationTests(unittest.TestCase):
    def setUp(self):
        self.state = MockStateProvider().get_game_state()
        self.state["hand"][1].update(name=None, cost=None, confidence=0.0, playable=True)

    def test_high_confidence_move_requires_local_agreement(self):
        spec, message = make_recommendation(report(), self.state, DECK)
        self.assertEqual(spec.card, "Cannon")
        self.assertEqual(spec.slot, 2)
        self.assertEqual(spec.location, "left_bridge")
        self.assertIn("current frame", message)

    def test_rejects_stale_uncertain_unavailable_and_unplayable_suggestions(self):
        self.assertIsNone(make_recommendation(report(age=9), self.state, DECK)[0])
        self.assertIsNone(make_recommendation(report(confidence="medium"), self.state, DECK)[0])
        low_elixir = dict(self.state, elixir=2)
        self.assertIsNone(make_recommendation(report(), low_elixir, DECK)[0])
        unplayable = dict(self.state, hand=[*self.state["hand"]])
        unplayable["hand"][1] = dict(unplayable["hand"][1], playable=False)
        self.assertIsNone(make_recommendation(report(), unplayable, DECK)[0])

    def test_report_parser_sanitizes_recommendation_fields(self):
        parsed = _parse_report(json.dumps(report()))
        self.assertEqual(parsed["recommendation"]["slot"], 2)
        self.assertEqual(parsed["hand"][1]["card"], "Cannon")
        self.assertEqual(len(parsed["hand"]), 4)
        self.assertIsNone(parsed["hand"][0]["card"])
        malformed = _parse_report(json.dumps({"recommendation": {"slot": [], "location": []}}))
        self.assertIsNone(malformed["recommendation"])

    def test_rejects_changed_hand_and_stale_local_frame(self):
        self.state["hand"][1].update(name="Fireball", cost=4, confidence=0.99)
        self.assertIsNone(make_recommendation(report(), self.state, DECK)[0])
        self.state["hand"][1].update(name="Cannon", cost=3, confidence=0.99)
        self.state["captured_at"] -= 2
        self.assertIsNone(make_recommendation(report(), self.state, DECK)[0])


if __name__ == "__main__":
    unittest.main()
