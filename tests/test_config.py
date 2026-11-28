from __future__ import annotations

import json

from app.config import AppSettings, NotificationSettings, PreprocessingSettings, SettingsStore


def test_defaults_are_private_and_offline(tmp_path) -> None:
    settings = AppSettings()
    assert settings.save_history is False
    assert settings.copy_to_clipboard is True
    assert settings.translate_arabic is True
    assert settings.normalize_digits is True
    assert settings.hotkey == "Ctrl+Shift+O"
    assert settings.preprocessing.mode == "auto"


def test_round_trip_preserves_nested_settings(tmp_path) -> None:
    path = tmp_path / "config.json"
    store = SettingsStore(path)
    original = AppSettings(
        hotkey="Alt+Q",
        save_history=True,
        max_history_items=25,
        preprocessing=PreprocessingSettings(mode="custom", deskew=False),
        notifications=NotificationSettings(enabled=False, on_error=True),
    )

    store.set(original)
    loaded = SettingsStore(path).load()

    assert loaded == original
    assert json.loads(path.read_text(encoding="utf-8"))["hotkey"] == "Alt+Q"


def test_corrupt_file_is_quarantined_and_defaults_are_used(tmp_path) -> None:
    path = tmp_path / "config.json"
    path.write_text("{not json", encoding="utf-8")

    loaded = SettingsStore(path).load()

    assert loaded == AppSettings()
    assert list(tmp_path.glob("config.json.corrupt-*"))


def test_invalid_values_are_clamped(tmp_path) -> None:
    raw = {
        "hotkey": "",
        "ocr_model": "cloud-api",
        "min_confidence": 5,
        "max_history_items": -10,
        "save_history": "yes",
        "preprocessing": {"mode": "magic", "adaptive_threshold": "sometimes"},
    }
    parsed = AppSettings.from_dict(raw)

    assert parsed.hotkey == "Ctrl+Shift+O"
    assert parsed.ocr_model == "auto"
    assert parsed.min_confidence == 1.0
    assert parsed.max_history_items == 1
    assert parsed.save_history is False
    assert parsed.preprocessing.mode == "auto"
    assert parsed.preprocessing.adaptive_threshold == "auto"


def test_update_and_reset(tmp_path) -> None:
    path = tmp_path / "config.json"
    store = SettingsStore(path)
    store.update(save_history=True)
    assert store.settings.save_history is True

    store.reset()
    assert store.settings == AppSettings()
