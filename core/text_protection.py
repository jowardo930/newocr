"""Protect numbers and Latin tokens before Arabic→English translation.

Argos Translate is good at Arabic prose but can alter embedded identifiers,
IDs and English names.  We replace those spans with inert uppercase tokens for
the translation call and put the exact originals back afterwards.  Nothing is
guessed or reordered: the mapping is one-to-one.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

_TOKEN_RE = re.compile(r"[0-9٠-٩۰-۹]+|[A-Za-z][A-Za-z0-9._@/+-]*")
_TOKEN_PREFIX = "QOCRTOKEN"
_TOKEN_SUFFIX = "Z"


@dataclass(frozen=True)
class ProtectedText:
    text: str
    tokens: dict[str, str]

    @property
    def changed(self) -> bool:
        return bool(self.tokens)


def protect(text: str) -> ProtectedText:
    """Replace digit runs and Latin tokens with restore-safe placeholders."""
    tokens: dict[str, str] = {}

    def substitute(match: re.Match[str]) -> str:
        original = match.group(0)
        token = f"{_TOKEN_PREFIX}{len(tokens)}{_TOKEN_SUFFIX}"
        tokens[token] = original
        return token

    return ProtectedText(_TOKEN_RE.sub(substitute, text), tokens)


def restore(text: str, protected: ProtectedText) -> str:
    """Put the exact original spans back after translation."""
    result = text
    for token, original in protected.tokens.items():
        result = result.replace(token, original)
    return result


def is_intact(text: str, protected: ProtectedText) -> bool:
    """True when every placeholder survived translation."""
    return all(token in text for token in protected.tokens)
