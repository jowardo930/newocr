"""Offline inference engines used by QuickOCR."""

from .paddle_ocr_engine import OcrLine, OcrResult, PaddleOcrEngine
from .translation_engine import TranslationEngine, TranslationResult

__all__ = [
    "OcrLine",
    "OcrResult",
    "PaddleOcrEngine",
    "TranslationEngine",
    "TranslationResult",
]
