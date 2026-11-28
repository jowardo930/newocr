"""Runs local Arabic→English translation off the GUI thread."""

from __future__ import annotations

import logging

from PySide6.QtCore import QThread, Signal

log = logging.getLogger(__name__)


class TranslationWorker(QThread):
    """Single-shot worker; keep a reference alive until ``finished`` fires."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(self, engine: object, text: str, parent: object | None = None) -> None:
        super().__init__(parent)
        self._engine = engine
        self._text = text

    def run(self) -> None:  # noqa: N802 - Qt override
        try:
            result = self._engine.translate(self._text)
        except Exception as exc:
            log.error("Translation worker failed: %s: %s", type(exc).__name__, exc)
            self.failed.emit(f"Translation failed: {type(exc).__name__}")
        else:
            self.succeeded.emit(result)
