# Version 2 Iteration 14 Spec — code-level parity (builder has no owner data)

Standing: save prompts/version2-iteration14-spec.md; summary before push; demo parity+deploy; do not tag. All acceptance via synthetic fixtures in tests, no owner figures needed.

## 1. One tax/draw engine
`expense_projection` and `capacity_projection` in portfolio_calc.py must share one year loop: buckets, other income (`_other_income_for_year`, SS 85% taxable), RMD age75 prior-year-end/divisor, taxable-first draw, fixed-point `compute_year_tax(ord_base+from_ira, ltcg_base+from_taxable*gain_share)`, surplus reinvested taxable. Expenses rows = Capacity rows for tax/net_draw/rmd/from_taxable/from_ira every year. Delete duplicate tax path. Test synthetic profile age74→76: both panels identical tax/net_draw, RMD year tax jumps.
Capacity growth: pools grow blended before draw, prior_year_end_ira saved pre-growth. Fixture assert liquid progression hand-computed.

## 2. Net Draw definition
One field `net_draw = round(buckets_total)+round(tax)-round(other_income)` both panels, heading Net Draw, Gross incl tax column. Rows foot exact.

## 3. Single-source dividends/STRC
Tax input dividends: default = dividends_summary MAGI-countable live total passed into projection; manual override only when explicitly set, labeled Override vs Live in UI/settings JSON. STRC: fetched trailing yield shown Fetched, growth assumption `strc_yield_pct` labeled Assumption, never conflated. Tests override/live precedence.

## 4. TSLA/unknown yield
dividends_summary: known non-payers (TSLA, GLD, SLV, IBIT, TBIT, BTC, ETH) → character None, yield —, $0, no badge; ? only when fetch fails for a known payer. Explicit non-payer set in code, test TSLA None.

## 5. Rounding/DOB/backup/refresh
Display rounding one helper minus signs; DOB stored YYYY-MM-DD displayed same no float; backup latest-only; refresh partial message counts.

Acceptance synthetic parity tests, suite green explicit skip, rendered desktop+390, demo personas deployed.

## Build Summary (Iteration 14)

- **1. One shared tax/draw engine (`_simulate_projection_years` in `portfolio_calc.py`):** Deleted the duplicate tax loop in `expense_projection`. Both `expense_projection` and `capacity_projection` now build from the single `_simulate_projection_years` year loop (6 expense buckets, `_other_income_for_year` with SS 85% taxable, pre-growth `prior_year_end_ira` IRS RMD basis, blended liquid growth before draw, mandatory RMD at age 75, taxable-first draw order, fixed-point `compute_year_tax(ord_base + from_ira, ltcg_base + from_taxable * gain_share)`, surplus reinvested in taxable). Both `local_app.py` and `main.py` run `_simulate_projection_years` once and pass `_sim` to both panels so Expenses rows and Capacity rows have identical `tax`, `net_draw`, `rmd`, `from_taxable`, `from_ira`, `other_income`, and `gross_total`/`expenses_incl_tax` every year.
- **2. Net Draw one definition + `Gross incl. tax` column:** Unified `gross_total = expenses_incl_tax = r_buckets + r_tax` and `net_draw = net_total = max(0, r_buckets + r_tax - r_other)` so every row foots exact across both panels. Added `Gross incl. tax` column before `Net Draw` in Expenses tables (`local_web/index.html`, `local_web/app.js`, `main.py`, `web_demo/static/app.js`).
- **3. Single-source dividends (`Live` vs `Override`) & STRC (`Fetched` vs `Assumption`):** `dividends_summary["magi_countable_total"]` now feeds projections by default (`dividends_source: "live"`), overridden only when `tax_inputs.dividends_override` is explicitly set (`dividends_source: "override"`). Labeled `Live` vs `Override` in Expenses UI (`#tax-div-source-badge`) and settings JSON (`export_settings_v2` / `import_settings_v2`). STRC growth input and Capacity banner explicitly label `ROC Assumption` separately from `Fetched trailing yield` in Dividends (`strc_yield_label: "Assumption"`, `strc_fetched_yield_pct`).
- **4. Known non-payers (`NON_DIVIDEND_TICKERS`):** Added explicit `NON_DIVIDEND_TICKERS = frozenset({"TSLA", "GLD", "SLV", "IBIT", "TBIT", "BTC", "ETH"})` in `portfolio_calc.py`. In `dividends_summary`, known non-payers return `character: "None"`, `yield_fmt: "—"`, `annual_income: 0.0`, `annual_income_fmt: "$0"`, `yield_source: "none"`, with **no badge** in UI (`local_web/app.js`). `?` appears only when yield fetch fails for a known/potential payer.
- **5. Rounding / DOB / backup / refresh:** Added `normalize_dob` (`YYYY-MM-DD` string, rejects floats like `1968.0`, wired into `update_setup`, `export_settings_v2`, `import_settings_v2`); unified display rounding with minus signs; latest-only `.rpb` backup + prune retained; `refresh_quotes` partial messages report explicit `X/Y` quote and `A/B` yield counts.
- **Verification:** `node --check local_web/app.js && node --check web_demo/static/app.js` passed; full 23-module headless test suite `158 tests OK (skipped=1)` (explicit PyYAML skip in `tests/test_release_and_readme.py`, zero silent skips), including synthetic age 74→76 RMD parity, hand-computed liquid progression, Live/Override dividends, STRC Assumption vs Fetched, TSLA non-payer, DOB/refresh, and Playwright desktop (1280px) + mobile (390px) rendered checks. Demo deployed to Cloud Run Starter Tier (`https://retirement-portfolio.cloud.run/`).
