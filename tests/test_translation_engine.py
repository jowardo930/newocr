from __future__ import annotations

from pathlib import Path

from engines.translation_engine import TranslationEngine, translation_available


def test_english_only_text_is_not_translated() -> None:
    engine = TranslationEngine(Path("."), translator=lambda text: "SHOULD NOT RUN")
    result = engine.translate("Employee Name: Ahmed 29801012345678")
    assert result.translated is False
    assert result.text == "Employee Name: Ahmed 29801012345678"


def test_arabic_text_is_translated_with_protected_tokens_restored() -> None:
    def fake(text: str) -> str:
        return text.replace("الاسم", "The name").replace("أحمد", "Ahmed")

    engine = TranslationEngine(Path("."), translator=fake)
    source = "الاسم: أحمد ٢٩٨٠١٠١٢٣٤٥٦٧٨"
    result = engine.translate(source)
    assert result.translated is True
    assert result.text == "The name: Ahmed ٢٩٨٠١٠١٢٣٤٥٦٧٨"


def test_empty_translation_falls_back_to_original() -> None:
    engine = TranslationEngine(Path("."), translator=lambda text: "")
    source = "الاسم: أحمد"
    result = engine.translate(source)
    assert result.translated is False
    assert result.text == source
    assert result.error


def test_lost_protected_tokens_fall_back_to_original() -> None:
    engine = TranslationEngine(Path("."), translator=lambda text: "The name")
    source = "الاسم: Ahmed ٢٩٨٠"
    result = engine.translate(source)
    assert result.translated is False
    assert result.text == source


def test_missing_model_returns_original_instead_of_raising(tmp_path) -> None:
    engine = TranslationEngine(tmp_path)
    source = "الاسم: أحمد"
    result = engine.translate(source)
    assert result.translated is False
    assert result.text == source


def test_availability_reads_metadata_not_folder_name(tmp_path) -> None:
    package = tmp_path / "packages" / "ar_en"
    package.mkdir(parents=True)
    assert translation_available(tmp_path) is False

    # Installed Argos packages omit the "type" field and use a short folder name.
    (package / "metadata.json").write_text(
        '{"from_code": "ar", "to_code": "en"}', encoding="utf-8"
    )
    assert translation_available(tmp_path) is True
