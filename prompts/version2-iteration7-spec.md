# Version 2 Iteration 7 Spec — Expenses column fix, Liquidity account holdings, Dividends panel

Standing instructions: save this spec at `prompts/version2-iteration7-spec.md`; append build summary to this spec BEFORE commit/push, same commit; demo parity + deploy; do not tag/release; security/login is version 3, do not build.

## Evidence (owner screenshots Dec 28, 2026)
1. Expenses table columns shifted: Mortgage column shows property-tax values ($12,000 in 2027 default state, inflating yearly), Property tax column shows —. Mortgage balance is $0, so Mortgage must show —/$0 and Property tax $12,000.
2. Liquidity by Bank & Account expands bank → accounts, but not account → holdings. Owner request: show holdings and cash within every account in this panel.
3. Owner request: design a Dividends section, particularly non-IRA accounts. Context: Dec 28 MAGI sale nearly overshot because December dividends (VTSAX ~$2,050, VTI ~$445) were not tracked anywhere.

## 1. Expenses column fix
- Mortgage column = mortgage P&I only (fixed nominal, — when balance $0). Property tax column = property tax inflated yearly.
- Audit header order vs row cell order in app + demo; likely header/cell mismatch when Mortgage inserted iteration 4.
- Rendered test: default state 2027 row Mortgage —, Property tax $12,000; with $400K/6.5%/30yr mortgage, Mortgage $30,339/yr fixed, Property tax inflates. Assert by column header lookup, not cell index.

## 2. Liquidity account holdings
- Bank row expands to accounts (existing); account row expands to its lots: ticker, shares, price, value; CASH_USD shown as Cash balance row.
- Lot values sum to account Total (rounding $1); account Available/Unlocks unchanged.
- Expand all / collapse; state persists across refresh; phone width no overflow.
- Read-only here; editing stays in Holdings panel.
- Demo parity with sample data.

## 3. Dividends panel (new, after Holdings)
- Scope: taxable/non-IRA lots only (Taxable, Cash accounts excluded except interest-bearing cash if yield known; HSA/IRA/Roth excluded, note says why: dividends inside IRA are not MAGI).
- Columns: Ticker | Account | Shares | Price | Yield % | Annual income | Character.
- Character: Qualified / Ordinary / Return of capital (ROC). Defaults: VTI/VTSAX/VPU/TOPT Qualified; STRC ROC; GLD/SLV/IBIT/TBIT/BTC/ETH None (no dividend, yield —); unknown tickers "?".
- Yield source: fetched with Refresh quotes where provider supplies trailing yield; editable override per ticker persisted in settings; override wins; missing yield shows "?" and annual income "?", never silently zero. None-character tickers show —.
- Totals row: annual income total, Qualified subtotal, Ordinary subtotal, ROC subtotal, MAGI-countable subtotal (Qualified + Ordinary, ROC excluded).
- Warning line: "December distributions count in that year's MAGI — check before year-end gain sales." Link/anchor to Rough Cut MAGI box.
- Settings JSON export/import carries yield overrides + character overrides; old settings import cleanly (defaults).
- Sample data: sample holdings get sample yields so demo panel is populated; demo parity + deploy.
- Tests: totals arithmetic, ROC excluded from MAGI subtotal, IRA lots excluded, override persists round-trip, missing yield "?".

## Acceptance
- Expenses 2027 default: Mortgage —, Property tax $12,000 (rendered, header-lookup test).
- Liquidity: every account expands to lots summing to account total; cash row present where balance exists.
- Dividends: taxable lots only, totals + MAGI subtotal correct on sample data, STRC ROC excluded.
- Equivalence import still 35/0 on owner data; suite green, explicit PyYAML skip only, no silent skips; demo deployed live checks pass.

## Out of scope
Security/login (v3), auto-log close, ARM adjustment, Roth conversions, signing/Store, macOS/Linux, dividend reinvestment modeling, ex-date calendar.

---

## Build Summary

- **1. Expenses Mortgage / Property-tax column fix (`local_web/index.html`):**
  - Fixed swapped `<th>Mortgage</th>` / `<th>Property tax</th>` headers in `#exp-table` to match `#exp-body` cell order (`Property tax` then `Mortgage`), matching `main.py` demo.
  - Verified via rendered Playwright header-lookup test (looks up column indices by header text, never hardcoded cell index): default 2027 row shows `Mortgage == "—"` and `Property tax == "$12,000"`; with `$400K/6.5%/30yr` mortgage (start 2027), `Mortgage == "$30,339"` fixed nominal across years while `Property tax` inflates.
- **2. Liquidity account holdings (`portfolio_calc.py`, `local_app.py`, `local_web/`, `main.py`, `web_demo/static/`):**
  - Extended `liquidity_by_bank` to attach per-account `lots` (`asset`, `label`, `is_cash`, `shares`, `price`, `value`, sorted by value desc; `CASH_USD` shown as `Cash balance`), summing to account total.
  - Added expandable account → lot rows + `Expand all` / `Collapse all` buttons + `localStorage` persistence across reload in both local app (`fima_liq_expand_v1`) and public demo (`demo_liq_expand_v1`), read-only, zero overflow at 390px.
- **3. Dividends panel after Holdings (`portfolio_calc.py`, `local_app.py`, `local_web/`, `main.py`, `web_demo/static/`, `web_demo/sample_data/prices_cache.json`):**
  - Added `dividends_summary`, `DIVIDEND_DEFAULT_CHARACTER` (`VTI/VTSAX/VPU/TOPT` Qualified; `STRC` ROC; `GLD/SLV/IBIT/TBIT/BTC/ETH` None; unknown `?`), `normalize_dividend_overrides`, and `dividend_overrides` round-trip in `export_settings_v2` / `import_settings_v2` (old settings import cleanly).
  - Taxable/non-IRA accounts only (Traditional IRA, Roth IRA, HSA excluded with explanation; Cash excluded unless explicit yield known). Missing yield displays `"?"` (never silently zero); None-character displays `"—"`.
  - Totals & summary cards: Annual distributions, Qualified, Ordinary, Return of capital (ROC), and **MAGI-countable (Qualified + Ordinary, ROC excluded)**, plus December MAGI warning linking to Rough Cut MAGI.
  - Added best-effort Yahoo trailing 12-month yield fetch in `refresh_quotes` (persisted in `prices_cache.json` `yields`) and `POST /api/dividend-override` for per-ticker editable yield % & character overrides.
  - Populated sample yields (`VTI: 1.35%`, `STRC: 10.0%`) in `web_demo/sample_data/prices_cache.json` for demo parity (`$3,024` Qualified on sample taxable VTI; IRA VTI excluded).
- **Verification:**
  - `py_compile` (`portfolio_calc.py`, `local_app.py`, `main.py`) and `node --check` (`local_web/app.js`, `local_web/mc.js`, `web_demo/static/app.js`, `web_demo/static/mc.js`) clean.
  - Full headless test suite (17 modules, including new `tests/test_version2_iter7.py`): **112 tests ran — 111 OK, 1 explicit skip** (`test_workflow_yaml_parse_with_pyyaml`, PyYAML not installed in base VM; zero silent skips).
  - No git tag or GitHub release created; v3 security/login not built.
