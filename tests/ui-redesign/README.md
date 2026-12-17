# Private Academy V2: isolated QA

The harness uses the exact ZIP built from the commit under test. It never overlays static files into an old executable. It starts `python run.py` and the real Electron entry point, with separate data roots and new databases. Generated screenshots and receipts are written to `ACADEMY_QA/report`, not the source tree.

On Windows x64, build from the final branch using `pwsh -NoProfile -File scripts/build-windows.ps1`. Extract the ZIP under a dedicated external directory ending in `desktop/Chess Coach`; set the absolute paths below. The Python environment needs the application's development dependencies, including the media packages and Python Playwright for the older checks.

```powershell
$env:ACADEMY_QA = '<external test root>'
$env:ACADEMY_DESKTOP = Join-Path $env:ACADEMY_QA 'desktop/Chess Coach'
$env:ACADEMY_PYTHON = '<python.exe with development requirements>'
$env:QA_BROWSER = '<installed Chromium or Edge exe>'
npm ci --prefix tests/ui-redesign --ignore-scripts --no-audit --no-fund
node tests/ui-redesign/regression.cjs
node tests/ui-redesign/verify.cjs
```

Use `--web` or `--native` to select a runtime; `--only=navigation,lab` selects a subset. The suite labels synthetic provider events; local Stockfish, FENShot, Stage 1, FFmpeg, Whisper, and the stored media and learning flows are real. Browser-only legacy checks can run using `legacy.cjs`; their reports are separate from the maintained suite. Source and browser examples use only the dedicated fixture root, never an existing service.

Concept stability tests verify HTTP 200, actual distinct branch-depth profiles, rule evaluation and build-time source digests. Desktop appearance tests close the Electron process, launch with a fresh local port and renderer partition, and verify stored settings. Native IPC only accepts a validated CC2 code from trusted same-origin main pages.

## Real-model verification (explicit opt-in)

These commands send up to three real synthetic prompts per runtime to the account's DeepSeek provider and can consume quota. The app's primary route is CodeBuddy Agent SDK in both modes. Desktop remains SDK-only; no raw API key, model override, or shell CLI bypass is added. The isolated profile needs official SDK access and a valid CodeBuddy login. If login is unavailable, record it as a blocked test rather than substituting a mock.

```powershell
$env:ACADEMY_SDK_LOCAL = '<verified CodeBuddy SDK package directory>'
node tests/ui-redesign/real-coach.cjs --authorized-live --source-existing-login
node tests/ui-redesign/real-coach.cjs --native --authorized-live
```

The source option reuses the normal SDK account only; application data still goes to a dedicated QA profile. The native build may need its own login. To reuse a QA login after a rebuild, set `ACADEMY_LIVE_PROFILE` to the existing test profile carrying the harness marker, never a regular learner's profile. The script retains no credential in its result. It verifies actual response model, answer content on synthetic fixtures, NDJSON delta timing, same conversation, and FEN received from the analysis board. Do not commit or share the isolated login profile or raw developer logs. This application uses streamed NDJSON, not the text/event-stream transport.
