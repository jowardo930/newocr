"""Windows-friendly dark/light styling for Qt widgets."""

from __future__ import annotations

from PySide6.QtGui import QColor, QPalette
from PySide6.QtWidgets import QApplication

DARK = {
    "bg": "#0B1015",
    "sidebar": "#0E151C",
    "card": "#121B23",
    "card_alt": "#16222C",
    "border": "#1F2D39",
    "text": "#E8EEF4",
    "muted": "#8FA1B1",
    "accent": "#2DD4BF",
    "accent_hover": "#5EEAD4",
    "accent_pressed": "#14B8A6",
    "accent_text": "#06231F",
    "danger": "#F87171",
    "warning": "#FBBF24",
    "success": "#34D399",
}

LIGHT = {
    "bg": "#F3F6F8",
    "sidebar": "#E9EFF3",
    "card": "#FFFFFF",
    "card_alt": "#F7FAFB",
    "border": "#D7E0E7",
    "text": "#14202A",
    "muted": "#5C7080",
    "accent": "#0D9488",
    "accent_hover": "#0F766E",
    "accent_pressed": "#115E59",
    "accent_text": "#FFFFFF",
    "danger": "#DC2626",
    "warning": "#B45309",
    "success": "#059669",
}


def apply_theme(app: QApplication, theme: str = "dark") -> None:
    """Apply the Fusion palette plus the QuickOCR stylesheet."""
    palette_data = LIGHT if theme == "light" else DARK
    app.setStyle("Fusion")

    palette = QPalette()
    palette.setColor(QPalette.Window, QColor(palette_data["bg"]))
    palette.setColor(QPalette.WindowText, QColor(palette_data["text"]))
    palette.setColor(QPalette.Base, QColor(palette_data["card"]))
    palette.setColor(QPalette.AlternateBase, QColor(palette_data["card_alt"]))
    palette.setColor(QPalette.Text, QColor(palette_data["text"]))
    palette.setColor(QPalette.Button, QColor(palette_data["card_alt"]))
    palette.setColor(QPalette.ButtonText, QColor(palette_data["text"]))
    palette.setColor(QPalette.Highlight, QColor(palette_data["accent"]))
    palette.setColor(QPalette.HighlightedText, QColor(palette_data["accent_text"]))
    palette.setColor(QPalette.Disabled, QPalette.Text, QColor(palette_data["muted"]))
    palette.setColor(QPalette.Disabled, QPalette.ButtonText, QColor(palette_data["muted"]))
    palette.setColor(QPalette.ToolTipBase, QColor(palette_data["card"]))
    palette.setColor(QPalette.ToolTipText, QColor(palette_data["text"]))
    app.setPalette(palette)
    app.setStyleSheet(_stylesheet(palette_data))


def _stylesheet(c: dict[str, str]) -> str:
    return f"""
    QWidget {{
        font-family: "Segoe UI", "Segoe UI Variable Text", sans-serif;
        font-size: 14px;
        color: {c['text']};
    }}
    QWidget#Root {{ background: {c['bg']}; }}
    QMainWindow {{ background: {c['bg']}; }}

    QFrame#Sidebar {{
        background: {c['sidebar']};
        border: none;
        border-right: 1px solid {c['border']};
    }}
    QFrame#Card {{
        background: {c['card']};
        border: 1px solid {c['border']};
        border-radius: 12px;
    }}
    QFrame#Divider {{ background: {c['border']}; max-height: 1px; }}
    QFrame#Toast {{
        background: {c['card_alt']};
        border: 1px solid {c['border']};
        border-radius: 10px;
    }}

    QLabel#BrandTitle {{ font-size: 20px; font-weight: 700; letter-spacing: 0.3px; }}
    QLabel#BrandSubtitle, QLabel#Muted, QLabel#Footer {{
        color: {c['muted']}; font-size: 12px;
    }}
    QLabel#PageTitle {{ font-size: 28px; font-weight: 700; }}
    QLabel#PageSubtitle {{ color: {c['muted']}; font-size: 13px; }}
    QLabel#SectionTitle {{ font-size: 15px; font-weight: 600; }}
    QLabel#CardTitle {{ font-size: 13px; font-weight: 600; }}
    QLabel#CardValue {{ font-size: 20px; font-weight: 700; }}
    QLabel#ShortcutBadge {{
        background: {c['card_alt']};
        border: 1px solid {c['border']};
        border-radius: 6px;
        padding: 3px 8px;
        color: {c['muted']};
        font-size: 12px;
        font-weight: 600;
    }}
    QLabel#StatusPill {{
        background: {c['card_alt']};
        border: 1px solid {c['border']};
        border-radius: 12px;
        padding: 5px 12px;
        color: {c['muted']};
        font-size: 12px;
        font-weight: 600;
    }}

    QPushButton#NavButton {{
        background: transparent; border: none; border-radius: 8px;
        padding: 11px 14px; text-align: left; color: {c['muted']};
        font-size: 14px; font-weight: 500;
    }}
    QPushButton#NavButton:hover {{ background: {c['card_alt']}; color: {c['text']}; }}
    QPushButton#NavButton:checked {{
        background: {c['card_alt']};
        color: {c['accent']};
        border-left: 3px solid {c['accent']};
        padding-left: 11px;
        font-weight: 600;
    }}
    QPushButton#PrimaryButton {{
        background: {c['accent']}; color: {c['accent_text']};
        border: none; border-radius: 9px; padding: 12px 20px;
        font-size: 14px; font-weight: 700;
    }}
    QPushButton#PrimaryButton:hover {{ background: {c['accent_hover']}; }}
    QPushButton#PrimaryButton:pressed {{ background: {c['accent_pressed']}; }}
    QPushButton#PrimaryButton:disabled {{
        background: {c['card_alt']}; color: {c['muted']};
    }}
    QPushButton#SecondaryButton {{
        background: {c['card_alt']}; color: {c['text']};
        border: 1px solid {c['border']}; border-radius: 9px;
        padding: 10px 16px; font-weight: 600;
    }}
    QPushButton#SecondaryButton:hover {{ border-color: {c['accent']}; }}
    QPushButton#SecondaryButton:disabled {{ color: {c['muted']}; }}
    QPushButton#GhostButton {{
        background: transparent; border: none; border-radius: 6px;
        padding: 6px 10px; color: {c['muted']}; font-size: 12px;
    }}
    QPushButton#GhostButton:hover {{ background: {c['card_alt']}; color: {c['text']}; }}
    QPushButton#DangerButton {{
        background: transparent; border: 1px solid {c['border']};
        border-radius: 8px; padding: 8px 14px; color: {c['danger']};
    }}
    QPushButton#DangerButton:hover {{ border-color: {c['danger']}; }}

    QPlainTextEdit#LastResult, QTextEdit#HistoryText, QListWidget#HistoryList {{
        background: {c['bg']};
        border: 1px solid {c['border']};
        border-radius: 8px;
        padding: 8px;
        selection-background-color: {c['accent']};
        selection-color: {c['accent_text']};
    }}
    QListWidget#HistoryList::item {{ padding: 6px 8px; border-radius: 6px; }}
    QListWidget#HistoryList::item:selected {{ background: {c['card_alt']}; }}
    QLineEdit, QKeySequenceEdit, QComboBox, QSpinBox, QDoubleSpinBox {{
        background: {c['bg']};
        border: 1px solid {c['border']};
        border-radius: 7px;
        padding: 7px 10px;
        min-height: 22px;
    }}
    QLineEdit:focus, QKeySequenceEdit:focus, QComboBox:focus {{
        border-color: {c['accent']};
    }}
    QComboBox::drop-down {{ border: none; width: 24px; }}
    QComboBox QAbstractItemView {{
        background: {c['card']};
        border: 1px solid {c['border']};
        selection-background-color: {c['accent']};
        selection-color: {c['accent_text']};
    }}
    QCheckBox {{ spacing: 9px; padding: 3px 0; }}
    QSlider::groove:horizontal {{
        background: {c['border']}; height: 5px; border-radius: 3px;
    }}
    QSlider::handle:horizontal {{
        background: {c['accent']}; width: 16px; height: 16px;
        margin: -6px 0; border-radius: 8px;
    }}
    QScrollArea {{ background: transparent; border: none; }}
    QScrollBar:vertical {{ background: transparent; width: 10px; }}
    QScrollBar::handle:vertical {{ background: {c['border']}; border-radius: 5px; }}
    QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical {{ height: 0; }}
    QToolTip {{
        background: {c['card']}; color: {c['text']};
        border: 1px solid {c['border']}; padding: 5px;
    }}
    QMenu {{
        background: {c['card']}; color: {c['text']};
        border: 1px solid {c['border']};
    }}
    QMenu::item {{ padding: 7px 26px 7px 14px; }}
    QMenu::item:selected {{ background: {c['accent']}; color: {c['accent_text']}; }}
    QMenu::separator {{ height: 1px; background: {c['border']}; margin: 4px 8px; }}
    """
