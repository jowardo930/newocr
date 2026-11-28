from __future__ import annotations

import pytest
from PySide6.QtWidgets import QApplication

from core.hotkey_manager import (
    MOD_ALT,
    MOD_CONTROL,
    MOD_SHIFT,
    MOD_WIN,
    HotkeyManager,
    parse_hotkey,
)


def test_parse_common_shortcuts() -> None:
    spec = parse_hotkey("Ctrl+Shift+O")
    assert spec.modifiers & MOD_CONTROL
    assert spec.modifiers & MOD_SHIFT
    assert spec.virtual_key == 0x4F

    win = parse_hotkey("Win+Shift+S")
    assert win.modifiers & MOD_WIN
    assert win.modifiers & MOD_SHIFT
    assert win.virtual_key == 0x53


def test_parse_invalid_shortcuts() -> None:
    for value in ("", "O", "Ctrl+F1+F2"):
        with pytest.raises(ValueError):
            parse_hotkey(value)


def test_register_failure_is_graceful_and_activation_is_repeatable(qtbot) -> None:
    manager = HotkeyManager(QApplication.instance())
    try:
        ok, message = manager.register("Ctrl+Alt+Shift+K")
        assert isinstance(ok, bool)
        assert isinstance(message, str)
        if ok:
            assert manager.registered
            assert manager.display_text == "Ctrl+Alt+Shift+K"
            # Re-registering the same shortcut replaces it; it never duplicates.
            assert manager.register("Ctrl+Alt+Shift+K")[0]
        else:
            # Headless Qt hands out a fake HWND, so Windows rejects it.  The
            # important part is that failure is reported, not raised.
            assert not manager.registered
            assert message

        received = []
        manager.activated.connect(lambda: received.append(1))
        for _ in range(3):
            manager.activated.emit()
        assert len(received) == 3
    finally:
        manager.close()
    assert not manager.registered
