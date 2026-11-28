"""Deterministic text cleanup that never reorders or reinterprets content.

Digit normalization is a one-to-one character mapping.  It cannot change the
length, order or meaning of a number, so national-ID-like strings survive
intact regardless of the script their digits were rendered in.
"""

from __future__ import annotations

import re

ARABIC_INDIC_DIGITS = "٠١٢٣٤٥٦٧٨٩"
PERSIAN_DIGITS = "۰۱۲۳۴۵۶۷۸۹"
WESTERN_DIGITS = "0123456789"

_DIGIT_MAP = str.maketrans(
    {
        **{ord(src): dst for src, dst in zip(ARABIC_INDIC_DIGITS, WESTERN_DIGITS)},
        **{ord(src): dst for src, dst in zip(PERSIAN_DIGITS, WESTERN_DIGITS)},
    }
)

# Whitespace between two digits only (never newlines, never around words).
_DIGIT_GAP = re.compile(r"(?<=\d)[^\S\r\n]+(?=\d)")


def normalize_digits(text: str) -> str:
    """Convert Arabic-Indic and Persian digits to Western digits.

    Only digit code points are touched: letters, punctuation, whitespace and
    the relative order of every character are preserved exactly.
    """
    return text.translate(_DIGIT_MAP)


def has_non_western_digits(text: str) -> bool:
    """True when the text contains digits that normalization would change."""
    return any(char in ARABIC_INDIC_DIGITS or char in PERSIAN_DIGITS for char in text)


def remove_spaces_between_digits(text: str) -> str:
    """Join whitespace-separated digit fragments, e.g. ``٣٤ ٣٤`` → ``3434``.

    Only gaps directly between two digits are removed; words, punctuation and
    line breaks are left alone.  Works for Arabic-Indic, Persian and Western
    digits, including mixed runs, and never reorders a number.
    """
    return _DIGIT_GAP.sub("", text)
