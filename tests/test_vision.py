import unittest
from unittest.mock import patch

from vision.calibration import point_pixels, rect_pixels, validate_profile, TARGETS
from vision.state import get_game_state


class VisionContractTests(unittest.TestCase):
    def profile(self):
        return {"viewport_aspect_ratio": .5625, "cards": [[0, 0, 1, 1]] * 4,
                "targets": {name: [.5, .5] for name in TARGETS}}

    def test_normalized_coordinates(self):
        self.assertEqual(point_pixels([.5, .25], 720, 1280), [360, 320])
        self.assertEqual(rect_pixels([.1, .2, .5, .6], 100, 200), (10, 40, 50, 120))
        self.assertEqual(point_pixels([1.2, -0.1], 100, 100), [100, 0])

    def test_wrong_aspect_ratio_rejected(self):
        with self.assertRaises(ValueError):
            validate_profile(self.profile(), 1000, 1000)

    def test_oversized_overlapping_card_rois_and_opponent_targets_rejected(self):
        bad = self.profile()
        bad["cards"] = [[.1, .05, .9, .8]] * 4
        with self.assertRaises(ValueError):
            validate_profile(bad, 720, 1280)
        bad = self.profile()
        bad["targets"]["middle"] = [.5, .2]
        with self.assertRaises(ValueError):
            validate_profile(bad, 720, 1280)

    def test_state_contract_fails_closed_when_capture_unavailable(self):
        with patch("vision.capture.capture_selected", side_effect=RuntimeError("fixture: no visible game window")):
            state = get_game_state()
        self.assertEqual(len(state["hand"]), 4)
        self.assertFalse(state["battle_active"])
        self.assertIsNone(state["elixir"])
        self.assertTrue(state["errors"])

    def test_missing_card_and_elixir_are_unknown(self):
        from vision.cards import match_card
        import numpy as np
        self.assertEqual(match_card(np.zeros((10, 10, 3), dtype=np.uint8), [], "assets/cards"), (None, None, 0.0))


if __name__ == "__main__":
    unittest.main()
