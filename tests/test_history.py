from __future__ import annotations

import json

from core.history import HistoryStore

FIELDS = {"timestamp", "text", "source", "elapsed_ms"}


def test_add_persists_text_and_metadata_only(tmp_path) -> None:
    path = tmp_path / "history.json"
    store = HistoryStore(path)
    entry = store.add("Name: Ahmed", source="ar-en", elapsed_ms=42)

    assert entry is not None
    assert path.is_file()
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert len(saved) == 1
    assert set(saved[0]) == FIELDS
    assert saved[0]["text"] == "Name: Ahmed"
    assert saved[0]["source"] == "ar-en"
    assert saved[0]["elapsed_ms"] == 42
    assert "image" not in saved[0]


def test_empty_text_is_never_saved(tmp_path) -> None:
    path = tmp_path / "history.json"
    store = HistoryStore(path)
    assert store.add("   ") is None
    assert store.entries == []
    assert not path.exists()


def test_old_entries_are_trimmed(tmp_path) -> None:
    path = tmp_path / "history.json"
    store = HistoryStore(path, max_items=2)
    for index in range(3):
        store.add(f"result {index}")

    assert [entry.text for entry in store.entries] == ["result 1", "result 2"]
    reloaded = HistoryStore(path)
    assert [entry.text for entry in reloaded.entries] == ["result 1", "result 2"]


def test_lower_limit_trims_existing_entries(tmp_path) -> None:
    store = HistoryStore(tmp_path / "history.json", max_items=5)
    for index in range(4):
        store.add(f"result {index}")

    store.max_items = 2
    assert [entry.text for entry in store.entries] == ["result 2", "result 3"]
    assert store.max_items == 2


def test_clear_removes_all_entries(tmp_path) -> None:
    path = tmp_path / "history.json"
    store = HistoryStore(path)
    store.add("first")
    store.add("second")
    store.clear()

    assert store.entries == []
    assert json.loads(path.read_text(encoding="utf-8")) == []


def test_corrupt_file_is_quarantined(tmp_path) -> None:
    path = tmp_path / "history.json"
    path.write_text("{not valid json", encoding="utf-8")

    store = HistoryStore(path)
    assert store.entries == []
    assert list(tmp_path.glob("history.corrupt-*.json"))
    store.add("fresh")
    assert [entry.text for entry in store.entries] == ["fresh"]
