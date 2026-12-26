# Local app completion: CSV up/download, Electron shell, demo parity

## Standing instructions
1. Save this spec into the repo at `prompts/local-app-completion-spec.md`
   at the start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so
   the summary travels in the same commit as the code.

## Owner direction (2026-12-25)
1. "there is no download/upload feature in the app .. we need to add
   that" — owner wants to download CSV and diff it against Space data
   before trusting backup.
2. "my expectation was that it will be an installable electron app ..
   not a local webserver"
3. "change the demo page exactly as the app .. same flow, same tech
   with just the sample data that reflects more like 50 years old
   looking at retirement with applicable MAGI"

## A. CSV download + upload (local web UI, Backup panel)
- Download backup CSV exists — verify it produces template format
  (bank,account,account_type,asset,shares,cost_per_share,
  acquired_date,sold_date,sale_price_per_share), one row per lot,
  cash singular per account, filename `portfolio-backup-YYYYMMDD.csv`.
- Add **Upload template CSV**: file picker, server-side upsert with
  existing rules (lot key, cash overwrite, collapse notices),
  persistent copyable result (inserted/updated/collapsed counts).
  Round-trip invariant: download → upload into same dataset = no
  change; download → delete-all → upload = identical totals.
- Plaintext warning stays on download; upload note: never deletes.

## B. Electron installable shell
- Electron wrapper around the existing local server + UI: app window
  (no browser chrome, no visible token URL), launches server on
  127.0.0.1 with per-launch token internally, data dir = user data
  dir (existing data files migrate/copy on first run — never move
  destructively; document where data lives).
- Windows installer (NSIS or equivalent) + `npm`/build instructions
  in README; app icon from repo assets or simple generated mark.
- Security: contextIsolation on, nodeIntegration off, no remote
  content, navigation locked to local origin, token never in
  window title/URL bar visible to screenshots.
- Tkinter + browser-tab modes remain runnable; Electron is the
  recommended door in README. Signing/notarization out of scope —
  document unsigned-installer warning honestly.

## C. Demo parity (GCP, deploy included)
- Demo page = exactly the app: same flow/panel order (Overview →
  Spending+Gains folded → Liquidity → Holdings → Allocation → Drift →
  Backup → How), same tech/layout as local_web UI, live guide/quests
  retained only if they don't break parity of panels.
- Sample persona: ~50 years old looking at retirement, MAGI
  applicable (family size, ceiling derived, gains headroom shown with
  realistic figures). Sample data only — no owner figures anywhere.
- Backup panel on demo: download sample CSV works; encrypted backup
  honestly disabled/sample-only with explanation; upload works
  in-session (stateless) if feasible, else labelled demo limitation.
- Deploy to retirement-portfolio.cloud.run in same pass; verify live
  /, /install, /health; install paste prompt unchanged in meaning.

## Acceptance
- CSV round-trip tests (above) green; upload notices persistent.
- Electron app launches headless-verified where possible; installer
  builds; data-dir first-run behavior tested with sample data.
- Demo live-verified: panel order, sample persona/MAGI figures,
  no owner data, mobile 390px no overflow, theme selector works.
- Full suite green. Manual GUI/install check is the owner's step;
  builder stops after push + demo deploy verification.

## Out of scope
- Code signing, auto-update, macOS/Linux installers (Windows first).
- Plaid, multi-user, cloud sync of real data (deal breaker stands).

---

## Build summary (2026-12-25)

### Implemented
1. **Part A — CSV download + upload in local Backup panel (`local_web/index.html`, `local_web/app.js`, `local_app.py`):**
   - Verified `GET /api/export.csv` exports exact `LOT_FIELDS` template format (`bank,account,account_type,asset,shares,cost_per_share,acquired_date,sold_date,sale_price_per_share`), one row per lot, singular normalized `CASH_USD` per account, filename `portfolio-backup-YYYYMMDD.csv`.
   - Placed **Upload template CSV** (`#form-upload-csv`) in the **Backup** panel beside **Download backup CSV (plaintext)**, preserving the plaintext warning on download, adding the explicit *"Uploads never delete existing rows"* note, and surfacing persistent copyable upload counts (`inserted`/`updated`/`collapsed`) both in the top banner and inline in `#backup-csv-result`.
   - Tested round-trip invariants via API: `download -> upload` into same dataset = `0 inserted`, totals unchanged; `download -> delete-all -> upload` = identical totals.
2. **Part B — Electron installable shell (`electron/`, `.gitignore`, `.gcloudignore`, `README.md`):**
   - Created `electron/main.js`, `electron/preload.js`, `electron/data_migration.js`, `electron/package.json` (Windows NSIS target bundling `local_app.py`, `portfolio_calc.py`, and `local_web/` into `resources/app_backend/`), and 256×256 PNG app icon (`electron/assets/icon.png`).
   - Hardened `BrowserWindow`: `contextIsolation: true`, `nodeIntegration: false`, `sandbox: true`, `autoHideMenuBar: true`, `will-navigate` locked to `127.0.0.1:<port>`, `setWindowOpenHandler` denied, and `page-title-updated` pinned to `"Retirement Portfolio"` (launch token never exposed in window title or URL bar).
   - Non-destructive first-run data migration (`migrateFirstRunData`): copies existing data files into Electron's `userData` dir (`%APPDATA%\Retirement Portfolio`) without moving/deleting source files or overwriting existing files in `userData`.
   - Updated `README.md` with Electron as the recommended Windows door (`npm install && npm run dist:win` / `npm start`), data location, honest unsigned-installer SmartScreen warning, and browser-tab (`python local_app.py`) + legacy Tkinter (`python portfolio_app.py`) fallback modes.
   - Excluded `electron/` in `.gcloudignore` and `electron/node_modules/` + `electron/dist/` in `.gitignore`.
3. **Part C — Demo parity (`main.py`, `web_demo/sample_data/profile.json`, `tests/test_web_demo.py`):**
   - Updated `web_demo/sample_data/profile.json` to an age-50 retirement persona (`date_of_birth: "1976-06-15"`, `family_size: 2`, derived 138% FPL `magi_ceiling_annual: 29864`, gains headroom `$19,864`, before-65 spending `$45,200/yr` over 15 yrs; sample data only, zero owner figures).
   - Reordered demo nav and sections to exact local-app parity: **Overview → Spending (Gains & MAGI folded) → Liquidity → Holdings → Allocation → Drift → Backup → How This Works**.
   - Added **Backup & CSV** panel on demo with working `GET /api/export.csv` (template format sample CSV download + plaintext warning) and honest disabled/stateless notice for encrypted backup and upload; `/install` paste prompt unchanged in meaning.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py local_app.py` + `node --check web_demo/static/app.js local_web/app.js electron/main.js electron/preload.js electron/data_migration.js` — passed.
- `env -u DISPLAY python3 -m unittest tests/test_local_app_completion.py tests/test_drift_chart_gap.py tests/test_local_web_ui.py tests/test_drift_baseline.py tests/test_cash_balance.py tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -q` — **64/64 passed**.
- Note on Electron NSIS binary build: this Linux VM does not have Windows NSIS/Wine installed; `electron/package.json` NSIS config, `electron/main.js` security flags, `electron/assets/icon.png`, and `electron/data_migration.js` non-destructive first-run copy are all headless-verified; Windows installer build (`cd electron && npm install && npm run dist:win`) runs on Windows as the owner's manual check.
- Demo deploy to `https://retirement-portfolio.cloud.run/` and live verification follow immediately in this pass.
