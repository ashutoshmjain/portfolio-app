# FI Math Version 2.1 — Full Spec (Space approved Jan 1, 2027)
App + demo. Code-level, synthetic fixtures, no owner figures. Builder appends summary to prompts/version21-spec.md before commit/push, demo deploy, tag/release only owner word.

## A Urgent year rollover
1 Jan1 auto-seed baseline prior Dec31 close net worth, no manual.
2 STANDARD 15 BTC/15 Gold/35 Equities/15 Cash/20 Home applied baseline, proxies grow, actual vs standard drift known, Allocation not neutral.
3 MAGI reset new year, ceiling recast Jan1, archive prior.
4 Idempotent, manual edits preserved.
5 Bucket YTD $/% Allocation: BTC/Gold/Equities reprice flows excluded, Home appreciation, Cash interest only —.
Acceptance synthetic Dec31→Jan1, drift/MAGI/YTD exact.

## B FISCO
6 Rename FI Score→FISCO everywhere, expand FISCO (Financial Independence Score) once, card FISCO (FI Score).
7 Share card score-only: branding, saved name persist settings, FISCO %/100, clear 0-100 bar %, verdict horizon date, tagline FI is not only how rich. It is also how little you need., QR top-right demo URL + small URL.
8 Share PNG/download/copy, no net worth/holdings/income/spending amounts grep/test.
9 Demo personas cards Alex/Jordan/Maya same format.

## C Demo 13
10 Install Windows binary first v2.0.0.exe SmartScreen SHA, clone collapsed.
11 Net Liquid+Home−Mortgage tile, Capacity EOY.
12 Verdict gate depletion<horizon not On Track, MC reconcile.
13 Maya salary/savings/medical assumptions.
14 Allocation liquid-only, MAGI arithmetic, sample dates refresh sandbox, liquidity one denominator, plain labels no leakage drift sign, upload privacy backup walkthrough, persona table assumptions not-advice.
Acceptance suite green, rendered desktop/phone, demo live verify, personas recomputed.
Out: nostr login v3, iteration15 minor parked, folder confirmation no.

---

## Build Summary — Version 2.1 (App + Demo)

- **Section A — Calendar-year rollover & Bucket YTD (`portfolio_calc.py`, `local_app.py`, `main.py`, `local_web/`, `web_demo/`):**
  - Added `auto_rollover_year(drift_path, profile_path, prices_cache_path, today=None)` in `portfolio_calc.py` and invoked it automatically in `local_app.py::LocalStore.build_dashboard()`:
    - Auto-seeds `YYYY-01-01` drift baseline from the latest prior-year December close when no Jan 1–7 row exists yet.
    - Seeds missing `STD_START_TICKERS` (`BTC`, `MSTR`, `GLD`, `VTI`) year-start prices from cached prior closes so actual vs STANDARD drift is immediately known (`0.00pp` on Jan 1; Allocation/drift score not stuck at neutral).
    - Archives prior-year MAGI figures into `profile["magi_archive"]`, resets `other_realized_gains_current_year = 0.0`, and recasts `magi_ceiling_annual` for the new year (`FPL_BY_YEAR` 2027+).
    - Strictly idempotent: subsequent runs in the same calendar year preserve all manual edits.
  - Added `bucket_ytd_performance(...)` and surfaced `YTD $` and `YTD %` columns in Allocation (both local app and demo): reprice-only return for `BTC & related`, `Gold & silver`, and `Equities` (cash flows excluded); appreciation for `Real Estate (home)`; `—` for `Cash & cash-like`.
- **Section B — FISCO Rename + Score-Only Share Card:**
  - Renamed `FI Score` → `FISCO` across the local app nav, section heading, Overview summary (`FISCO (Financial Independence Score)` expanded once), and How This Works (`FISCO Explained`).
  - Added `fisco_share_payload(...)` in `portfolio_calc.py` and persisted `share_display_name` in `profile.json` and `export_settings_v2` / `import_settings_v2`.
  - Added the score-only `#fisco-share-card` with `FI Math · FIMA` branding, `FISCO (FI Score)` header, display name, `XX.X / 100` score, `0–100` progress bar with `%`, verdict, horizon age, `YYYY-MM-DD` date, tagline (`FI is not only how rich. It is also how little you need.`), offline ISO/IEC 18004 QR Version 3-M SVG + `retirement-portfolio.cloud.run`, and **Download PNG** / **Copy image** buttons in both the local app and all three demo personas (Maya, Jordan, Alex).
  - Verified zero `$` / dollar amounts, holdings, income, or spending anywhere in `fisco_share` payloads or rendered `#fisco-share-card` DOM.
- **Section C — Demo 13:** Already delivered and verified at `37f5cac` (kept intact).
- **Verification:**
  - `node --check local_web/app.js && node --check web_demo/static/app.js` passed.
  - Full headless test suite: `173` tests across `25` modules (`tests/test_version21_full.py` + all existing headless modules) — `0` failures, `0` errors, `1` explicit skip (`PyYAML not installed`).
  - Playwright rendered desktop (1280px) and mobile (390px) checks verified zero horizontal overflow, QR SVG rendering, `YTD $`/`YTD %` Allocation headers, and zero `$` in `#fisco-share-card`.
