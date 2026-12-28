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
