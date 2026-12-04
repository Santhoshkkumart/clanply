from unittest.mock import Mock, patch

import pytest

from core.executor import PyAutoGUIExecutor


def test_native_tap_has_settle_hold_and_release():
    mouse = Mock()
    pauses = []
    executor = PyAutoGUIExecutor(pause=pauses.append)
    with patch.dict('sys.modules', {'pyautogui': mouse}):
        executor._click(100, 200)
    assert [call[0] for call in mouse.method_calls] == ['moveTo', 'mouseDown', 'mouseUp']
    assert pauses == [0.05, 0.10]


def test_native_tap_releases_even_if_hold_fails():
    mouse = Mock()
    def pause(seconds):
        if seconds == 0.10:
            raise RuntimeError('interrupted')
    with patch.dict('sys.modules', {'pyautogui': mouse}):
        with pytest.raises(RuntimeError):
            PyAutoGUIExecutor(pause=pause)._click(100, 200)
    mouse.mouseUp.assert_called_once_with(button='left', _pause=False)
