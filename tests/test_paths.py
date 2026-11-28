from __future__ import annotations

from app import paths


def test_default_paths_are_under_app_root() -> None:
    # The checkout folder can have any name on a different machine.
    assert (paths.app_root() / "main.py").is_file()
    assert (paths.app_root() / "app" / "config.py").is_file()
    assert paths.ocr_models_dir().parent == paths.models_dir()
    assert paths.translation_models_dir().parent == paths.models_dir()


def test_environment_overrides(monkeypatch, tmp_path) -> None:
    monkeypatch.setenv("QUICKOCR_DATA_DIR", str(tmp_path / "data"))
    monkeypatch.setenv("QUICKOCR_MODELS_DIR", str(tmp_path / "models"))

    assert paths.data_dir() == (tmp_path / "data").resolve()
    assert paths.config_path().parent == paths.data_dir()
    assert paths.models_dir() == (tmp_path / "models").resolve()
    assert paths.logs_dir().is_dir()


def test_portable_marker(monkeypatch) -> None:
    monkeypatch.delenv("QUICKOCR_DATA_DIR", raising=False)
    monkeypatch.delenv("QUICKOCR_PORTABLE", raising=False)
    monkeypatch.setattr(paths, "app_root", lambda: paths.Path("/tmp/quickocr"))
    monkeypatch.setattr(paths, "_local_appdata", lambda: paths.Path("/tmp/appdata"))
    monkeypatch.setattr(paths, "is_portable", lambda: True)

    assert paths.data_dir() == paths.Path("/tmp/quickocr/data")
