# Electron Windows build fix: no symlink privilege needed

## Standing instructions
1. Save this spec into the repo at `prompts/electron-win-build-fix-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Defect (owner live test, 2026-12-25, Windows PowerShell)
`npm run dist:win` fails extracting winCodeSign:
"Cannot create symbolic link : A required privilege is not held by
the client" for darwin libcrypto/libssl dylibs. electron-builder
25.1.8 / Electron 33.4.11. App itself packaged fine
(dist\win-unpacked created) — failure is code-sign tooling for an
unsigned build.

## Fix requirements
1. `electron/package.json` build config: unsigned by design —
   `win.signAndEditExecutable: false` and/or
   `CSC_IDENTITY_AUTO_DISCOVERY=false` baked into `dist:win` script
   (cross-platform env setting, e.g. cross-env or builder config —
   no manual env var for the user).
2. `author` field added (builder warned it is missing).
3. README build instructions: PowerShell-safe commands (separate
   lines, no `&&` — Windows PowerShell 5.1 rejects it), expected
   output `electron/dist/Retirement Portfolio Setup *.exe`,
   unsigned SmartScreen note stays.
4. Verify config by inspecting builder-effective-config in tests;
   full suite green. Builder cannot run Windows NSIS — owner
   rebuild is the acceptance test: `npm run dist:win` completes
   without admin/Developer Mode, installer installs, app launches,
   data first-run copy works, no token visible.

## Out of scope
- Code signing certificate, auto-update, macOS/Linux targets.

---

## Build summary (2026-12-25)

### Implemented
1. **Unsigned-by-design Electron build (`electron/package.json`, `electron/build_win.js`):**
   - Set `"signAndEditExecutable": false` under `build.win` in `electron/package.json` so `electron-builder` skips extracting `winCodeSign` (eliminating the Windows symlink-privilege error for darwin dylibs on standard accounts without admin/Developer Mode).
   - Added zero-dependency cross-platform wrapper `electron/build_win.js` wired to `"dist:win": "node build_win.js"`, baking `CSC_IDENTITY_AUTO_DISCOVERY="false"` into the build environment (no manual env var needed in PowerShell 5.1, cmd, or POSIX).
2. **Author metadata (`electron/package.json`):**
   - Added `"author": "Retirement Portfolio contributors"` to clear the missing-author builder warning.
3. **PowerShell-safe README instructions (`README.md`):**
   - Formatted the Windows build commands on separate lines (no `&&` — Windows PowerShell 5.1 safe), documented the expected output path `electron/dist/Retirement Portfolio Setup *.exe`, and retained the honest unsigned SmartScreen warning.

### Verification
- `node --check electron/build_win.js electron/main.js electron/preload.js electron/data_migration.js` — passed.
- `env -u DISPLAY python3 -m unittest tests/test_local_app_completion.py tests/test_drift_chart_gap.py tests/test_local_web_ui.py tests/test_drift_baseline.py tests/test_cash_balance.py tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -q` — **64/64 passed** (extended `test_electron_security_and_packaging_config` to assert `author`, `win.signAndEditExecutable is False`, `dist:win` → `build_win.js`, `CSC_IDENTITY_AUTO_DISCOVERY="false"`, expected installer path in README, and no `&&` in the PowerShell block).
- Owner rebuild on Windows (`npm run dist:win` without admin/Developer Mode) is the live acceptance test; stopped after push.
