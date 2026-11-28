# QuickOCR

Offline Windows screen OCR with Arabic/English recognition, Arabic→English
translation, and automatic clipboard copying.

**Current status: Stage 7 complete — all stages delivered.** QuickOCR is a
portable, fully offline Windows app: screen OCR (Arabic + English, including
vertically printed national-ID numbers), digit normalization, local
Arabic→English translation for number-only captures, automatic clipboard
copying, optional text-only history and a built-in offline verification mode.

---

## Requirements

- Windows 10/11, x64
- Python 3.11 (the only version supported by every dependency in the stack)
- Internet access **only** during setup/model download. Normal operation is offline.

Python 3.14 is not compatible with PaddlePaddle/PaddleOCR. Install 3.11 with:

```powershell
winget install --id Python.Python.3.11 --scope user
```

## Setup (PC 1 — development machine)

```powershell
cd C:\Path\To\newocr
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

One-time download of the local OCR models (requires internet):

```powershell
.\.venv\Scripts\python.exe tools/download_models.py
```

This fetches `PP-OCRv5_mobile_det`, `arabic_PP-OCRv5_mobile_rec` and
`en_PP-OCRv5_mobile_rec` into `models/ocr/`. If Hugging Face is blocked, PaddleX
falls back to its other official sources automatically; set
`$env:PADDLE_PDX_MODEL_SOURCE = "BOS"` to force one. Check the result with
`.\.venv\Scripts\python.exe tools/download_models.py --verify-only`.

One-time download of the offline Arabic→English translation package:

```powershell
.\.venv\Scripts\python.exe tools/download_translation.py
```

This extracts the official `ar→en` Argos model into
`models/translation/packages/ar_en`. The application never calls the Argos
package index at runtime. Check it with
`.\.venv\Scripts\python.exe tools/download_translation.py --verify-only`.

## Clone on another device

The repository contains **source only** (no venv, build output or models). On a
new Windows PC with Python 3.11 installed:

```powershell
git clone https://github.com/jowardo930/newocr.git
cd newocr
& "$env:LOCALAPPDATA\Programs\Python\Python311\python.exe" -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe tools/download_models.py
.\.venv\Scripts\python.exe tools/download_translation.py
.\.venv\Scripts\python.exe main.py --verify-offline
.\.venv\Scripts\python.exe main.py
```

The pip installs and the two model downloads need internet **once**. After
that, everything runs offline. If the target machine has no Python at all,
build the portable folder on the connected PC (`tools/build_portable.py`) and
copy the whole `dist\QuickOCR` folder instead — see Stage 7.

## Run QuickOCR

```powershell
.\.venv\Scripts\python.exe main.py
```

- The dashboard opens and the tray icon appears.
- Closing the window sends QuickOCR to the tray; use **Exit** in the tray menu
  to stop it.
- Settings are saved to `%LOCALAPPDATA%\QuickOCR\config.json`.
- Logs contain no extracted text: `%LOCALAPPDATA%\QuickOCR\logs\quickocr.log`.
- If enabled in Settings, text-only history is saved to
  `%LOCALAPPDATA%\QuickOCR\history.json`.

## Verify the development build (Stages 1–6)

```powershell
.\.venv\Scripts\python.exe -m pytest tests -q
```

Expected: `92 passed` for the current full suite. (The `pytest-qt`
timeout-disconnect warnings and the Paddle `ccache` warning are benign.)

Manual checks:

1. Dashboard shows OCR/Translation as *Standby*, the shortcut `Ctrl+Shift+O`,
   and an empty last-result area.
2. Tray menu contains Open, Capture text, Enable OCR, Settings, History, Exit.
3. Toggling **Enable OCR** persists across restarts.
4. Changing a setting in **Settings → Save settings** updates the dashboard
   shortcut badge and re-registers the hotkey immediately.
5. A second launch of `main.py` brings the existing window forward instead of
   creating a second tray icon.
6. Press **Ctrl+Shift+O** while another application is active: a dark overlay
   appears on every monitor. Drag a rectangle; its pixel dimensions are shown.
   Release to capture, or press **Esc** to cancel.
7. On release, the dashboard shows the final text and a status such as
   `PP-OCRv5 · 2 line(s) · auto`; Arabic-Indic/Persian digits are converted to
   Western digits and Arabic text is translated locally when the package is
   installed. The final text is copied to the clipboard automatically.
8. Repeating the shortcut while a capture or OCR pass is in progress is ignored
   (no duplicate overlay or worker).
9. If the model folders are missing, the dashboard shows *Models missing* and
   the capture reports a clear error without crashing.
10. **History** is empty until you enable *Save extracted text to local history*
    in Settings and click *Save settings*. New captures then appear newest
    first; selecting one shows the full text and timing metadata. *Clear
    history* erases the file contents. Turning history off stops new entries
    without deleting old ones — use Clear for that.

### Stage 2 technical checks

- Global hotkeys use `RegisterHotKey` through a hidden Qt window handle. The
  native `WM_HOTKEY` is observed by `QAbstractNativeEventFilter`; PySide6 passes
  the message as a `VoidPtr`, so its address is cast with `int(message)`.
- `tests/test_hotkey.py` runs headless: the offscreen platform supplies a fake
  HWND, so real registration is expected to fail there. The test asserts that
  failure is reported gracefully, while the repeated-activation signal path is
  always exercised.
- Real registration and the full hotkey → overlay chain were verified on this
  Windows machine by posting `WM_HOTKEY` to the hidden window: registration
  succeeded, the overlay activated on one monitor, and the process exited 0.
- Selection coordinates are mapped from Qt logical pixels to `mss` physical
  pixels per monitor (per-monitor DPI awareness is enabled in `main.py`).

### Stage 3 technical checks

- The OCR engine creates two local `PaddleOCR` pipelines once (Arabic and
  English recognizers sharing `PP-OCRv5_mobile_det`). Model folders are pinned
  explicitly, so nothing is downloaded at runtime.
- `enable_mkldnn=False` is required with PaddlePaddle 3.3.1: its bundled oneDNN
  cannot convert some PP-OCRv5 PIR attributes and inference fails otherwise.
- Each pipeline runs on a `QThread`; OCR results carry per-line text,
  confidence, bounding box and a `low_confidence` flag. Lines are ordered
  top-to-bottom, then left-to-right.
- Adaptive OpenCV preprocessing is applied only when image statistics warrant
  it. The original and enhanced variants are both recognized and the one with
  higher mean confidence wins.
- Per line, the Arabic or English recognizer is chosen using confidence plus
  script plausibility; recognized text and digits are never rewritten.
- Verified with synthetic English, Arabic, mixed and digit-only images:
  English lines scored ~99% with `29801012345678` preserved; Arabic-Indic and
  Western digit lines were read in their original script. Mixed-script synthetic
  glyphs remain model-limited, but the selected recognizer never discards a
  higher-confidence alternative for a clear script match.
- No recognized text is logged; only line count, confidence and timing are.

### Vertical national-ID handling (Stage 3 follow-up)

Some national-ID cards print the ID number vertically. Selecting only that
number gives PaddleOCR a column of glyphs, which was read as fragments such as
`٢٨١` and `٣٤ ٣٤` instead of the whole number. The engine now:

- Detects tall/narrow selections or vertical detection boxes and runs both 90°
  rotations as additional OCR candidates.
- Ranks candidates by useful text (line count + character count + confidence),
  not confidence alone, so a complete 14-digit ID beats a short, slightly more
  confident fragment.
- Pairs Arabic/English recognizer lines by bounding-box overlap rather than
  sorted index. One physical line can no longer appear twice — previously a
  correct Arabic ID and a garbled Latin reading of the same box were both kept.
- Scores digit-only lines against each other, so a garbled letter reading from
  the other recognizer cannot win simply because that recognizer adds a script
  bonus.

Verified against a real 441×673 ID-card image:

- Selecting only the vertical number: `٢٨١` + `٣٤ ٣٤` → the complete
  `٢٨٧٠٥١٦١٧٠٣٤٣٤` at ~97.6% confidence (`rot90-ccw` strategy).
- Full card: `rot90-ccw/auto`, 9 lines, ~88.5% mean confidence; the full ID is
  present exactly once and the duplicate garbled `PAVOITIVFEPE` line is gone.
- End-to-end pipeline: raw `٢٨٧٠٥١٦١٧٠٣٤٣٤` → normalized `28705161703434`,
  with the number surviving local Arabic→English translation unchanged.
- Six regression tests cover vertical-box detection, overlap ratios, rotation
  triggering, candidate ranking, same-box dedupe and a synthetic rotated-ID
  OCR pass. Full suite: `92 passed`, including the translation gate tests in
  `test_language_detector.py`, the digit-space cleanup tests in
  `test_text_normalizer.py` / `test_clipboard_flow.py` and the desktop-toast
  tests in `test_desktop_toast.py`.

### Stage 4 technical checks

- Digit normalization is a one-to-one character map (Arabic-Indic `٠-٩` and
  Persian `۰-۹` → `0-9`). It never reorders, regroups or guesses a number, so
  national-ID-like strings keep their exact digit sequence.
- Whitespace directly between two digits is removed before the result is
  published (e.g. `٢٨٧ ٠٥١٦ ١٧٠٣ ٤٣٤` → `28705161703434`), so a spacing
  artifact from OCR can never split a national ID. Words, punctuation and line
  breaks are preserved. This is pure text cleanup after recognition: the OCR
  and translation models are untouched, so recognition performance is
  unchanged.
- Before translation, digit runs and Latin tokens become inert placeholders;
  the exact originals are restored afterwards. If a placeholder is mangled or
  the translator returns empty text, the original recognized text is kept.
- Argos 1.11 discovers packages through `settings.package_dirs` (plural). The
  engine points that list only at `models/translation/packages`, so no
  user-global Argos package or network index is used.
- **Automatic translation is restricted to number-only captures.** The gate is
  decided from the raw OCR text (before digit normalization): the result must
  contain at least one digit and no letters at all. Arabic words and mixed
  text — including a full ID card with labels — are copied as recognized and
  are never translated automatically. Number-only captures go through the
  translation step, where digits are already protected, so the effect is the
  normalized number. The translation card shows *Not needed · Numbers only*
  rather than an error.
- Translation runs on a `QThread`; the busy state is held until both OCR and
  translation finish, and a missing package is reported as *Model missing*
  with the original text left untouched.
- The official `ar→en` package bundles its Stanza sentence splitter, so runtime
  translation is fully offline (see Stage 7 for the local-only patch). The first
  translation of a session takes a few seconds while that model loads; later
  calls take ~50–150 ms.
- Engine-level verification with the real local package confirmed
  `"الاسم: أحمد محمد"` → `"Name: Ahmed Mohamed"` and that digits/English tokens
  survive unchanged; with the package removed the original text is returned.
  This path remains available for manual use, but the automatic pipeline no
  longer sends Arabic words to it. Verified on the real ID image: the full card
  produced untranslated Arabic labels with normalized digits and no translation
  step, while a number-only crop entered the translation step.

### Stage 5 technical checks

- The final result is copied exactly once, after the last processing stage
  (OCR only, or OCR + translation). Intermediate OCR text is never copied.
- Automatic copying obeys *Copy result to clipboard automatically* (default
  on). The dashboard's Copy button works even when automatic copying is off.
- A failed capture, empty result or clipboard error never clears or overwrites
  the previous clipboard content; the user gets an error notification instead.
- Successful and failed processes also raise a small frameless desktop toast
  near the cursor. It auto-hides after ~2.6 s, never takes focus, and is hidden
  before a capture so it cannot appear in a selection. Informational/busy
  messages stay in the app only. This is presentation-only: the OCR/model
  pipeline and its performance are unchanged.
- If translation is unavailable, the usable original text is copied rather
  than nothing; clipboard contents and result text are never logged.
- Verified end to end: a synthetic Arabic capture produced
  `"Name Ahmad Muhammad\nID80104"` in both the dashboard and the system
  clipboard, with process exit 0.

### Stage 6 technical checks

- History is off by default (`save_history = false`). When enabled, only the
  final text plus `timestamp`, `source` (`ocr` or `ar-en`) and `elapsed_ms` are
  written to `history.json`; screenshots and logs never contain extracted text.
- The store writes atomically (temp file + `os.replace` + `fsync`), trims to
  `max_history_items` (default 100, range 1–10000), and quarantines a corrupt
  file as `history.corrupt-<timestamp>.json` instead of crashing.
- The History page shows entries newest first with a read-only detail pane;
  Clear is an explicit user action. Disabling history hides the list but keeps
  existing entries until the user clears them.
- History is saved only from the terminal success path — the same point where
  clipboard copy happens — so intermediate OCR text and failed captures are
  never recorded.
- Verified end to end with a synthetic Arabic capture and history enabled:
  one entry with source `ar-en`, text `"Name Ahmad Muhammad\nID80104"`, one row
  in the History UI, `history.json` present, clipboard identical, process exit 0.

## Stage 7 — portable build (PC 1)

Install the build tool once (requires internet):

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-build.txt
```

Build the portable folder:

```powershell
.\.venv\Scripts\python.exe tools/build_portable.py
```

Preflight runs first and checks Python 3.11, every runtime import (in the
correct Windows order), model completeness, resources, privacy defaults, and
the absence of network imports or text logging in application code.
Use `--console` while debugging and `--no-clean` to reuse the analysis cache.
The result:

```
dist\QuickOCR\
├── QuickOCR.exe
├── _internal\                 Python runtime, PySide6, Paddle, Argos, Stanza…
├── models\
│   ├── ocr\                   three local PP-OCRv5 model folders
│   └── translation\packages\ar_en\
├── portable.marker            keeps settings/logs/history beside the exe
├── data\                      created on first run
└── README-PORTABLE.txt
```

Copy the **whole** `dist\QuickOCR` folder to the offline machine or a USB
drive. Keep `QuickOCR.exe`, `_internal\` and `models\` together — models live
outside `_internal` so they are easy to inspect and replace. No Python
installation is needed on the target PC.

## Offline verification (PC 2)

With the network disabled, run:

```powershell
cd C:\Path\To\QuickOCR
.\QuickOCR.exe --verify-offline
```

This runs real local OCR on a synthetic digit image and a real local
Arabic→English translation. It writes `data\offline_check.txt`, prints the
same report, and exits with code 0 for `Overall: PASS` (1 for `FAIL`):

```
QuickOCR offline verification
OCR models: PASS (all present)
Translation package: PASS
OCR inference: PASS (1 line(s), 14 digit(s))
Local translation: PASS (ar-en)
Overall: PASS
```

The report contains only pass/fail metadata and counts — never recognized
text. Detailed diagnostics go to `data\logs\quickocr.log` (also text-free).
Afterwards, launch `QuickOCR.exe` normally: everything in *Run QuickOCR*
applies, except settings/logs/history live in `.\data\` rather than
`%LOCALAPPDATA%\QuickOCR\` because `portable.marker` is present.

### Stage 7 technical checks

- PyInstaller onedir keeps code/runtime in `_internal` and models beside the
  executable. `portable.marker` makes `paths.data_dir()` return `.\data`.
- PaddleOCR 3.7 asks PaddleX for the `ocr`/`ocr-core` extra when creating a
  pipeline; PaddleX validates it with `importlib.metadata`, and PyInstaller
  drops most `.dist-info` folders. The spec copies metadata for the six
  `ocr-core` dependencies (imagesize, opencv-contrib-python, pyclipper,
  pypdfium2, python-bidi, shapely) so inference works in the frozen bundle.
- Argos 1.11's Stanza sentence splitter defaults to downloading
  `resources_1.10.0.json` from GitHub. `TranslationEngine` wraps
  `stanza.Pipeline` once with `download_method=NONE`, so the bundled
  `resources.json` and tokenize/mwt models are the only sources used.
- Import order still matters on Windows: `paddleocr` must be imported before
  `paddle`/`torch`, otherwise `torch\lib\shm.dll` fails with WinError 127.
  Preflight imports in the same order as the application.
- Verified with `HTTP_PROXY`/`HTTPS_PROXY` pointed at a dead local port: the
  frozen executable reported all checks PASS with exit 0, and its log had no
  proxy or GitHub requests (only the benign Stanza mwt notice).

## Offline design rules (already enforced)

- No network calls in application code; Stanza is forced to local-only files.
- No cloud OCR/translation services.
- History disabled by default; no screenshots are ever saved.
- Recognized text is never written to the log or to the verification report.
  Argos and Stanza log their input paragraphs at INFO, so a handler-level
  privacy filter drops their low-severity records in `app/logging_setup.py`
  (independent of import order; covered by regression tests).
- All paths are local and overridable (`QUICKOCR_DATA_DIR`,
  `QUICKOCR_MODELS_DIR`, `QUICKOCR_PORTABLE`).

## Verified PaddleOCR facts (official documentation, before Stage 3)

- PaddleOCR 3.x API: `PaddleOCR(...)` and `ocr.predict(...)`; results expose
  `rec_texts`, `rec_scores`, `rec_polys`, `rec_boxes`.
- PP-OCRv5 models are still supported; PaddleOCR 3.7 defaults to PP-OCRv6.
- Official recognition models include:
  - `arabic_PP-OCRv5_mobile_rec` — Arabic letters and numbers.
  - `en_PP-OCRv5_mobile_rec` — English, spaces and handwriting.
  - `latin_PP-OCRv5_mobile_rec` — Latin-script languages and numbers.
- Model directories can be pinned with `text_detection_model_dir` /
  `text_recognition_model_dir`, which is how the portable build stays offline.

## Roadmap

| Stage | Content | Status |
| ----- | ------- | ------ |
| 1 | Structure, PySide6 app, tray icon | ✅ |
| 2 | Global hotkey, selection overlay, screen capture | ✅ |
| 3 | PaddleOCR integration, preprocessing | ✅ |
| 4 | Argos Translate, language detection, digit normalization | ✅ |
| 5 | Clipboard, notifications, error handling | ✅ |
| 6 | Settings polish and history | ✅ |
| 7 | PyInstaller portable build + offline verification | ✅ |
