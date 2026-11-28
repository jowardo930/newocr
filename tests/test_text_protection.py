from __future__ import annotations

from core.text_protection import is_intact, protect, restore


def test_digits_and_english_tokens_are_protected() -> None:
    protected = protect("الاسم: Ahmed Mohamed ٢٩٨٠١٠١٢٣٤٥٦٧٨")
    assert protected.changed
    assert "Ahmed" not in protected.text
    assert "٢٩٨" not in protected.text
    assert restore(protected.text, protected) == "الاسم: Ahmed Mohamed ٢٩٨٠١٠١٢٣٤٥٦٧٨"


def test_arabic_only_text_is_unchanged() -> None:
    protected = protect("الاسم أحمد محمد")
    assert protected.changed is False
    assert protected.text == "الاسم أحمد محمد"


def test_restoration_after_a_simulated_translation() -> None:
    protected = protect("ID: 29801012345678, الاسم: Ahmed")
    translated = f"The name: {protected.text}"
    assert is_intact(translated, protected)
    assert restore(translated, protected) == (
        "The name: ID: 29801012345678, الاسم: Ahmed"
    )


def test_missing_placeholder_is_detected() -> None:
    protected = protect("الاسم Ahmed ١٢٣")
    assert is_intact(protected.text, protected) is True
    assert is_intact("الاسم translated", protected) is False
