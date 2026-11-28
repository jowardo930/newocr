from __future__ import annotations

from core.clipboard import copy_text


class FakeClipboard:
    """Minimal stand-in that records writes and can simulate a locked clipboard."""

    def __init__(self) -> None:
        self.text = "previous content"
        self.writes: list[str] = []
        self.fail = False

    def setText(self, value: str, mode: object) -> None:  # noqa: N802 - Qt name
        if self.fail:
            raise RuntimeError("clipboard locked")
        self.text = value
        self.writes.append(value)


def test_copy_text_writes_plain_text() -> None:
    board = FakeClipboard()
    result = copy_text("Name: Ahmed\nID: 29801012345678", board)
    assert result.ok
    assert board.writes == ["Name: Ahmed\nID: 29801012345678"]
    assert board.text == "Name: Ahmed\nID: 29801012345678"


def test_failed_copy_never_clears_previous_content() -> None:
    board = FakeClipboard()
    board.fail = True
    result = copy_text("new result", board)
    assert result.ok is False
    assert result.error
    assert board.writes == []
    assert board.text == "previous content"


def test_empty_text_is_never_copied() -> None:
    board = FakeClipboard()
    result = copy_text("   ", board)
    assert result.ok is False
    assert result.error == "empty"
    assert board.writes == []
    assert board.text == "previous content"
