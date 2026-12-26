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
