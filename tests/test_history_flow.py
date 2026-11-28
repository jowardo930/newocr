from __future__ import annotations

from dataclasses import dataclass, replace

import pytest

from app.application import QuickOCRApp
from app.config import AppSettings
from core.history import HistoryStore


@dataclass
class FakeTranslation:
    text: str
    translated: bool
    elapsed_ms: int = 15


@pytest.fixture
def app_factory(tmp_path):
    """Build a real app with an isolated history store, then tear Qt down."""
    created: list[QuickOCRApp] = []

    def build(**settings):
        app = QuickOCRApp([])
        created.append(app)
        app.settings = AppSettings(**settings)
        # tmp_path is unique per test, so the store starts empty without a write.
        app.history = HistoryStore(tmp_path / "history.json", app.settings.max_history_items)
        app._refresh_history()
        return app

    yield build
    for app in created:
        app.quit()


def test_history_is_disabled_by_default(app_factory) -> None:
    app = app_factory(copy_to_clipboard=False)
    app._publish_final("Name: Ahmed", 10)
    assert app.history.entries == []
    assert not app.history.path.exists()
    assert app.window._history_page._enabled is False


def test_enabled_history_saves_final_text(app_factory) -> None:
    app = app_factory(save_history=True, copy_to_clipboard=False)
    app._publish_final("Name: Ahmed", 25)
    entries = app.history.entries
    assert len(entries) == 1
    assert entries[0].text == "Name: Ahmed"
    assert entries[0].source == "ocr"
    assert entries[0].elapsed_ms == 25
    assert app.window._history_page._list.count() == 1


def test_translation_success_records_source(app_factory) -> None:
    app = app_factory(save_history=True, copy_to_clipboard=False)
    app._pending_text = "الاسم: أحمد"
    app._on_translation_done(FakeTranslation("Name: Ahmed", True), 10)
    entries = app.history.entries
    assert len(entries) == 1
    assert entries[0].text == "Name: Ahmed"
    assert entries[0].source == "ar-en"


def test_translation_failure_keeps_original_text(app_factory) -> None:
    app = app_factory(save_history=True, copy_to_clipboard=False)
    app._on_translation_failed("model missing", "الاسم: أحمد", 10)
    entries = app.history.entries
    assert len(entries) == 1
    assert entries[0].text == "الاسم: أحمد"
    assert entries[0].source == "ocr"


def test_clear_requested_from_ui(app_factory) -> None:
    app = app_factory(save_history=True, copy_to_clipboard=False)
    app._publish_final("first", 1)
    app._publish_final("second", 2)
    assert len(app.history.entries) == 2

    app.window.history_clear_requested.emit()
    assert app.history.entries == []
    assert app.window._history_page._list.count() == 0


def test_disabling_keeps_existing_entries_but_hides_them(app_factory) -> None:
    app = app_factory(save_history=True, copy_to_clipboard=False)
    app._publish_final("kept", 1)

    app._apply_settings(replace(app.settings, save_history=False, max_history_items=2))
    assert len(app.history.entries) == 1
    assert app.history.max_items == 2
    assert app.window._history_page._enabled is False
    assert app.window._history_page._list.count() == 0

    app._publish_final("not saved", 2)
    assert [entry.text for entry in app.history.entries] == ["kept"]
