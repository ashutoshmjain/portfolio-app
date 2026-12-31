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
