from __future__ import annotations

from dataclasses import dataclass, field
from types import SimpleNamespace

import pytest

from app import application
from app.application import QuickOCRApp
from app.config import AppSettings
from core.clipboard import CopyResult


@dataclass
class FakeResult:
    text: str
    elapsed_ms: int = 10
    lines: list = field(default_factory=list)
    low_confidence_count: int = 0
    strategy: str = "original"
    mean_confidence: float = 0.9


@pytest.fixture
def app_factory(monkeypatch):
    """Build a real app with a fake clipboard, then tear Qt resources down."""
    created: list[QuickOCRApp] = []

    def build(**settings):
        app = QuickOCRApp([])
        created.append(app)
        app.settings = AppSettings(**settings)
        calls: list[str] = []

        def fake_copy(text: str, automatic: bool = False) -> CopyResult:
            calls.append(text)
            return CopyResult(True)

        monkeypatch.setattr(application, "copy_text", fake_copy)
        return app, calls

    yield build
    for app in created:
        app.quit()


def test_automatic_copy_runs_once_after_success(app_factory) -> None:
    app, calls = app_factory()
    app._on_ocr_done(FakeResult("Employee Name: Ahmed"), 0)
    assert calls == ["Employee Name: Ahmed"]


def test_automatic_copy_can_be_disabled(app_factory) -> None:
    app, calls = app_factory(copy_to_clipboard=False)
    app._on_ocr_done(FakeResult("Employee Name: Ahmed"), 0)
    assert calls == []


def test_failed_ocr_never_copies(app_factory) -> None:
    app, calls = app_factory()
    app._on_ocr_failed("Capture failed")
    assert calls == []


def test_empty_result_never_copies(app_factory) -> None:
    app, calls = app_factory()
    app._on_ocr_done(FakeResult("   "), 0)
    assert calls == []


def test_translation_failure_still_copies_original(app_factory) -> None:
    app, calls = app_factory()
    app._pending_text = "الاسم: أحمد"
    app._on_translation_failed("model missing", "الاسم: أحمد", 10)
    assert calls == ["الاسم: أحمد"]


def test_manual_copy_uses_latest_result(app_factory) -> None:
    app, calls = app_factory(copy_to_clipboard=False)
    app.window.set_last_result("ID: 29801012345678")
    app._copy_last_result()
    assert calls == ["ID: 29801012345678"]


def test_arabic_words_are_not_translated(app_factory, monkeypatch) -> None:
    app, calls = app_factory()
    started: list[str] = []
    monkeypatch.setattr(app, "_start_translation", lambda text, ms: started.append(text))

    app._on_ocr_done(FakeResult("الاسم: أحمد"), 0)

    assert started == []
    assert calls == ["الاسم: أحمد"]


def test_mixed_arabic_words_and_number_are_not_translated(app_factory, monkeypatch) -> None:
    app, calls = app_factory()
    started: list[str] = []
    monkeypatch.setattr(app, "_start_translation", lambda text, ms: started.append(text))

    app._on_ocr_done(FakeResult("الاسم: أحمد\n٢٨٧٠٥١٦"), 0)

    assert started == []
    assert calls == ["الاسم: أحمد\n2870516"]


def test_arabic_number_only_goes_to_translation_step(app_factory, monkeypatch) -> None:
    app, calls = app_factory()
    started: list[str] = []
    monkeypatch.setattr(app, "_start_translation", lambda text, ms: started.append(text))

    app._on_ocr_done(FakeResult("٢٨٧٠٥١٦١٧٠٣٤٣٤"), 0)

    assert started == ["28705161703434"]
    assert calls == []  # copied only after the translation step finishes


def test_number_only_translation_completes_without_error(app_factory) -> None:
    app, calls = app_factory()
    app._pending_text = "28705161703434"

    app._on_translation_done(
        SimpleNamespace(text="28705161703434", translated=False, source="no-arabic"), 10
    )

    assert calls == ["28705161703434"]


def test_spaces_inside_national_id_are_removed_before_copy(app_factory, monkeypatch) -> None:
    app, calls = app_factory()

    def finish_numbers(text: str, ms: int) -> None:
        app._on_translation_done(
            SimpleNamespace(text=text, translated=False, source="no-arabic"), ms
        )

    monkeypatch.setattr(app, "_start_translation", finish_numbers)

    app._on_ocr_done(FakeResult("٢٨٧ ٠٥١٦ ١٧٠٣ ٤٣٤"), 0)

    assert calls == ["28705161703434"]


def test_desktop_toast_only_mirrors_success_and_error(app_factory, monkeypatch) -> None:
    app, _ = app_factory()
    shown: list[tuple[str, str]] = []
    monkeypatch.setattr(
        app.desktop_toast, "show_message", lambda msg, kind: shown.append((msg, kind))
    )

    app._show_desktop_toast("Recognized 1 line", "success")
    app._show_desktop_toast("Capture failed", "error")
    app._show_desktop_toast("Working", "busy")

    assert shown == [("Recognized 1 line", "success"), ("Capture failed", "error")]
