# Electron: bundle Python engine (no user Python dependency)

## Standing instructions
1. Save this spec into the repo at `prompts/electron-bundled-engine-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Defect (owner live test, 2026-12-25)
Installer built and installed, app launch failed:
"Could not start local portfolio engine. Ensure Python 3 is installed
on PATH. Timed out waiting for local server." Electron spawns
`python` from PATH (`electron/main.js` resolvePythonExecutable);
owner's terminal Python works, Electron-spawned interpreter does not
(Store stub / different interpreter / missing cryptography), stderr
empty so dialog gave no diagnosis. An installable app must not
depend on user Python.

## Fix requirements
1. **Bundle engine:** PyInstaller (or equivalent) builds
   `local_app.py` + `portfolio_calc.py` + `local_web/` assets into
   `portfolio-engine.exe` (onefile or onedir — builder's call,
   document size/startup tradeoff); electron-builder `extraResources`
   ships it; Electron spawns bundled exe when packaged, falls back
   to `python local_app.py` only in dev (unpackaged) mode.
   `cryptography` and all runtime deps inside the bundle.
2. **Build pipeline:** `npm run dist:win` builds engine first
   (documented Python+PyInstaller dev prerequisite), then installer;
   PowerShell-safe README commands; engine build artifacts gitignored.
3. **Diagnostics:** engine stdout/stderr appended to
   `userData/engine.log` with timestamps; startup failure dialog
   shows log path + last ~10 lines, persistent/copyable; timeout
   message names what was spawned (bundled exe path).
4. **README:** installed app needs no Python; Python only for
   dev/browser/Tkinter modes. Unsigned SmartScreen note stays.
5. Tests: config assertions (extraResources, spawn resolution
   packaged vs dev, log path), full suite green. Builder cannot run
   Windows PyInstaller/NSIS — owner rebuild+install+launch is
   acceptance: app opens, data first-run copy, totals match,
   CSV download/upload, encrypted backup works from installed app.

## Out of scope
- Code signing, auto-update, macOS/Linux bundles.
- Rewriting engine in JS/TS.

---

## Build summary (2026-12-25)

### Implemented
1. **Bundled Python engine (`local_app.py`, `electron/build_win.js`, `electron/package.json`):**
   - `local_app.py`: resolves `STATIC_DIR` from `sys._MEIPASS / "local_web"` when frozen (`getattr(sys, "frozen", False)`), falling back to `HERE / "local_web"` in dev mode; adds `flush=True` on startup `print(...)` calls so redirected stdout never buffers and triggers false Electron startup timeouts on Windows.
   - `electron/build_win.js`: `npm run dist:win` runs PyInstaller (`--onedir --console --name portfolio-engine --paths <repo> --add-data "<repo>/local_web;local_web" --hidden-import cryptography --collect-all cryptography local_app.py`) to build `electron/engine_dist/portfolio-engine/portfolio-engine.exe` first, then runs `electron-builder --win nsis` with `CSC_IDENTITY_AUTO_DISCOVERY="false"`. Supports `--engine-only` for engine-only builds and prints clear `pip install -r requirements.txt pyinstaller` remediation if PyInstaller is missing.
   - **Tradeoff (`--onedir` vs `--onefile`):** Chose `--onedir` because it starts in ~0.4s (vs ~3–5s temp-directory extraction per launch for `--onefile`), avoids Windows Defender temp-extract false positives, and is transparent to the user inside an NSIS installer. Using `--console` with Electron's `windowsHide: true` preserves reliable stdout/stderr pipes on Windows without showing a console window.
   - `electron/package.json`: updated `extraResources` to ship `[{"from": "engine_dist/portfolio-engine", "to": "engine"}]` and added `engine_spawn.js` to `build.files`.
   - `.gitignore`: ignores `electron/engine_dist/` and `electron/engine_build/`.
2. **Packaged vs dev spawn + `engine.log` diagnostics (`electron/engine_spawn.js`, `electron/main.js`):**
   - `resolveEngineSpawn`: packaged mode spawns `<resourcesPath>/engine/portfolio-engine.exe` (never system Python); dev (unpackaged) mode falls back to `python local_app.py` (overridable via `PORTFOLIO_PYTHON`).
   - `startLocalServer`: passes `PYTHONUNBUFFERED=1`, appends all launcher/stdout/stderr lines with ISO timestamps to `userData/engine.log` with `token=<redacted>` redaction so the per-launch token is never written to disk, and bumps startup timeout to 20s for cold Defender scans.
   - Startup failure dialog (`showStartupFailureDialog`): uses `dialog.showMessageBoxSync` showing mode, exact spawned executable path, reason, `engine.log` path, and last 10 log lines, with a **Copy diagnostics** button (`clipboard.writeText`) and persistent confirmation.
3. **Documentation (`README.md`):**
   - States explicitly that **the installed app needs no Python**; Python 3 + PyInstaller are only needed to build the installer from source or run dev/browser-tab/Tkinter modes.
   - Keeps PowerShell 5.1-safe commands (separate lines, no `&&`), documents `%APPDATA%\Retirement Portfolio\engine.log`, and retains the unsigned SmartScreen note.
4. **Tests (`tests/test_local_app_completion.py`):**
   - Verified `extraResources` (`engine_dist/portfolio-engine` → `engine`), `build_win.js` PyInstaller + `--collect-all cryptography` + `local_web` + `CSC_IDENTITY_AUTO_DISCOVERY="false"`, `.gitignore` entries, and README copy.
   - Added `test_engine_spawn_resolution_and_diagnostics` (via Node) verifying packaged vs dev spawn resolution, `userData/engine.log` path, ISO timestamps, token redaction, 10-line tail, and startup error formatting naming `portfolio-engine.exe`.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py local_app.py`: pass.
- `node --check electron/main.js electron/preload.js electron/data_migration.js electron/engine_spawn.js electron/build_win.js local_web/app.js web_demo/static/app.js`: pass.
- Full headless suite (`tests/test_local_app_completion.py`, `test_drift_chart_gap.py`, `test_local_web_ui.py`, `test_drift_baseline.py`, `test_cash_balance.py`, `test_web_demo.py`, `test_rebalance_account.py`, `test_refresh_progress.py`): **65 tests ran, all OK**.
- Windows PyInstaller/NSIS build + install + launch awaits owner acceptance on Windows.

