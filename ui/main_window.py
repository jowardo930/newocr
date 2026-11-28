"""Main QuickOCR window: dashboard, settings and history pages."""

from __future__ import annotations

from dataclasses import replace

from PySide6.QtCore import Qt, Signal
from PySide6.QtGui import QKeySequence
from PySide6.QtWidgets import (
    QButtonGroup,
    QCheckBox,
    QComboBox,
    QDoubleSpinBox,
    QFrame,
    QHBoxLayout,
    QKeySequenceEdit,
    QLabel,
    QListWidget,
    QMainWindow,
    QPlainTextEdit,
    QPushButton,
    QScrollArea,
    QSlider,
    QSpinBox,
    QSplitter,
    QStackedWidget,
    QTextEdit,
    QVBoxLayout,
    QWidget,
)

from app import paths
from app.config import (
    AppSettings,
    OCR_MODEL_CHOICES,
    PREPROCESSING_MODES,
    THEMES,
    THRESHOLD_MODES,
)
from ui.icons import app_icon
from ui.widgets import Card, InfoCard, NavButton, StatusIndicator, Toast

_OCR_MODEL_LABELS = {
    "auto": "Auto detect (Arabic + English)",
    "arabic_english": "Arabic + English (two passes)",
    "english": "English only",
}
_THEME_LABELS = {"dark": "Dark", "light": "Light"}


class DashboardPage(QWidget):
    capture_requested = Signal()
    open_settings_requested = Signal()
    copy_last_requested = Signal(str)
    clear_last_requested = Signal()

    def __init__(self, settings: AppSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self._last_text = ""
        layout = QVBoxLayout(self)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(20)

        header = QHBoxLayout()
        left = QVBoxLayout()
        left.setSpacing(4)
        title = QLabel("Dashboard")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Extract text from anywhere on your screen — completely offline.")
        subtitle.setObjectName("PageSubtitle")
        left.addWidget(title)
        left.addWidget(subtitle)
        header.addLayout(left, 1)
        self._pill = QLabel("●  Ready")
        self._pill.setObjectName("StatusPill")
        self._pill.setAlignment(Qt.AlignmentFlag.AlignCenter)
        header.addWidget(self._pill, 0, Qt.AlignmentFlag.AlignTop)
        layout.addLayout(header)

        cards = QHBoxLayout()
        cards.setSpacing(14)
        self._ocr_card = InfoCard("OCR engine", "Not loaded", "Loads on first capture")
        self._translation_card = InfoCard(
            "Translation", "Not loaded", "Local Argos model · ar → en"
        )
        self._hotkey_card = InfoCard("Global shortcut", settings.hotkey, "Works in any app")
        cards.addWidget(self._ocr_card, 1)
        cards.addWidget(self._translation_card, 1)
        cards.addWidget(self._hotkey_card, 1)
        layout.addLayout(cards)

        action = Card("Quick capture", "Select any region; the result is copied automatically.")
        action_row = QHBoxLayout()
        action_row.setSpacing(12)
        self._capture_button = QPushButton("Select area & copy text")
        self._capture_button.setObjectName("PrimaryButton")
        self._capture_button.setCursor(Qt.CursorShape.PointingHandCursor)
        self._capture_button.clicked.connect(self.capture_requested.emit)
        self._hotkey_badge = QLabel(settings.hotkey)
        self._hotkey_badge.setObjectName("ShortcutBadge")
        settings_button = QPushButton("Settings")
        settings_button.setObjectName("SecondaryButton")
        settings_button.clicked.connect(self.open_settings_requested.emit)
        action_row.addWidget(self._capture_button)
        action_row.addWidget(self._hotkey_badge)
        action_row.addStretch(1)
        action_row.addWidget(settings_button)
        action.add(action_row)
        layout.addWidget(action)

        result = Card("Last extracted text", "Nothing captured yet in this session.")
        toolbar = QHBoxLayout()
        self._result_meta = QLabel("0 characters · 0 lines")
        self._result_meta.setObjectName("Muted")
        self._copy_button = QPushButton("Copy")
        self._copy_button.setObjectName("GhostButton")
        self._copy_button.setEnabled(False)
        self._copy_button.clicked.connect(self._on_copy)
        clear_button = QPushButton("Clear")
        clear_button.setObjectName("GhostButton")
        clear_button.clicked.connect(self.clear_last_requested.emit)
        toolbar.addWidget(self._result_meta)
        toolbar.addStretch(1)
        toolbar.addWidget(self._copy_button)
        toolbar.addWidget(clear_button)
        result.add(toolbar)

        self._result_edit = QPlainTextEdit()
        self._result_edit.setObjectName("LastResult")
        self._result_edit.setReadOnly(True)
        self._result_edit.setPlaceholderText("Your extracted text will appear here.")
        self._result_edit.setMinimumHeight(190)
        result.add(self._result_edit, 1)

        self._timing = QLabel("Processing time: —")
        self._timing.setObjectName("Footer")
        result.add(self._timing)
        layout.addWidget(result, 1)

        privacy = QLabel("No network requests · no screenshots stored · history off by default")
        privacy.setObjectName("Footer")
        privacy.setAlignment(Qt.AlignmentFlag.AlignCenter)
        layout.addWidget(privacy)

    def _on_copy(self) -> None:
        if self._last_text:
            self.copy_last_requested.emit(self._last_text)

    def set_hotkey(self, hotkey: str) -> None:
        self._hotkey_card.set_value(hotkey)
        self._hotkey_badge.setText(hotkey)

    def set_engine_status(
        self,
        ocr_value: str,
        ocr_subtitle: str,
        translation_value: str,
        translation_subtitle: str,
        ocr_state: str = "ready",
        translation_state: str = "ready",
    ) -> None:
        self._ocr_card.set_value(ocr_value)
        self._ocr_card.set_subtitle(ocr_subtitle)
        self._ocr_card.set_state(ocr_state)
        self._translation_card.set_value(translation_value)
        self._translation_card.set_subtitle(translation_subtitle)
        self._translation_card.set_state(translation_state)

    def set_shortcut_state(self, state: str, subtitle: str) -> None:
        self._hotkey_card.set_state(state)
        self._hotkey_card.set_subtitle(subtitle)

    def set_busy(self, busy: bool) -> None:
        self._capture_button.setEnabled(not busy)
        self._pill.setText("●  Processing…" if busy else "●  Ready")

    def set_last_result(self, text: str, elapsed_ms: int | None = None) -> None:
        self._last_text = text
        self._result_edit.setPlainText(text)
        self._copy_button.setEnabled(bool(text))
        lines = text.count("\n") + 1 if text else 0
        self._result_meta.setText(f"{len(text)} characters · {lines} lines")
        if elapsed_ms is None:
            self._timing.setText("Processing time: —")
        else:
            self._timing.setText(f"Processing time: {elapsed_ms / 1000:.2f} s")

    def clear_last_result(self) -> None:
        self.set_last_result("")

    def copy_last_result(self) -> None:
        self._on_copy()

    def result_text(self) -> str:
        return self._last_text


class SettingsPage(QWidget):
    settings_saved = Signal(object)
    settings_reset = Signal()

    def __init__(self, settings: AppSettings, parent: QWidget | None = None):
        super().__init__(parent)
        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)

        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        page = QWidget()
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(18)

        title = QLabel("Settings")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Changes are saved locally. No account, telemetry or network access.")
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        # --- Shortcut -------------------------------------------------
        shortcut = Card("Keyboard shortcut", "Press any key combination while the field is focused.")
        shortcut_row = QHBoxLayout()
        self._hotkey_edit = QKeySequenceEdit()
        self._hotkey_edit.setMaximumWidth(260)
        shortcut_hint = QLabel(
            "Must work while another application is active. "
            "Ctrl+Shift+O avoids the Windows Snipping Tool shortcut."
        )
        shortcut_hint.setObjectName("Muted")
        shortcut_hint.setWordWrap(True)
        shortcut_row.addWidget(self._hotkey_edit)
        shortcut_row.addWidget(shortcut_hint, 1)
        shortcut.add(shortcut_row)
        layout.addWidget(shortcut)

        # --- Automation -----------------------------------------------
        automation = Card("Automation", "What happens after OCR succeeds.")
        self._copy_check = QCheckBox("Copy result to clipboard automatically")
        self._translate_check = QCheckBox("Translate Arabic text to English")
        self._digits_check = QCheckBox("Convert Arabic-Indic and Persian digits to Western digits")
        self._ocr_enabled_check = QCheckBox("Enable OCR (tray toggle)")
        self._start_minimized_check = QCheckBox("Start minimized to the system tray")
        for control in (
            self._copy_check,
            self._translate_check,
            self._digits_check,
            self._ocr_enabled_check,
            self._start_minimized_check,
        ):
            automation.add(control)
        layout.addWidget(automation)

        # --- OCR engine -----------------------------------------------
        ocr = Card("OCR engine", "Models are loaded once and kept in memory between captures.")
        self._model_combo = QComboBox()
        for key in OCR_MODEL_CHOICES:
            self._model_combo.addItem(_OCR_MODEL_LABELS[key], key)
        ocr.add(QLabel("Recognition model"))
        ocr.add(self._model_combo)

        confidence_row = QHBoxLayout()
        self._confidence_slider = QSlider(Qt.Orientation.Horizontal)
        self._confidence_slider.setRange(0, 90)
        self._confidence_value = QLabel("30%")
        confidence_row.addWidget(self._confidence_slider, 1)
        confidence_row.addWidget(self._confidence_value)
        ocr.add(QLabel("Flag text below this confidence"))
        ocr.add(confidence_row)

        self._preprocess_combo = QComboBox()
        for key in PREPROCESSING_MODES:
            self._preprocess_combo.addItem(key.capitalize(), key)
        ocr.add(QLabel("Image preprocessing"))
        ocr.add(self._preprocess_combo)

        self._upscale_check = QCheckBox("Upscale small text")
        self._deskew_check = QCheckBox("Deskew rotated text")
        self._contrast_check = QCheckBox("Improve contrast")
        self._denoise_check = QCheckBox("Reduce noise")
        self._sharpen_check = QCheckBox("Sharpen text")
        self._threshold_combo = QComboBox()
        for key in THRESHOLD_MODES:
            self._threshold_combo.addItem(key.capitalize(), key)
        for control in (
            self._upscale_check,
            self._deskew_check,
            self._contrast_check,
            self._denoise_check,
            self._sharpen_check,
        ):
            ocr.add(control)
        ocr.add(QLabel("Adaptive thresholding"))
        ocr.add(self._threshold_combo)
        layout.addWidget(ocr)

        # --- Notifications --------------------------------------------
        notifications = Card("Notifications", "Small pop-ups after each operation.")
        self._notify_check = QCheckBox("Show notifications")
        self._notify_success_check = QCheckBox("Notify on success")
        self._notify_error_check = QCheckBox("Notify on errors")
        self._notify_sound_check = QCheckBox("Play a system sound")
        for control in (
            self._notify_check,
            self._notify_success_check,
            self._notify_error_check,
            self._notify_sound_check,
        ):
            notifications.add(control)
        layout.addWidget(notifications)

        # --- Privacy ---------------------------------------------------
        privacy = Card("Privacy", "History is disabled by default. Screenshots are never saved.")
        self._history_check = QCheckBox("Save extracted text to local history")
        self._history_limit = QSpinBox()
        self._history_limit.setRange(1, 10000)
        limit_row = QHBoxLayout()
        limit_row.addWidget(QLabel("Maximum entries"))
        limit_row.addStretch(1)
        limit_row.addWidget(self._history_limit)
        privacy.add(self._history_check)
        privacy.add(limit_row)

        self._theme_combo = QComboBox()
        for key in THEMES:
            self._theme_combo.addItem(_THEME_LABELS[key], key)
        theme_row = QHBoxLayout()
        theme_row.addWidget(QLabel("Appearance"))
        theme_row.addStretch(1)
        theme_row.addWidget(self._theme_combo)
        privacy.add(theme_row)
        layout.addWidget(privacy)

        buttons = QHBoxLayout()
        save = QPushButton("Save settings")
        save.setObjectName("PrimaryButton")
        save.clicked.connect(self._on_save)
        reset = QPushButton("Restore defaults")
        reset.setObjectName("SecondaryButton")
        reset.clicked.connect(self.settings_reset.emit)
        buttons.addWidget(save)
        buttons.addWidget(reset)
        buttons.addStretch(1)
        self._status = QLabel("")
        self._status.setObjectName("Muted")
        buttons.addWidget(self._status)
        layout.addLayout(buttons)
        layout.addStretch(1)

        self._confidence_slider.valueChanged.connect(
            lambda value: self._confidence_value.setText(f"{value}%")
        )
        self._settings = settings
        self.load(settings)

    def load(self, settings: AppSettings) -> None:
        self._hotkey_edit.setKeySequence(
            QKeySequence.fromString(settings.hotkey, QKeySequence.SequenceFormat.PortableText)
        )
        self._copy_check.setChecked(settings.copy_to_clipboard)
        self._translate_check.setChecked(settings.translate_arabic)
        self._digits_check.setChecked(settings.normalize_digits)
        self._ocr_enabled_check.setChecked(settings.ocr_enabled)
        self._start_minimized_check.setChecked(settings.start_minimized)

        self._model_combo.setCurrentIndex(
            max(0, self._model_combo.findData(settings.ocr_model))
        )
        self._confidence_slider.setValue(round(settings.min_confidence * 100))
        preprocessor = settings.preprocessing
        self._preprocess_combo.setCurrentIndex(
            max(0, self._preprocess_combo.findData(preprocessor.mode))
        )
        self._upscale_check.setChecked(preprocessor.upscale_small_text)
        self._deskew_check.setChecked(preprocessor.deskew)
        self._contrast_check.setChecked(preprocessor.enhance_contrast)
        self._denoise_check.setChecked(preprocessor.denoise)
        self._sharpen_check.setChecked(preprocessor.sharpen)
        self._threshold_combo.setCurrentIndex(
            max(0, self._threshold_combo.findData(preprocessor.adaptive_threshold))
        )

        notify = settings.notifications
        self._notify_check.setChecked(notify.enabled)
        self._notify_success_check.setChecked(notify.on_success)
        self._notify_error_check.setChecked(notify.on_error)
        self._notify_sound_check.setChecked(notify.sound)

        self._history_check.setChecked(settings.save_history)
        self._history_limit.setValue(settings.max_history_items)
        self._theme_combo.setCurrentIndex(max(0, self._theme_combo.findData(settings.theme)))
        self._status.setText("")

    def _on_save(self) -> None:
        sequence = self._hotkey_edit.keySequence().toString(
            QKeySequence.SequenceFormat.PortableText
        )
        if not sequence or not any(
            token in sequence for token in ("Ctrl", "Alt", "Shift", "Meta", "Win")
        ):
            self._status.setText("Choose a shortcut with Ctrl, Alt, Shift or Win.")
            return

        from app.config import NotificationSettings, PreprocessingSettings

        updated = replace(
            self._current,
            hotkey=sequence,
            copy_to_clipboard=self._copy_check.isChecked(),
            translate_arabic=self._translate_check.isChecked(),
            normalize_digits=self._digits_check.isChecked(),
            ocr_enabled=self._ocr_enabled_check.isChecked(),
            start_minimized=self._start_minimized_check.isChecked(),
            ocr_model=self._model_combo.currentData(),
            min_confidence=self._confidence_slider.value() / 100.0,
            save_history=self._history_check.isChecked(),
            max_history_items=self._history_limit.value(),
            theme=self._theme_combo.currentData(),
            preprocessing=PreprocessingSettings(
                mode=self._preprocess_combo.currentData(),
                upscale_small_text=self._upscale_check.isChecked(),
                deskew=self._deskew_check.isChecked(),
                enhance_contrast=self._contrast_check.isChecked(),
                denoise=self._denoise_check.isChecked(),
                sharpen=self._sharpen_check.isChecked(),
                adaptive_threshold=self._threshold_combo.currentData(),
            ),
            notifications=NotificationSettings(
                enabled=self._notify_check.isChecked(),
                on_success=self._notify_success_check.isChecked(),
                on_error=self._notify_error_check.isChecked(),
                sound=self._notify_sound_check.isChecked(),
            ),
        )
        self._status.setText("Saved.")
        self.settings_saved.emit(updated)

    @property
    def _current(self) -> AppSettings:
        return self._settings

    def set_settings(self, settings: AppSettings) -> None:
        self._settings = settings
        self.load(settings)


class HistoryPage(QWidget):
    """Read-only view of the optional, text-only local history."""

    open_settings_requested = Signal()
    clear_requested = Signal()

    def __init__(self, parent: QWidget | None = None):
        super().__init__(parent)
        self._entries: list = []
        self._enabled = True

        outer = QVBoxLayout(self)
        outer.setContentsMargins(0, 0, 0, 0)
        scroll = QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(QFrame.Shape.NoFrame)
        outer.addWidget(scroll)

        page = QWidget()
        scroll.setWidget(page)
        layout = QVBoxLayout(page)
        layout.setContentsMargins(32, 28, 32, 28)
        layout.setSpacing(18)

        title = QLabel("History")
        title.setObjectName("PageTitle")
        subtitle = QLabel("Optional local record of extracted text — never screenshots.")
        subtitle.setObjectName("PageSubtitle")
        layout.addWidget(title)
        layout.addWidget(subtitle)

        controls = QHBoxLayout()
        controls.setSpacing(10)
        self._status = QLabel("History is off")
        self._status.setObjectName("Muted")
        controls.addWidget(self._status, 1)
        self._clear_button = QPushButton("Clear history")
        self._clear_button.setObjectName("DangerButton")
        self._clear_button.setEnabled(False)
        self._clear_button.clicked.connect(self.clear_requested.emit)
        controls.addWidget(self._clear_button)
        settings_button = QPushButton("Settings")
        settings_button.setObjectName("SecondaryButton")
        settings_button.clicked.connect(self.open_settings_requested.emit)
        controls.addWidget(settings_button)
        layout.addLayout(controls)

        split = QSplitter(Qt.Orientation.Horizontal)
        self._list = QListWidget()
        self._list.setObjectName("HistoryList")
        self._list.currentRowChanged.connect(self._show_current)
        self._detail = QTextEdit()
        self._detail.setObjectName("HistoryText")
        self._detail.setReadOnly(True)
        self._detail.setLineWrapMode(QTextEdit.LineWrapMode.WidgetWidth)
        split.addWidget(self._list)
        split.addWidget(self._detail)
        split.setStretchFactor(0, 1)
        split.setStretchFactor(1, 2)
        split.setChildrenCollapsible(False)

        card = Card("Saved entries")
        card.add(split)
        layout.addWidget(card, 1)
        self._show_placeholder()

    # -- history helpers ---------------------------------------------------

    @staticmethod
    def _format_timestamp(value: str) -> str:
        """Turn an ISO timestamp into a compact, readable label."""
        if not isinstance(value, str):
            return ""
        return value.replace("T", " ")[:16]

    def _show_placeholder(self) -> None:
        if not self._enabled:
            self._detail.setPlainText(
                "QuickOCR protects personal documents by default. Nothing is saved unless "
                "you enable history in Settings. Even then, only extracted text, a timestamp "
                "and timing metadata are stored."
            )
        else:
            self._detail.setPlainText("No saved entries yet. Extracted text will appear here.")

    def _show_current(self, row: int) -> None:
        display = list(reversed(self._entries))
        if row < 0 or row >= len(display):
            self._show_placeholder()
            return
        entry = display[row]
        header = (
            f"Time: {self._format_timestamp(getattr(entry, 'timestamp', ''))}\n"
            f"Source: {getattr(entry, 'source', 'ocr')}\n"
            f"Duration: {getattr(entry, 'elapsed_ms', 0)} ms"
        )
        self._detail.setPlainText(f"{header}\n\n{getattr(entry, 'text', '')}")

    def _render(self) -> None:
        """Rebuild the list from the stored entries (oldest first)."""
        self._list.blockSignals(True)
        self._list.clear()
        if self._enabled:
            for entry in reversed(self._entries):
                text = getattr(entry, "text", "")
                preview = text.splitlines()[0][:64] if text else ""
                label = f"{self._format_timestamp(getattr(entry, 'timestamp', ''))} · {preview}"
                self._list.addItem(label)
        self._list.blockSignals(False)
        self._clear_button.setEnabled(self._enabled and bool(self._entries))
        self._status.setText(
            f"{len(self._entries)} saved entry(s)"
            if self._enabled
            else "History is off — enable it in Settings"
        )
        if self._enabled and self._entries:
            self._list.setCurrentRow(0)
        else:
            self._show_placeholder()

    def set_entries(self, entries: list) -> None:
        """Replace the displayed entries (store order: oldest first)."""
        self._entries = list(entries)
        self._render()

    def set_enabled(self, enabled: bool) -> None:
        """Disable saving/viewing history without deleting existing entries."""
        self._enabled = bool(enabled)
        self._render()


class MainWindow(QMainWindow):
    capture_requested = Signal()
    copy_last_requested = Signal(str)
    history_clear_requested = Signal()
    settings_changed = Signal(object)
    minimized_to_tray = Signal()

    def __init__(self, settings: AppSettings, parent: QWidget | None = None):
        super().__init__(parent)
        self.settings = settings
        self._force_close = False
        self.setWindowTitle("QuickOCR")
        self.setWindowIcon(app_icon())
        self.setMinimumSize(980, 660)
        self.resize(1120, 760)

        root = QWidget()
        root.setObjectName("Root")
        self.setCentralWidget(root)
        root_layout = QHBoxLayout(root)
        root_layout.setContentsMargins(0, 0, 0, 0)
        root_layout.setSpacing(0)

        root_layout.addWidget(self._build_sidebar())

        self._pages = QStackedWidget()
        self._dashboard = DashboardPage(settings)
        self._settings_page = SettingsPage(settings)
        self._history_page = HistoryPage()
        self._pages.addWidget(self._dashboard)
        self._pages.addWidget(self._settings_page)
        self._pages.addWidget(self._history_page)
        root_layout.addWidget(self._pages, 1)

        self._toast = Toast(root)

        self._dashboard.capture_requested.connect(self.capture_requested.emit)
        self._dashboard.copy_last_requested.connect(self.copy_last_requested.emit)
        self._dashboard.open_settings_requested.connect(self._go_settings)
        self._dashboard.clear_last_requested.connect(self._dashboard.clear_last_result)
        self._settings_page.settings_saved.connect(self._on_settings_saved)
        self._settings_page.settings_reset.connect(self._on_settings_reset)
        self._history_page.open_settings_requested.connect(self._go_settings)
        self._history_page.clear_requested.connect(self.history_clear_requested.emit)
        self._nav_group.button(0).setChecked(True)
        self._pages.setCurrentIndex(0)

    def _build_sidebar(self) -> QWidget:
        sidebar = QWidget()
        sidebar.setObjectName("Sidebar")
        sidebar.setFixedWidth(236)
        layout = QVBoxLayout(sidebar)
        layout.setContentsMargins(18, 22, 14, 18)
        layout.setSpacing(6)

        brand = QHBoxLayout()
        brand.setSpacing(12)
        logo = QLabel()
        logo.setPixmap(app_icon().pixmap(42, 42))
        logo.setFixedSize(44, 44)
        brand.addWidget(logo)
        text = QVBoxLayout()
        text.setSpacing(0)
        name = QLabel("QuickOCR")
        name.setObjectName("BrandTitle")
        tagline = QLabel("Offline screen OCR")
        tagline.setObjectName("BrandSubtitle")
        text.addWidget(name)
        text.addWidget(tagline)
        brand.addLayout(text)
        layout.addLayout(brand)
        layout.addSpacing(18)

        self._nav_group = QButtonGroup(self)
        self._nav_group.setExclusive(True)
        for index, label in enumerate(("Dashboard", "Settings", "History")):
            button = NavButton(label)
            self._nav_group.addButton(button, index)
            layout.addWidget(button)
            button.toggled.connect(
                lambda checked, idx=index: checked and self._pages.setCurrentIndex(idx)
            )
        layout.addStretch(1)

        dot = StatusIndicator("ready")
        offline = QLabel("100% OFFLINE")
        offline.setObjectName("Muted")
        pill_row = QHBoxLayout()
        pill_row.addWidget(dot)
        pill_row.addWidget(offline)
        layout.addLayout(pill_row)
        version = QLabel(f"v{paths.APP_VERSION} · 100% local")
        version.setObjectName("Muted")
        layout.addWidget(version)
        return sidebar

    def _go_settings(self) -> None:
        self._nav_group.button(1).setChecked(True)

    def show_settings(self) -> None:
        self.show_window()
        self._go_settings()

    def show_history(self) -> None:
        self.show_window()
        self._nav_group.button(2).setChecked(True)

    def _on_settings_saved(self, settings: AppSettings) -> None:
        self.settings = settings
        self._dashboard.set_hotkey(settings.hotkey)
        self.settings_changed.emit(settings)
        self.show_toast("Settings saved", "ready")

    def _on_settings_reset(self) -> None:
        from app.config import AppSettings

        defaults = AppSettings()
        self._settings_page.set_settings(defaults)
        self.settings_changed.emit(defaults)
        self.show_toast("Defaults restored — click Save settings", "busy")

    def show_window(self) -> None:
        if self.isMinimized():
            self.showNormal()
        else:
            self.show()
        self.raise_()
        self.activateWindow()

    def set_hotkey(self, hotkey: str) -> None:
        self._dashboard.set_hotkey(hotkey)

    def set_settings(self, settings: AppSettings) -> None:
        self._settings_page.set_settings(settings)

    def set_busy(self, busy: bool) -> None:
        self._dashboard.set_busy(busy)

    def set_engine_status(self, *args, **kwargs) -> None:
        self._dashboard.set_engine_status(*args, **kwargs)

    def set_shortcut_state(self, state: str, subtitle: str) -> None:
        self._dashboard.set_shortcut_state(state, subtitle)

    def set_last_result(self, text: str, elapsed_ms: int | None = None) -> None:
        self._dashboard.set_last_result(text, elapsed_ms)

    def copy_last_result(self) -> None:
        self._dashboard.copy_last_result()

    def result_text(self) -> str:
        """Current dashboard result (used by diagnostics and smoke tests)."""
        return self._dashboard.result_text()

    def set_history_entries(self, entries: list) -> None:
        self._history_page.set_entries(entries)

    def set_history_enabled(self, enabled: bool) -> None:
        self._history_page.set_enabled(enabled)

    def show_toast(self, message: str, kind: str = "ready") -> None:
        self._toast.show_message(message, kind)

    def resizeEvent(self, event) -> None:  # noqa: N802 - Qt override
        super().resizeEvent(event)
        self._toast.reposition()

    def closeEvent(self, event) -> None:  # noqa: N802 - Qt override
        if self._force_close:
            event.accept()
            return
        event.ignore()
        self.hide()
        self.minimized_to_tray.emit()
