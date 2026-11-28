from __future__ import annotations

from core.text_normalizer import (
    has_non_western_digits,
    normalize_digits,
    remove_spaces_between_digits,
)


def test_arabic_indic_digits_are_converted_in_place() -> None:
    assert normalize_digits("٢٩٨٠١٠١٢٣٤٥٦٧٨") == "29801012345678"


def test_persian_digits_are_converted_in_place() -> None:
    assert normalize_digits("۱۲۳۴۵۶۷۸۹۰") == "1234567890"


def test_mixed_text_preserves_letters_and_punctuation() -> None:
    source = "الاسم: أحمد ٢٩ - ID: 2980/۱۲٣#End"
    expected = "الاسم: أحمد 29 - ID: 2980/123#End"
    assert normalize_digits(source) == expected


def test_western_only_text_is_unchanged() -> None:
    text = "Employee 29801012345678, 25% — done."
    assert normalize_digits(text) == text


def test_detection_of_convertible_digits() -> None:
    assert has_non_western_digits("٩٨") is True
    assert has_non_western_digits("۹") is True
    assert has_non_western_digits("98") is False


def test_spaces_between_national_id_digits_are_removed() -> None:
    assert remove_spaces_between_digits("٣٤ ٣٤") == "٣٤٣٤"
    assert remove_spaces_between_digits("287 0516 1703 4") == "287051617034"
    assert remove_spaces_between_digits("٢٨٧ ٠٥١٦") == "٢٨٧٠٥١٦"
    assert remove_spaces_between_digits("12\u00a034\u200945") == "123445"


def test_spaces_around_words_and_line_breaks_are_preserved() -> None:
    assert remove_spaces_between_digits("الاسم: أحمد ٢٩") == "الاسم: أحمد ٢٩"
    assert remove_spaces_between_digits("ID 12 34\n56") == "ID 1234\n56"
    assert remove_spaces_between_digits("Employee 2980, 25% — done.") == "Employee 2980, 25% — done."
