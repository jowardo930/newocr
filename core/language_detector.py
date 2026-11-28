"""Lightweight script detection used to choose OCR recognition passes.

This is deliberately dependency-free: it only inspects Unicode code points.
Stage 4 builds on it for translation decisions.
"""

from __future__ import annotations

from dataclasses import dataclass

ARABIC_RANGES = (
    (0x0600, 0x06FF),  # Arabic block (includes Arabic-Indic digits ٠-٩)
    (0x0750, 0x077F),  # Arabic Supplement
    (0x08A0, 0x08FF),  # Arabic Extended-A
    (0xFB50, 0xFDFF),  # Arabic Presentation Forms-A
    (0xFE70, 0xFEFF),  # Arabic Presentation Forms-B
)

PERSIAN_DIGITS = set("۰۱۲۳۴۵۶۷۸۹")
ARABIC_DIGITS = set("٠١٢٣٤٥٦٧٨٩")
WESTERN_DIGITS = set("0123456789")
ALL_DIGITS = ARABIC_DIGITS | PERSIAN_DIGITS | WESTERN_DIGITS


@dataclass(frozen=True)
class ScriptStats:
    arabic_letters: int = 0
    latin_letters: int = 0
    digits: int = 0
    other: int = 0
    total_letters: int = 0

    @property
    def arabic_ratio(self) -> float:
        return self.arabic_letters / self.total_letters if self.total_letters else 0.0

    @property
    def latin_ratio(self) -> float:
        return self.latin_letters / self.total_letters if self.total_letters else 0.0

    @property
    def script(self) -> str:
        """One of: arabic, latin, mixed, digits, unknown."""
        if self.total_letters == 0:
            return "digits" if self.digits else "unknown"
        if self.arabic_letters and self.latin_letters:
            return "mixed"
        if self.arabic_letters:
            return "arabic"
        if self.latin_letters:
            return "latin"
        return "unknown"

    @property
    def has_arabic(self) -> bool:
        return self.arabic_letters > 0


def _is_arabic_char(char: str) -> bool:
    code = ord(char)
    return any(start <= code <= end for start, end in ARABIC_RANGES)


def _is_latin_char(char: str) -> bool:
    code = ord(char)
    return (
        0x0041 <= code <= 0x005A
        or 0x0061 <= code <= 0x007A
        or 0x00C0 <= code <= 0x024F  # Latin-1 supplement + Extended-A/B
        or 0x1E00 <= code <= 0x1EFF
    )


def analyze(text: str) -> ScriptStats:
    """Count Arabic letters, Latin letters and digits in ``text``."""
    arabic = latin = digits = other = 0
    for char in text:
        if char in ALL_DIGITS:
            digits += 1
        elif _is_arabic_char(char):
            arabic += 1
        elif _is_latin_char(char):
            latin += 1
        else:
            other += 1
    return ScriptStats(
        arabic_letters=arabic,
        latin_letters=latin,
        digits=digits,
        other=other,
        total_letters=arabic + latin,
    )


def has_arabic(text: str) -> bool:
    """True when at least one Arabic *letter* is present.

    Arabic-Indic and Persian digits live inside the Arabic Unicode block, so
    they must be excluded explicitly.
    """
    return any(
        _is_arabic_char(char) and char not in ALL_DIGITS for char in text
    )


def is_digit_only(text: str) -> bool:
    """True for number-only captures (Arabic-Indic, Persian or Western).

    Whitespace, punctuation and separators are ignored; any letter — Arabic or
    Latin — disqualifies the text.  Used to restrict automatic translation to
    captures that contain nothing but a number.
    """
    stats = analyze(text)
    return stats.digits > 0 and stats.total_letters == 0


def normalize_script(text: str) -> str:
    """Return the coarse script label for a line of recognized text."""
    return analyze(text).script
