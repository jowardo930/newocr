from __future__ import annotations

import uuid

from app.config import AppSettings, SettingsStore
from app.single_instance import SingleInstanceGuard
from ui.main_window import MainWindow


def test_main_window_builds_all_pages(qtbot) -> None:
    window = MainWindow(AppSettings())
    qtbot.addWidget(window)

    assert window.windowTitle() == "QuickOCR"
    assert not window.windowIcon().isNull()
    assert window._pages.count() == 3
    assert window._dashboard.result_text() == ""
    assert window._settings_page._hotkey_edit.keySequence().toString() == "Ctrl+Shift+O"


def test_settings_page_emits_updated_settings(qtbot, tmp_path) -> None:
    store = SettingsStore(tmp_path / "config.json")
    window = MainWindow(store.settings)
    qtbot.addWidget(window)

    with qtbot.waitSignal(window.settings_changed, timeout=2000) as signal:
        window._settings_page._history_check.setChecked(True)
        window._settings_page._on_save()

    assert signal.args[0].save_history is True


def test_last_result_helpers(qtbot) -> None:
    window = MainWindow(AppSettings())
    qtbot.addWidget(window)

    window.set_last_result("Name: Ahmed\nID: 29801012345678", 1234)
    assert window._dashboard.result_text().startswith("Name:")
    assert "1.23 s" in window._dashboard._timing.text()

    window._dashboard.clear_last_result()
    assert window._dashboard.result_text() == ""


def test_single_instance_forwards_activation(qtbot) -> None:
    key = f"QuickOCR-test-{uuid.uuid4().hex}"
    first = SingleInstanceGuard(key=key)
    assert first.acquire() is True

    with qtbot.waitSignal(first.activation_requested, timeout=2000):
        second = SingleInstanceGuard(key=key)
        assert second.acquire() is False

    first.release()
