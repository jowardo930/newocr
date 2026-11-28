"""Logging must never persist recognized text via noisy third-party loggers."""

from __future__ import annotations

import logging

from app.logging_setup import _TextPrivacyFilter


def _record(name: str, level: int, message: str) -> logging.LogRecord:
    return logging.LogRecord(name, level, __file__, 1, message, (), None)


def test_privacy_filter_drops_low_severity_library_text() -> None:
    privacy = _TextPrivacyFilter()
    assert privacy.filter(_record("argostranslate.utils", logging.INFO, "paragraphs: secret")) is False
    assert privacy.filter(_record("argostranslate", logging.DEBUG, "tokenized: secret")) is False
    assert privacy.filter(_record("stanza", logging.INFO, "sentences: secret")) is False


def test_privacy_filter_keeps_warnings_and_local_metadata() -> None:
    privacy = _TextPrivacyFilter()
    assert privacy.filter(_record("argostranslate.utils", logging.WARNING, "problem")) is True
    assert privacy.filter(_record("stanza", logging.ERROR, "failed")) is True
    assert privacy.filter(_record("engines.translation_engine", logging.INFO, "Translated 11 char(s)")) is True
    assert privacy.filter(_record("quickocr", logging.INFO, "verification completed")) is True
