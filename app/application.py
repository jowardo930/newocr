"""Application composition root: wires Qt, configuration, tray and workers."""

from __future__ import annotations

import logging
import time
from dataclasses import replace

from PySide6.QtCore import QCoreApplication, QObject, QRect, QTimer
from PySide6.QtWidgets import QApplication

from app import paths
from app.config import AppSettings, SettingsStore
from app.single_instance import SingleInstanceGuard
from core.clipboard import copy_text
from core.history import HistoryStore
from core.hotkey_manager import HotkeyManager
from core.language_detector import is_digit_only
from core.screen_capture import CaptureError, ScreenCapture
from core.selection_overlay import SelectionOverlay
from core.text_normalizer import normalize_digits, remove_spaces_between_digits
from engines.paddle_ocr_engine import PaddleOcrEngine, models_available
from engines.translation_engine import TranslationEngine, translation_available
from ui.desktop_toast import DesktopToast
from ui.main_window import MainWindow
from ui.notifications import NotificationCenter
from ui.theme import apply_theme
from ui.tray_manager import TrayManager
from workers.ocr_worker import OcrWorker
from workers.translation_worker import TranslationWorker

log = logging.getLogger(__name__)


class QuickOCRApp(QObject):
    """Owns the Qt application and the long-lived UI objects."""

    def __init__(self, argv: list[str], parent: QObject | None = None) -> None:
        super().__init__(parent)

        # Reuse an existing instance so the app can be embedded or tested.
        self.qapp = QApplication.instance() or QApplication(argv)
        self.qapp.setApplicationName(paths.APP_NAME)
        self.qapp.setApplicationDisplayName(paths.APP_NAME)
        self.qapp.setOrganizationName(paths.ORG_NAME)
        self.qapp.setApplicationVersion(paths.APP_VERSION)
        self.qapp.setQuitOnLastWindowClosed(False)

        paths.ensure_runtime_dirs()
        self.store = SettingsStore()
        self.settings: AppSettings = self.store.load()
        apply_theme(self.qapp, self.settings.theme)

        # Optional text-only history. Constructing it never writes a file;
        # entries are created only from successful final results.
        self.history = HistoryStore(paths.history_path(), self.settings.max_history_items)

        self.window = MainWindow(self.settings)
        self.tray = TrayManager(self.settings.hotkey, self.settings.ocr_enabled, self)
        self.notifications = NotificationCenter(self.store, self.tray, self)
        self.desktop_toast = DesktopToast()
        self.guard = SingleInstanceGuard(parent=self)

        self.hotkey = HotkeyManager(self.qapp, self)
        self.overlay = SelectionOverlay(self.qapp, self)
        self.capture = ScreenCapture()
        self.engine = PaddleOcrEngine(
            paths.ocr_models_dir(), min_confidence=self.settings.min_confidence
        )
        self.translation = TranslationEngine(paths.translation_models_dir())
        self._ocr_worker: OcrWorker | None = None
        self._translation_worker: TranslationWorker | None = None
        self._busy = False
        self._pending_text = ""
        self._pending_ms = 0
        self._ocr_value = "Standby"
        self._ocr_subtitle = "Loads on first capture"
        self._ocr_state = "idle"
        self.last_image = None

        self._wire_signals()
        self._set_initial_status()
        self._refresh_history()

    def _wire_signals(self) -> None:
        self.guard.activation_requested.connect(self.window.show_window)

        self.tray.show_window_requested.connect(self.window.show_window)
        self.tray.capture_requested.connect(self.start_capture)
        self.tray.open_settings_requested.connect(self.window.show_settings)
        self.tray.open_history_requested.connect(self.window.show_history)
        self.tray.ocr_toggle_requested.connect(self._set_ocr_enabled)
        self.tray.quit_requested.connect(self.quit)

        self.window.capture_requested.connect(self.start_capture)
        self.window.copy_last_requested.connect(self._copy_last_result)
        self.window.history_clear_requested.connect(self._clear_history)
        self.window.minimized_to_tray.connect(self._on_minimized)
        self.window.settings_changed.connect(self._apply_settings)
        self.notifications.toast_requested.connect(self.window.show_toast)
        self.notifications.toast_requested.connect(self._show_desktop_toast)

        self.hotkey.activated.connect(self.start_capture)
        self.overlay.region_selected.connect(self._capture_region)
        self.overlay.invalid_selection.connect(
            lambda: self.notifications.info("Selection too small — try again", level="busy")
        )
        self.overlay.cancelled.connect(self._on_selection_cancelled)

    def _show_desktop_toast(self, message: str, level: str) -> None:
        """Mirror only success/failure notifications as a desktop toast."""
        if level not in ("success", "error"):
            return
        self.desktop_toast.show_message(message, level)

    # -- status helpers ----------------------------------------------------

    def _translation_status(self) -> tuple[str, str, str]:
        if not self.settings.translate_arabic:
            return "Disabled", "Arabic translation is off", "idle"
        if self.translation.available:
            return "Standby", "Local Argos model · ar → en", "ready"
        return "Model missing", "Download: ar → en package", "error"

    def _set_status(
        self,
        ocr_value: str | None = None,
        ocr_subtitle: str | None = None,
        ocr_state: str | None = None,
        tr_value: str | None = None,
        tr_subtitle: str | None = None,
        tr_state: str | None = None,
    ) -> None:
        value, subtitle, state = self._translation_status()
        self.window.set_engine_status(
            self._ocr_value if ocr_value is None else ocr_value,
            self._ocr_subtitle if ocr_subtitle is None else ocr_subtitle,
            value if tr_value is None else tr_value,
            subtitle if tr_subtitle is None else tr_subtitle,
            ocr_state=self._ocr_state if ocr_state is None else ocr_state,
            translation_state=state if tr_state is None else tr_state,
        )

    def _set_initial_status(self) -> None:
        available, missing = models_available(paths.ocr_models_dir())
        if available:
            self._ocr_value = "Local models"
            self._ocr_subtitle = "PP-OCRv5 mobile · Arabic + English"
            self._ocr_state = "ready"
        else:
            self._ocr_value = "Models missing"
            self._ocr_subtitle = "Download: " + ", ".join(missing)
            self._ocr_state = "error"
        self._set_status()
        self.window.set_shortcut_state("idle", "Not registered yet")
        self.tray.set_tooltip("Standby")

    def run(self) -> int:
        if not self.guard.acquire():
            return 0
        self._register_hotkey(self.settings.hotkey)
        if not self.settings.start_minimized:
            self.window.show()
        else:
            self.notifications.info("QuickOCR is running in the tray")
        log.info("QuickOCR started")
        return self.qapp.exec()

    def quit(self) -> None:
        log.info("QuickOCR shutting down")
        # The first Argos/Stanza load can take ~11 s; do not tear down the
        # interpreter while a native model is still being used.
        for worker, timeout_ms in (
            (self._ocr_worker, 5000),
            (self._translation_worker, 30000),
        ):
            if worker is not None and worker.isRunning():
                worker.requestInterruption()
                worker.wait(timeout_ms)
        self.hotkey.close()
        self.overlay.stop()
        self.desktop_toast.hide()
        self.window._force_close = True
        self.window.close()
        self.tray.hide()
        self.guard.release()
        self.qapp.quit()

    # -- capture workflow --------------------------------------------------

    def start_capture(self) -> None:
        """Called by the hotkey, dashboard, and tray."""
        # Never let the transient toast appear in a screen selection.
        self.desktop_toast.hide()
        if not self.settings.ocr_enabled:
            self.notifications.error("OCR is disabled. Enable it from the tray menu.")
            return
        if self._busy or self.overlay.is_active:
            log.debug("Capture ignored: already busy or selecting")
            return
        try:
            self.overlay.start()
        except Exception as exc:  # defensive: never crash from a hotkey
            log.error("Could not show selection overlay: %s", type(exc).__name__)
            self.notifications.error("Could not show the selection overlay.")
            return
        self.tray.set_tooltip("Selecting screen area…")

    def _on_selection_cancelled(self) -> None:
        self.tray.set_tooltip("Ready")

    def _capture_region(self, rect: QRect) -> None:
        # Let Windows repaint the desktop before grabbing pixels.
        QCoreApplication.processEvents()
        QTimer.singleShot(80, lambda area=QRect(rect): self._do_capture(area))

    def _do_capture(self, rect: QRect) -> None:
        self._busy = True
        self.window.set_busy(True)
        self.tray.set_tooltip("Capturing…")
        started = time.perf_counter()
        try:
            image = self.capture.grab(rect)
        except CaptureError as exc:
            log.error("Capture failed: %s", exc)
            self.notifications.error(str(exc))
            self.tray.set_tooltip("Capture failed")
            self._release_busy()
            return
        except Exception as exc:  # pragma: no cover - defensive
            log.error("Unexpected capture failure: %s", type(exc).__name__)
            self.notifications.error("Screen capture failed unexpectedly.")
            self.tray.set_tooltip("Capture failed")
            self._release_busy()
            return

        capture_ms = int((time.perf_counter() - started) * 1000)
        height, width = image.shape[:2]
        self.last_image = image
        log.info("Captured region %dx%d in %d ms", width, height, capture_ms)
        self.tray.set_tooltip("Recognizing text…")
        self._start_ocr(image, capture_ms)

    def _start_ocr(self, image: object, capture_ms: int) -> None:
        worker = OcrWorker(
            self.engine,
            image,
            self.settings.preprocessing,
            self.settings.ocr_model,
            self.settings.min_confidence,
            self,
        )
        worker.succeeded.connect(
            lambda result, ms=capture_ms: self._on_ocr_done(result, ms)
        )
        worker.failed.connect(self._on_ocr_failed)
        worker.finished.connect(self._release_busy)
        self._ocr_worker = worker
        worker.start()

    def _on_ocr_done(self, result: object, capture_ms: int) -> None:
        raw_text = getattr(result, "text", "")
        # Decide from the raw OCR output: once digits are normalized the
        # original script is lost.  Only number-only captures go to the
        # translation step; Arabic words are deliberately left untranslated.
        numbers_only = is_digit_only(raw_text)
        text = normalize_digits(raw_text) if self.settings.normalize_digits else raw_text
        text = remove_spaces_between_digits(text)
        self._pending_text = text
        self._pending_ms = int(getattr(result, "elapsed_ms", 0))

        lines = len(getattr(result, "lines", []))
        low = int(getattr(result, "low_confidence_count", 0))
        strategy = getattr(result, "strategy", "original")
        confidence = float(getattr(result, "mean_confidence", 0.0))

        self._ocr_value = "Loaded"
        self._ocr_subtitle = f"PP-OCRv5 · {lines} line(s) · {strategy}"
        self._ocr_state = "ready"
        self._set_status()
        self.window.set_last_result(text, self._pending_ms)

        if not text.strip():
            self.notifications.info("No text recognized in that area", level="busy")
            return
        message = f"Recognized {lines} line(s) · {confidence:.0%} confidence"
        if low:
            message += f" · {low} low-confidence"
        self.notifications.success(message)
        log.info(
            "OCR complete in %d ms (capture %d ms, mean confidence %.3f)",
            self._pending_ms,
            capture_ms,
            confidence,
        )

        if self.settings.translate_arabic and numbers_only:
            self._start_translation(text, self._pending_ms)
        else:
            self._publish_final(text, self._pending_ms)

    def _on_ocr_failed(self, message: str) -> None:
        self.notifications.error(message)
        self.tray.set_tooltip("OCR failed")
        self._ocr_value = "Error"
        self._ocr_subtitle = message
        self._ocr_state = "error"
        self._set_status()

    # -- translation workflow ----------------------------------------------

    def _start_translation(self, text: str, ocr_ms: int) -> None:
        self.tray.set_tooltip("Translating…")
        self._set_status(tr_value="Working", tr_subtitle="Local ar → en", tr_state="busy")
        worker = TranslationWorker(self.translation, text, self)
        worker.succeeded.connect(
            lambda result, ms=ocr_ms: self._on_translation_done(result, ms)
        )
        worker.failed.connect(
            lambda message, original=text, ms=ocr_ms: self._on_translation_failed(
                message, original, ms
            )
        )
        worker.finished.connect(self._release_busy)
        self._translation_worker = worker
        worker.start()

    def _on_translation_done(self, result: object, ocr_ms: int) -> None:
        translated = bool(getattr(result, "translated", False))
        source = getattr(result, "source", "")
        original = self._pending_text
        if translated:
            final = getattr(result, "text", original)
            elapsed = int(getattr(result, "elapsed_ms", 0))
            self._set_status(
                tr_value="Local model",
                tr_subtitle=f"ar → en · {elapsed} ms",
                tr_state="ready",
            )
            self.notifications.success("Translated Arabic text to English")
            total_ms = ocr_ms + elapsed
            translated_source = "ar-en"
            log.info("Translation complete in %d ms", elapsed)
        elif source == "no-arabic":
            # Number-only capture: normalization already did the work.  This is
            # not a translation failure, so keep the text without an error.
            final = original
            self._set_status(
                tr_value="Not needed",
                tr_subtitle="Numbers only",
                tr_state="idle",
            )
            total_ms = ocr_ms
            translated_source = "ocr"
        else:
            final = original
            self._set_status(
                tr_value="Unavailable",
                tr_subtitle="Original text kept",
                tr_state="error",
            )
            self.notifications.info(
                "Translation unavailable — original text kept", level="busy"
            )
            total_ms = ocr_ms
            translated_source = "ocr"
        self._publish_final(final, total_ms, source=translated_source)

    def _on_translation_failed(self, message: str, original: str, ocr_ms: int) -> None:
        self.notifications.error(message)
        self._set_status(tr_value="Error", tr_subtitle=message, tr_state="error")
        self._publish_final(original, ocr_ms, source="ocr")

    # -- clipboard ---------------------------------------------------------

    def _publish_final(self, text: str, elapsed_ms: int, source: str = "ocr") -> None:
        """Show the final result, save history and copy once processing ended."""
        self.window.set_last_result(text, elapsed_ms)
        self.tray.set_tooltip("Ready")
        if self.settings.save_history and text.strip():
            # Text and metadata only; no screenshot is ever passed here.
            self.history.add(text, source=source, elapsed_ms=elapsed_ms)
            self._refresh_history()
        if self.settings.copy_to_clipboard:
            self._copy(text, automatic=True)

    def _refresh_history(self) -> None:
        self.window.set_history_enabled(self.settings.save_history)
        self.window.set_history_entries(self.history.entries)

    def _clear_history(self) -> None:
        self.history.clear()
        self._refresh_history()
        self.notifications.info("History cleared", level="busy")

    def _copy_last_result(self) -> None:
        """Explicit Copy button; works even when automatic copying is off."""
        self._copy(self.window.result_text(), automatic=False)

    def _copy(self, text: str, automatic: bool) -> None:
        if not text.strip():
            if not automatic:
                self.notifications.info("Nothing to copy", level="busy")
            return
        result = copy_text(text)
        if result.ok:
            self.notifications.success("Copied result to clipboard")
            log.info("Result copied to clipboard by %s step", "automatic" if automatic else "manual")
            return
        if result.error == "empty":
            return
        # A failed write never touches the previous clipboard content.
        self.notifications.error("Could not access the clipboard — previous content kept")

    def _release_busy(self) -> None:
        # Called from QThread.finished; only release when both stages are done.
        if self._ocr_worker is not None and self._ocr_worker.isRunning():
            return
        if self._translation_worker is not None and self._translation_worker.isRunning():
            return
        self._ocr_worker = None
        self._translation_worker = None
        self._busy = False
        self.window.set_busy(False)

    # -- settings / tray --------------------------------------------------

    def _register_hotkey(self, text: str) -> None:
        ok, message = self.hotkey.register(text)
        if ok:
            self.window.set_shortcut_state("ready", "Registered globally")
            self.tray.set_hotkey(text)
        else:
            self.window.set_shortcut_state("error", message)
            self.notifications.error(message)

    def _set_ocr_enabled(self, enabled: bool) -> None:
        self.settings = replace(self.settings, ocr_enabled=enabled)
        self.store.set(self.settings)
        self.tray.set_ocr_enabled(enabled)
        self.tray.set_tooltip("OCR enabled" if enabled else "OCR disabled")
        self.notifications.info(
            "OCR enabled" if enabled else "OCR disabled",
            level="ready" if enabled else "busy",
        )

    def _on_minimized(self) -> None:
        self.notifications.info("QuickOCR is still running in the system tray")

    def _apply_settings(self, settings: AppSettings) -> None:
        previous = self.settings
        self.settings = settings
        self.store.set(settings)
        self.history.max_items = settings.max_history_items
        self.window.settings = settings
        self.window.set_settings(settings)
        self.window.set_hotkey(settings.hotkey)
        self._refresh_history()
        self.engine.min_confidence = settings.min_confidence
        self.tray.set_ocr_enabled(settings.ocr_enabled)
        if previous.theme != settings.theme:
            apply_theme(self.qapp, settings.theme)
        self._register_hotkey(settings.hotkey)
        self.tray.set_tooltip("OCR enabled" if settings.ocr_enabled else "OCR disabled")
        self._set_status()
        log.info("Settings applied")
