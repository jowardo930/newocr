"""Runs OCR off the GUI thread so the window never freezes."""

from __future__ import annotations

import logging

from PySide6.QtCore import QThread, Signal

from engines.paddle_ocr_engine import MissingModelError, PaddleOcrEngine

log = logging.getLogger(__name__)


class OcrWorker(QThread):
    """Single-shot worker; keep a reference alive until ``finished`` fires."""

    succeeded = Signal(object)
    failed = Signal(str)

    def __init__(
        self,
        engine: PaddleOcrEngine,
        image: object,
        preprocessing: object,
        ocr_model: str,
        min_confidence: float,
        parent: object | None = None,
    ) -> None:
        super().__init__(parent)
        self._engine = engine
        self._image = image
        self._preprocessing = preprocessing
        self._ocr_model = ocr_model
        self._min_confidence = float(min_confidence)

    def run(self) -> None:  # noqa: N802 - Qt override
        try:
            result = self._engine.recognize(
                self._image,
                self._preprocessing,
                ocr_model=self._ocr_model,
                min_confidence=self._min_confidence,
            )
        except MissingModelError as exc:
            log.error("OCR model check failed: %s", exc)
            self.failed.emit(str(exc))
        except Exception as exc:
            log.error("OCR worker failed: %s: %s", type(exc).__name__, exc)
            self.failed.emit(f"OCR failed: {type(exc).__name__}")
        else:
            self.succeeded.emit(result)
