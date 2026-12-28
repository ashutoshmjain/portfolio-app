# Version 2 iteration 6 spec — installer crash hotfix

Standing instructions:
- Save this spec at `prompts/version2-iteration6-spec.md`.
- Append build summary BEFORE commit/push, same commit.
- Do not tag/release. Owner tags v2.0.0 after local test.
- Security/login is version 3. Do not build.

Evidence (owner screenshot 2026-12-28 09:32 PT):
Installed FI Math 2.0.0 crashes on launch with dialog
"A JavaScript error occurred in the main process":

    Uncaught Exception:
    Error: Cannot find module './external_links'
    Require stack:
    - C:\Users\ashut\AppData\Local\Programs\Retirement Portfolio\FI Math\resources\app.asar\main.js
        at Module._resolveFilename (node:internal/modules/cjs/loader:1232:15)
        at s._resolveFilename (node:electron/js2c/browser_init:2:124109)
        at Module._load (node:internal/modules/cjs/loader:1058:27)
        at c._load (node:electron/js2c/node_init:2:16955)
        at Module.require (node:internal/modules/cjs/loader:1318:19)
        at require (node:internal/modules/helpers:179:18)
        at Object.<anonymous> (C:\Users\ashut\AppData\Local\Programs\Retirement Portfolio\FI Math\resources\app.asar\main.js:15:50)
        at Module._compile (node:internal/modules/cjs/loader:1484:14)
        at Module._extensions..js (node:internal/modules/cjs/loader:1564:10)
        at Module.load (node:internal/modules/cjs/loader:1295:32) Iteration 5 added
electron/external_links.js and require() in main.js, but
electron/package.json build.files whitelist lists main.js,
preload.js, data_migration.js, engine_spawn.js,
assets/icon.png, package.json — external_links.js absent,
so electron-builder never packed it into app.asar. Unit
test imported the file from source tree, never from packed
asar, so suite stayed green while installer was broken.

## Fix

1. Add "external_links.js" to build.files in
   electron/package.json.
2. Audit every require() in electron/main.js and preload.js:
   each local module must be in build.files. Prefer a
   structural test over manual list: parse main.js/preload.js
   require('./...') targets, assert each is in build.files.
3. Test must fail on current package.json (missing
   external_links.js) and pass after fix. No silent skip.
4. If build_win.js or release workflow has its own file
   list, same audit there.

## Acceptance

- Full suite green, explicit PyYAML skip only.
- Owner rebuilds installer, installs over, app launches,
  sample templates link opens in system browser,
  Capacity ~$5,311,760 matching Space, data intact.

## Out of scope

- Security/login (v3), auto-log close, new features.

---

## Build Summary

- **Fix (`electron/package.json`):**
  - Added `"external_links.js"` to `build.files` alongside `main.js`, `preload.js`, `data_migration.js`, `engine_spawn.js`, `assets/icon.png`, and `package.json` so `electron-builder` packs it into `app.asar`.
- **Audit (`electron/main.js`, `electron/preload.js`, `electron/build_win.js`, `.github/workflows/release-windows.yml`):**
  - Audited every `require()` across `electron/`: `main.js` requires `./data_migration`, `./engine_spawn`, `./external_links`; `preload.js` requires only `"electron"`.
  - Confirmed `electron/build_win.js` and `.github/workflows/release-windows.yml` delegate Electron packaging to `electron-builder --win nsis` (reading `electron/package.json` `build.files`) with no separate Electron JS file whitelist.
- **Structural test (`tests/test_version2_iter6.py`):**
  - Added `TestElectronBuildFilesCompleteness.test_all_local_requires_in_main_and_preload_are_in_build_files`, which recursively parses every relative `require('./...')` starting from `electron/main.js` and `electron/preload.js` and asserts every resolved module exists on disk and is present in `electron/package.json` `build.files` (along with `main.js`, `preload.js`, `package.json`, and `win.icon`).
  - Verified TDD failure BEFORE editing `electron/package.json`: failed with `AssertionError: Lists differ: ['external_links.js'] != []`.
  - Verified PASS after adding `"external_links.js"` to `build.files`.
- **Full suite:** 16 headless test modules — **107 tests ran: 106 OK, 1 explicit skip** (`test_workflow_yaml_parse_with_pyyaml`, PyYAML not installed in base VM; zero silent skips). No git tag or GitHub release created.
