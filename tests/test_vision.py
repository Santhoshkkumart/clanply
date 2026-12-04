import unittest
from unittest.mock import patch

from vision.calibration import point_pixels, rect_pixels, validate_profile, TARGETS
from vision.state import get_game_state
from vision.battle import detect_battle_active
from vision.elixir import detect_elixir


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

    def test_battle_detector_requires_timer_and_four_hand_slots(self):
        import cv2
        import numpy as np
        frame = np.zeros((1000, 600, 3), dtype=np.uint8)
        cv2.rectangle(frame, (500, 20), (595, 85), (40, 40, 40), -1)
        cv2.putText(frame, "2:25", (510, 70), cv2.FONT_HERSHEY_SIMPLEX, 1.2,
                    (255, 255, 255), 2)
        cards = [[.05 + i * .22, .82, .20 + i * .22, .97] for i in range(4)]
        for x1, y1, x2, y2 in cards:
            x1, y1, x2, y2 = round(x1*600), round(y1*1000), round(x2*600), round(y2*1000)
            cv2.rectangle(frame, (x1, y1), (x2, y2), (255, 255, 255), 2)
            cv2.line(frame, (x1+5, y1+5), (x2-5, y2-5), (255, 255, 255), 2)
        profile = {"cards": cards}
        self.assertTrue(detect_battle_active(frame, profile))
        self.assertFalse(detect_battle_active(np.zeros_like(frame), profile))

    def test_elixir_confidence_is_high_for_clear_empty_and_low_fill(self):
        import cv2
        import numpy as np
        empty = np.zeros((24, 300, 3), dtype=np.uint8)
        purple = np.zeros((24, 300, 3), dtype=np.uint8)
        cv2.rectangle(purple, (0, 0), (34, 23), (255, 0, 255), -1)
        self.assertGreaterEqual(detect_elixir(empty)[1], .85)
        value, confidence = detect_elixir(purple)
        self.assertEqual(value, 1)
        self.assertGreaterEqual(confidence, .85)


if __name__ == "__main__":
    unittest.main()
