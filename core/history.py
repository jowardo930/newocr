"""Optional local history of extracted text.

History is off by default.  Only text, a timestamp and timing metadata are
stored — never screenshots or images.  Writes are atomic and the file is
quarantined if it becomes corrupt.  Entry contents are never logged.
"""

from __future__ import annotations

import json
import logging
import os
import tempfile
import threading
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from app import paths

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class HistoryEntry:
    timestamp: str
    text: str
    source: str
    elapsed_ms: int

    def to_dict(self) -> dict[str, object]:
        return {
            "timestamp": self.timestamp,
            "text": self.text,
            "source": self.source,
            "elapsed_ms": self.elapsed_ms,
        }

    @classmethod
    def from_dict(cls, raw: object) -> "HistoryEntry | None":
        if not isinstance(raw, dict):
            return None
        text = raw.get("text")
        if not isinstance(text, str) or not text:
            return None
        timestamp = raw.get("timestamp")
        if not isinstance(timestamp, str):
            timestamp = ""
        source = raw.get("source")
        if not isinstance(source, str):
            source = "ocr"
        elapsed = raw.get("elapsed_ms", 0)
        if isinstance(elapsed, bool) or not isinstance(elapsed, (int, float)):
            elapsed = 0
        return cls(timestamp, text, source, int(elapsed))


class HistoryStore:
    """Small JSON-backed store with a hard entry limit."""

    def __init__(self, path: Path | None = None, max_items: int = 100) -> None:
        self._path = Path(path) if path else paths.history_path()
        self._max_items = max(1, int(max_items))
        self._lock = threading.RLock()
        self._entries: list[HistoryEntry] = []
        self.load()

    @property
    def path(self) -> Path:
        return self._path

    @property
    def max_items(self) -> int:
        return self._max_items

    @max_items.setter
    def max_items(self, value: int) -> None:
        with self._lock:
            self._max_items = max(1, int(value))
            if len(self._entries) > self._max_items:
                self._entries = self._entries[-self._max_items :]
                self._write()

    @property
    def entries(self) -> list[HistoryEntry]:
        with self._lock:
            return list(self._entries)

    def load(self) -> list[HistoryEntry]:
        with self._lock:
            if not self._path.exists():
                self._entries = []
                return self.entries
            try:
                raw = json.loads(self._path.read_text(encoding="utf-8"))
            except (OSError, UnicodeError, json.JSONDecodeError) as exc:
                log.warning("History file unreadable (%s); starting fresh", type(exc).__name__)
                self._quarantine()
                self._entries = []
                return self.entries

            if not isinstance(raw, list):
                self._quarantine()
                self._entries = []
                return self.entries

            parsed = [entry for item in raw if (entry := HistoryEntry.from_dict(item))]
            self._entries = parsed[-self._max_items :]
            return self.entries

    def add(self, text: str, source: str = "ocr", elapsed_ms: int = 0) -> HistoryEntry | None:
        """Append one entry; returns None for empty text."""
        if not isinstance(text, str) or not text.strip():
            return None
        entry = HistoryEntry(
            timestamp=datetime.now().astimezone().isoformat(timespec="seconds"),
            text=text,
            source=source,
            elapsed_ms=max(0, int(elapsed_ms)),
        )
        with self._lock:
            self._entries.append(entry)
            if len(self._entries) > self._max_items:
                self._entries = self._entries[-self._max_items :]
            self._write()
        log.info("History entry added (%d char(s), source %s)", len(text), source)
        return entry

    def clear(self) -> None:
        with self._lock:
            self._entries = []
            self._write()
        log.info("History cleared")

    def _write(self) -> None:
        """Atomically write the current entries (caller holds the lock)."""
        payload = json.dumps(
            [entry.to_dict() for entry in self._entries],
            indent=2,
            ensure_ascii=False,
        )
        self._path.parent.mkdir(parents=True, exist_ok=True)
        tmp_name: str | None = None
        try:
            with tempfile.NamedTemporaryFile(
                "w",
                encoding="utf-8",
                dir=self._path.parent,
                prefix=".history-",
                suffix=".tmp",
                delete=False,
                newline="\n",
            ) as handle:
                tmp_name = handle.name
                handle.write(payload)
                handle.flush()
                os.fsync(handle.fileno())
            os.replace(tmp_name, self._path)
            tmp_name = None
        finally:
            if tmp_name:
                try:
                    os.unlink(tmp_name)
                except OSError:
                    pass

    def _quarantine(self) -> None:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        try:
            self._path.rename(self._path.with_name(f"history.corrupt-{stamp}.json"))
        except OSError:
            pass
