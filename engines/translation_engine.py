"""Local Argos Translate Arabic→English engine.

The engine never downloads anything.  A package installed under
``models/translation`` is required; if it is missing or Argos returns an empty
result, the original text is returned unchanged.
"""

from __future__ import annotations

import functools
import json
import logging
import re
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Callable

from core.language_detector import has_arabic
from core.text_protection import is_intact, protect, restore

log = logging.getLogger(__name__)

SOURCE_LANG = "ar"
TARGET_LANG = "en"
Translator = Callable[[str], str]


@dataclass(frozen=True)
class TranslationResult:
    text: str
    translated: bool
    source: str
    elapsed_ms: int = 0
    error: str | None = None


class MissingModelError(RuntimeError):
    """Raised when the local ar→en Argos package is unavailable."""


class TranslationEngine:
    """Loads the local ar→en model once and translates on demand."""

    def __init__(
        self, models_root: Path, translator: Translator | None = None
    ) -> None:
        self.models_root = Path(models_root)
        self._translator = translator
        self._loaded = False

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def available(self) -> bool:
        if self._translator is not None:
            return True
        return translation_available(self.models_root)

    def ensure_loaded(self) -> Translator:
        """Return the loaded translator, creating it once if necessary."""
        if self._translator is not None:
            return self._translator
        if self._loaded:
            raise MissingModelError("Local ar→en translation model is not installed.")

        self._translator = self._make_argos_translator()
        self._loaded = True
        log.info("Argos ar→en translation model loaded from %s", self.models_root)
        return self._translator

    def translate(self, text: str) -> TranslationResult:
        """Translate Arabic text; always return usable text."""
        started = time.perf_counter()
        if not text.strip():
            return TranslationResult(text, False, "empty")
        if not has_arabic(text):
            return TranslationResult(text, False, "no-arabic")

        try:
            translator = self.ensure_loaded()
        except Exception as exc:
            log.warning("Translation unavailable: %s: %s", type(exc).__name__, exc)
            return self._failed(text, exc)

        protected = protect(text)
        try:
            translated = translator(protected.text)
        except Exception as exc:
            log.warning("Translation call failed: %s: %s", type(exc).__name__, exc)
            return self._failed(text, exc)

        if not translated.strip():
            return self._failed(text, RuntimeError("Translator returned empty text"))

        if protected.changed and not is_intact(translated, protected):
            # Placeholders were mangled; keeping the original is safer than
            # returning text with lost identifiers or numbers.
            return self._failed(text, RuntimeError("Protected tokens were lost"))

        result = _tidy(restore(translated, protected))
        elapsed = int((time.perf_counter() - started) * 1000)
        log.info(
            "Translated %d char(s) in %d ms (%s)",
            len(text),
            elapsed,
            "with protection" if protected.changed else "plain",
        )
        return TranslationResult(result, True, "ar-en", elapsed)

    @staticmethod
    def _failed(text: str, exc: Exception) -> TranslationResult:
        return TranslationResult(
            text=text,
            translated=False,
            source="original",
            error=f"{type(exc).__name__}: {exc}",
        )

    def _make_argos_translator(self) -> Translator:
        """Build a translator from the local Argos package only."""
        if not translation_available(self.models_root):
            raise MissingModelError(
                "Local ar→en translation package is missing from "
                f"{self.models_root / 'packages'}."
            )

        _configure_stanza_offline()

        import argostranslate.settings as argos_settings

        package_dir = self.models_root / "packages"
        # Argos 1.11 uses ``package_dirs`` (a list); only the bundled folder is
        # searched so the app never depends on user-global Argos packages.
        argos_settings.package_dirs = [package_dir]

        from argostranslate import translate as argos_translate

        languages = {lang.code: lang for lang in argos_translate.get_installed_languages()}
        source = languages.get(SOURCE_LANG)
        target = languages.get(TARGET_LANG)
        if source is None or target is None:
            raise MissingModelError(
                f"Argos language packages for {SOURCE_LANG}→{TARGET_LANG} are missing "
                f"from {package_dir}."
            )
        translation = source.get_translation(target)
        if translation is None:
            raise MissingModelError(
                f"No {SOURCE_LANG}→{TARGET_LANG} translation found in {package_dir}."
            )
        return translation.translate


def _configure_stanza_offline() -> None:
    """Force Argos' Stanza sentence splitter to use only local files.

    Argos 1.11 calls ``stanza.Pipeline(...)`` with the default download method,
    which tries to fetch ``resources_1.10.0.json`` from GitHub on first use.
    The bundled ``ar_en`` package already contains that file and the tokenize /
    mwt models, so a local-only pipeline is sufficient.  Patching the shared
    ``stanza.Pipeline`` entry point covers both Argos call sites without
    editing site-packages (which would not survive packaging).
    """
    try:
        import stanza
        from stanza.pipeline.core import DownloadMethod
    except Exception as exc:  # pragma: no cover - optional dependency issue
        log.debug("Stanza offline setup skipped: %s", exc)
        return

    original = stanza.Pipeline
    if getattr(original, "_quickocr_offline", False):
        return

    @functools.wraps(original)
    def local_only_pipeline(*args, **kwargs):
        kwargs.setdefault("download_method", DownloadMethod.NONE)
        return original(*args, **kwargs)

    local_only_pipeline._quickocr_offline = True  # type: ignore[attr-defined]
    stanza.Pipeline = local_only_pipeline
    log.debug("Stanza configured for local-only resources")


def translation_available(models_root: Path) -> bool:
    """Cheap filesystem check used by the dashboard before loading Argos.

    Package folder names are not stable (the official ar→en archive contains
    ``ar_en``), so metadata is the only reliable signal.  No Argos module is
    imported here, which keeps startup fast and side-effect free.
    """
    package_dir = Path(models_root) / "packages"
    if not package_dir.is_dir():
        return False
    for child in package_dir.iterdir():
        metadata = child / "metadata.json"
        if not (child.is_dir() and metadata.is_file()):
            continue
        try:
            data = json.loads(metadata.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if (
            data.get("type", "translate") == "translate"
            and data.get("from_code") == SOURCE_LANG
            and data.get("to_code") == TARGET_LANG
        ):
            return True
    return False


def _tidy(text: str) -> str:
    """Remove spaces before punctuation without changing words or digits."""
    result = re.sub(r"\s+([,.!?؛؟:])", r"\1", text)
    return result.strip()
