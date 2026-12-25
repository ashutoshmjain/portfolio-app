# Windows app: local web UI (route 2) — retire Tkinter

## Standing instructions
1. Save this spec into the repo at `prompts/local-web-ui-spec.md` at the
   start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so the
   summary travels in the same commit as the code.

## Owner decision (2026-12-25)
"Go with route 2 .. I am done with Tkinter !" — the Space UI (React/
TypeScript, single scrolling page, sticky left nav with scrollspy) is the
flow he loves. Windows app gets the same flow via a local web UI.
Deterministic Python core (`portfolio_calc.py`) is unchanged in role:
all computation, lot/cash/baseline rules live there; the web layer only
renders and collects input. Separation of duties stands.

## Architecture
1. **Local server:** Python stdlib only (no new heavy deps; reuse the
   web demo's `ThreadingHTTPServer` pattern from `main.py`). Binds
   **127.0.0.1 only**, ephemeral or fixed-local port, prints/opens the
   URL. A per-launch random token in the URL gates every API call
   (localhost is not automatically private — other local processes and
   DNS-rebinding must not reach portfolio data). No external network
   calls except existing quote refresh (Yahoo) — same as today.
2. **Data stays local:** same files beside the app (`portfolio.csv`,
   `profile.json`, `drift_log.csv`, `prices_cache.json`,
   `accounts.json`), same encrypted backup format/passphrase flow,
   same template upload/download. Zero data migration: existing data
   dir opens as-is. Portfolio data/API keys never leave the machine —
   deal breaker, unchanged.
3. **Shell:** browser tab first (zero install). Electron/Tauri wrapper
   is a later, separate decision — do not build it in this pass.
   Tkinter entry point remains runnable during transition but is
   deprecated; removal is a follow-up spec after owner verification.

## UI — identical flow to the Space
Single scrolling page, sticky left nav (scrollspy, active state),
panels in this exact order:
1. Overview (net worth, KPI cards)
2. Spending (Gains Headroom & MAGI folded in, side by side wide /
   stacked narrow)
3. Liquidity by Bank & Account
4. Holdings & Home Value (editable; one summary row per ticker,
   expandable lots, sort ticker/Day %, avg purchase, "?" for unknown
   cost — same as Space)
5. Allocation vs STANDARD
6. Drift vs STANDARD
7. Backup (Drive folder reminder, last backup, encrypted backup run/
   restore with passphrase, plaintext CSV download with explicit
   not-encrypted warning)
8. How This Works (incl. setup-question model: family size and home
   address are one-time setup questions; MAGI ceiling derived from
   family size; home value live-searched/manual applied value)
- Theme Auto/Light/Dark selector + Refresh quotes in left nav.
- Mobile/narrow: nav collapses to top, no horizontal overflow,
  44px tap targets (demo v5 rules).
- Status/success/error messages persistent until dismissed, copyable.
  No toast-only errors.
- **Chart standard line fix (folded in):** standard = Jan-1 baseline
  point → today's standard total, one segment; actual = logged
  closes; no flat Jan–Oct segment, no stale logged standard totals.
  Drift unknown state per drift-baseline spec.
- Settings: no Settings panel. Setup values (family size/MAGI ceiling,
  other income, realized gains, home address/applied value, SS,
  thresholds) edited via a setup section inside How This Works or a
  modal from the nav — builder's call, document it; values persist in
  `profile.json` exactly as today.

## API surface (JSON, token-gated)
- GET dashboard (computed views from portfolio_calc — one source of
  truth, no JS recomputation of money math)
- POST holding add/update/delete (cash-balance rule enforced server-
  side), account add, home applied value, setup values
- POST refresh quotes; POST upload template CSV (upsert rules server-
  side, collapse notices returned); GET template/backup CSV download
- POST backup run/restore (passphrase in request body over localhost
  only, never stored/logged), drift baseline seed
- Every write returns the recomputed dashboard + persistent message.

## Acceptance
- Owner's real data dir opens unchanged; totals match Tkinter app and
  Space (home $860,200, cash $219,481, drift ≈ Space sign/magnitude).
- Incident tests still green: cash-balance, drift-baseline suites;
  new tests: token gate rejects unauthenticated API, bind is
  loopback-only, dashboard JSON totals = portfolio_calc totals,
  upload upsert via API = file-path upsert.
- Panel order/nav/theme/narrow-width verified headless (390px, no
  overflow) + screenshots in build summary.
- Full suite green. Manual GUI check is the owner's step; builder
  stops after push. No deploy — this is local-only software.

## Out of scope
- Electron/Tauri packaging, auto-update, installers.
- Removing Tkinter code (follow-up after owner sign-off).
- GCP/demo changes (demo already mirrors Space; sync is a later spec).
- Plaid or any new data source. Multi-user/auth beyond launch token.

## Mock
`prompts/local-web-ui-mock.html` — Brownie-drawn, sample data only, exact Space flow/panel order. Build to the mock; spec text wins on any conflict. No real-data screenshot exists in this repo, by design.

---

## Build summary (2026-12-25)

### Implemented
1. **Local loopback server (`local_app.py`):**
   - Python stdlib only (`ThreadingHTTPServer`, `urllib`, `json`, `csv`, `secrets`, `hmac`) importing `portfolio_calc` as sole computation core (zero Tkinter/matplotlib/yfinance/Flask/FastAPI).
   - Binds **`127.0.0.1` only** (`BIND_HOST = "127.0.0.1"`), ephemeral port by default (`--port` optional), prints and opens `http://127.0.0.1:<port>/?token=<token>`.
   - Per-launch 256-bit random token gates `GET /` and every `/api/*` endpoint (`X-Portfolio-Token` header or `?token=` for CSV download), plus strict `Host` and `Origin` loopback checks against DNS rebinding and cross-origin requests. Tokens and passphrases are never logged or stored.
   - Zero data migration: reads and writes `portfolio.csv`, `profile.json`, `drift_log.csv`, `prices_cache.json`, and `accounts.json` directly in `--data-dir` (defaults to repo root), using the exact same encrypted backup set format (`keyparams.json` + 5 `*.json.enc` files via `pc.backup_encrypt` / `pc.backup_decrypt`) and exact same CSV upload upsert + cash-balance rules.
   - Token-gated JSON API: `GET /api/dashboard`, `GET /api/export.csv`, `POST /api/holding/add|update|delete`, `POST /api/account/add`, `POST /api/home`, `POST /api/setup`, `POST /api/refresh-quotes`, `POST /api/upload-csv`, `POST /api/backup/folder|run|restore`, `POST /api/drift/seed`, `POST /api/drift/log-close`. Every write returns the recomputed dashboard + persistent copyable message.
2. **Single-page local web UI (`local_web/index.html`, `local_web/style.css`, `local_web/app.js`):**
   - Exact Space flow and panel order: **Overview → Spending (Gains Headroom & MAGI folded side-by-side / stacked narrow) → Liquidity → Holdings → Allocation → Drift → Backup → How This Works**. No Settings panel — setup values (family size → derived MAGI ceiling, income, realized gains, DOB, SS, AGI threshold, home address & applied value) are edited inside **How This Works** and saved to `profile.json`.
   - Sticky left nav with `IntersectionObserver` scrollspy, Auto/Light/Dark theme selector (pre-paint inline script + `localStorage` persistence), `Refresh quotes` button + as-of timestamp, and `Local only · 127.0.0.1` badge.
   - Holdings table: one summary row per ticker, sortable by Ticker and Day %, Avg purchase (`?` for unknown cost, `—` for cash), expandable per-lot inline Save/Delete, Add holding/cash, Add account, Home value, and template CSV upload.
   - Backup panel: cloud folder input, last backup readout, encrypted backup run/restore (passphrase never stored), and plaintext CSV download with explicit **not encrypted, not passphrase-protected** warning.
   - Persistent, copyable banner messages (`Copy` + `Dismiss`, no toast-only errors) and persistent startup/baseline notices.
   - Zero JS money math — JS renders server-computed `portfolio_calc` JSON only.
3. **Core chart & setup helpers (`portfolio_calc.py`):**
   - Folded-in chart standard line fix: `drift_chart_series` / `make_drift_chart` now render Standard as **one segment** from the Jan-1 (or Dec Y−1) baseline point directly to today's computed standard total (no flat Jan–Oct segment, no stale logged standard totals; omitted when drift is unknown).
   - Added `magi_ceiling_for_family_size(family_size)` (138% FPL: `29864` for family size 2), `"family_size": ""` default in `PROFILE_DEFAULTS`, and `load_price_cache_meta` / `day_pct` preservation in `save_price_cache`.
4. **Fence & docs (`.gcloudignore`, `README.md`, `FOR-MUSE.md`):**
   - Explicitly excluded `local_app.py` and `local_web/` in `.gcloudignore` (web demo fence unchanged).
   - Updated `README.md` to document `python local_app.py` as the local Windows web UI (noting legacy Tkinter `portfolio_app.py` remains runnable during transition but is deprecated) and updated `FOR-MUSE.md` chart honesty note.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py local_app.py` — passed.
- `node --check web_demo/static/app.js && node --check local_web/app.js` — passed.
- `env -u DISPLAY python3 -m unittest tests/test_local_web_ui.py tests/test_drift_baseline.py tests/test_cash_balance.py tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -q` — **55/55 passed** (8 new tests in `tests/test_local_web_ui.py` covering loopback-only bind, stdlib-only imports, 401/403 token/Host/Origin gates, exact 8-panel order & no Settings panel, `portfolio_calc` total parity, CSV upload upsert + cash-balance rule via API, encrypted backup/restore round-trip, drift seed + one-segment standard line, and setup persistence to `profile.json`).
- **Headless Playwright verification (sample data, `web_demo/sample_data/`):**
  - `desktop_dark` (1280×900): `scrollWidth=1280`, `overflow=false`, 8 panels in exact order, `tnw=$1,598,000`, `driftSvgLines=2` (Actual + 1-segment Standard).
  - `desktop_light` (1280×900): `scrollWidth=1280`, `overflow=false`, `persistedTheme=light` after reload, `scrollspyActive=holdings` when scrolled to `#holdings`.
  - `mobile_390_dark` & `mobile_390_light` (390×844): `scrollWidth=390`, `overflow=false`, compact wrapping top nav, `minNavH=44px`, `refreshBtnH=44px`, `themeSelH=44px`.
  - Visually inspected desktop dark and mobile 390px light renders — legible, high contrast, zero clipping.
- Manual GUI check against real local data dir is the owner's step; stopped after push (no deploy).
