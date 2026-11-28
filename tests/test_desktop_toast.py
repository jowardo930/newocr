"""The desktop toast is transient, small and never takes focus."""

from __future__ import annotations

from PySide6.QtCore import Qt

from ui.desktop_toast import DesktopToast


def test_toast_shows_message_and_hides_automatically(qtbot) -> None:
    toast = DesktopToast()
    qtbot.addWidget(toast)

    toast.show_message("Translated successfully", "success", duration_ms=30)

    assert toast.isVisible() is True
    assert toast._label.text() == "Translated successfully"
    assert toast._dot.state() == "success"
    assert toast.windowFlags() & Qt.WindowType.WindowStaysOnTopHint
    qtbot.waitUntil(lambda: not toast.isVisible(), timeout=1000)


def test_toast_uses_error_state(qtbot) -> None:
    toast = DesktopToast()
    qtbot.addWidget(toast)

    toast.show_message("OCR failed", "error", duration_ms=30)

    assert toast._dot.state() == "error"
    qtbot.waitUntil(lambda: not toast.isVisible(), timeout=1000)
