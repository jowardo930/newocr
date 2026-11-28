from __future__ import annotations

from core.language_detector import analyze, has_arabic, is_digit_only, normalize_script


def test_arabic_english_and_mixed_detection() -> None:
    assert normalize_script("الاسم: أحمد محمد") == "arabic"
    assert normalize_script("Employee Name: Ahmed Mohamed") == "latin"
    assert normalize_script("الاسم: Ahmed Mohamed") == "mixed"
    assert normalize_script("٢٩٨٠١٠١٢٣٤٥٦٧٨") == "digits"


def test_script_counts_include_arabic_indic_digits() -> None:
    stats = analyze("abc ١٢٣٤٥")
    assert stats.latin_letters == 3
    assert stats.digits == 5
    assert stats.total_letters == 3


def test_has_arabic_ignores_persian_digits() -> None:
    assert has_arabic("العنوان") is True
    assert has_arabic("۱۲۳۴۵") is False
    assert has_arabic("Address: Cairo") is False


def test_is_digit_only_accepts_number_captures() -> None:
    assert is_digit_only("٢٨٧٠٥١٦١٧٠٣٤٣٤") is True
    assert is_digit_only("۱۲۳۴۵") is True
    assert is_digit_only("28705161703434") is True
    assert is_digit_only("  ٢٨٧-٠٥١٦  ") is True  # separators are allowed


def test_is_digit_only_rejects_any_letters() -> None:
    assert is_digit_only("الاسم: أحمد") is False
    assert is_digit_only("ID: ٢٨٧٠٥١٦") is False
    assert is_digit_only("LN7270419") is False
    assert is_digit_only("الاسم: أحمد\n٢٨٧٠٥١٦") is False
    assert is_digit_only("hello") is False
