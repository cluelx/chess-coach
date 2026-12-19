# Windows static asset MIME fix — 2.2.2

The recipient's renderer received JavaScript source with Content-Type text/plain
and refused to execute it. Default StaticFiles inference can depend on Windows
registry MIME associations. WebStaticFiles now explicitly assigns types for JS,
MJS, CSS, HTML, JSON, SVG and WASM. The root HTML response also declares its type.
Authentication, CSP and X-Content-Type-Options: nosniff remain enabled.

Validation on 2026-12-19:

- `python -m pytest tests/test_static_files.py tests/test_desktop_release.py -q`: 20 passed.
- With mimetypes deliberately mapping .js to text/plain, the old StaticFiles
  returned text/plain; WebStaticFiles returned text/javascript. Regression checks
  cover every script referenced by index.html, CSS/JSON/SVG/HTML, HEAD, conditional
  requests (304), and absent assets (404).
- Full official `scripts/build-windows.ps1` build, using isolated build inputs
  under `D:/py/chess-projects/.chess-coach-mime-20261219`.
- ZIP verification: 733 entries; seed database integrity and content checks passed.
- Extracted the actual ZIP and launched its packaged EXE using
  `scripts/smoke_windows_mime.cjs`. Both a fresh ASCII profile and a fresh Chinese
  profile containing spaces passed. All 30 entry scripts returned HTTP 200,
  executable JavaScript MIME types and nosniff. Home, library, analysis board,
  settings and first-game course rendered; no captured page errors or MIME errors.
- All 102 distributable web assets matched source exactly.

Artifact: `desktop/dist/chess-coach-2.2.2-windows-x64-portable.zip`

Size: 649793988 bytes.

SHA-256: `f6c3ec33bd94e2555d7f14670007208355e4ae852f8859445777275e7c422a05`

Receipts, logs and screenshots: `D:/py/chess-projects/.chess-coach-mime-20261219`.
The recipient's computer itself was not available for retesting; the erroneous
host MIME configuration was reproduced in automated tests. No model login or
live model request was required for this fix.
