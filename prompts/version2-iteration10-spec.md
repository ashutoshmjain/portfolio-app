# Version 2 Iteration 10 Spec — Rolling horizon, FI Score funded logic (Space-first, owner reviewed)

Standing instructions: save at `prompts/version2-iteration10-spec.md`; append build summary BEFORE commit/push, same commit; demo parity + deploy; Space already built/reviewed Dec 29, 2026 — app must match Space formulas exactly below; do not tag/release; security/login v3 do not build.

## Owner decisions (Dec 29, 2026)
- FI definition: "FI is when you are able to support yourself without a full time paying job."
- No "lifetime provision" wording. Rolling horizon: end age = max(75, current age + 20). Age 30→75, 59→79, 70→90, 79→99.
- Cash flow = true cash (bank + non-IRA) vs next year's funding; equities/STRC invested, excluded; income not the measure. Weight 10.
- Liquidity weight 5, next-5-years incl. travel.
- Mortgage/education funded, not paid; pool timing pre-65 non-IRA, post-65 IRA eligible.
- Allocation/drift weight 10: drift 0 = 5, positive rewarded to 10 at +5pp, negative to 0 at -5pp. Genuine outperformance rewarded.

## 1. Rolling horizon everywhere
Expenses, Capacity, Monte Carlo, FI Score claims use end age max(75, age+20); start next year. Owner: 2027-2047 age79. Capacity verdict "liquid at 79", MC success at horizon. RMD divisors extended beyond 80 (Uniform Lifetime Table to 120). Charts/tables/Guide wording horizon age, never lifetime. Tests age30/59/70/79 horizons.

## 2. FI Score exact Space formulas
Order/weights: Living20 Medical15 Mortgage15 Education10 CashFlow10 Liquidity5 Allocation10 Tax5 PropertyTax5 Travel5 = 100.
Claims = PV at blended liquid growth, first year undiscounted. Living/Tax/PropertyTax/Travel over horizon; Medical till 65; Mortgage/Education full remaining obligation past horizon.
Allocation: two passes pro-rata within pass. Pre-65 portions vs non-IRA pool (Cash+Taxable+HSA + PV other income pre-65) common ratio min(1,pool/need); post-65 vs IRA pool (Trad+Roth + PV other income 65+) + non-IRA surplus. Item fraction=(pre65*r1+post65*r2)/PV capped; zero need=full.
CashFlow=min(1,trueCash/nextYearNet)*10, trueCash=CASH_USD bank/non-IRA only.
Liquidity=min(1,(availableNow/nextYearNet)/5)*5. Fix denominator bug: read net_total (fallback net_draw), never net_from_portfolio.
Allocation drift 0pp=5,+5pp=10,-5pp=0 linear clamped.
Description verbatim Space style/font in app+demo; definition prominent Overview+FI Score+Guide; basis text living horizon/medical till65/mortgage+education fully funded/liquidity incl travel next5yr/cashflow nextyr.
Owner acceptance: score 95.3 (allocation5.3 rest full, true cash $91,557=121% net $75,668, liquidity18.1yr), Capacity liquid79 $5,091,495, MC98.6% median $4,497,323 — quote timing tolerance.
Sandbox acceptance: outstanding $400K mortgage full15 PV$447,661 + college full10 PV$423,431; $3M pre-65 mortgage ~33% despite IRA.

## 3. Demo/sample
Sample horizon/score recomputed, deployed, live checks. Guide/How updated all panels.

## Out of scope
Security/login v3, auto-log close, Roth conversions, signing/Store.

## 4. Per-line scoring logic (owner Dec 29, 2026)
Every FI Score line carries small-font why/logic text under it stating basis + owner numbers, e.g. Living "Funded to age 79 — PV $X, funded 100%", Medical "Funded till 65", Mortgage "Fully funded (not paid fraction)", Cash flow "True cash $91,557 covers 121% of next year $75,668", Liquidity "18.1 years available, 5+ = full", Allocation "Drift +0.3pp; 0=5, +5pp=10 rewarded outperformance". Same in Space/app/demo.

## 5. Rolling tracker identity (owner Dec 29, 2026)
Brand line: "FI Math — rolling calculator. Horizon: minimum age 75, then rolls two decades ahead (age + 20)." Overview + How/Guide, Space/app/demo/README.

## Build Summary — Section 5 Addendum (Dec 29, 2026)
- **Sidebar / brand (`local_web/index.html`, `main.py`):** Added `"FI Math rolling calculator"` subtitle in the local app sidebar and demo sidebar/collapsed bar.
- **Overview banner (`local_web/index.html`, `local_web/style.css`, `main.py`, `web_demo/static/style.css`):** Added `"A rolling tracker, not a lifetime forecast"` banner stating `"FI Math — rolling calculator. Horizon: minimum age 75, then rolls two decades ahead (age + 20): 30 → 75, 59 → 79, 70 → 90, 79 → 99."`
- **How / Guide (`local_web/index.html`, `main.py`) & `README.md`:** Added matching `"A rolling tracker, not a lifetime forecast"` section in How This Works (local app + demo) and the matching brand/horizon line at the top of `README.md`.
- **Verification:** Extended `tests/test_version2_iter10.py` Playwright + README checks; full 19-module headless suite **131 tests ran — OK (1 explicit PyYAML skip in `test_release_and_readme.py`; zero silent skips)**. Demo deployed to Cloud Run Starter Tier (`https://retirement-portfolio.cloud.run/`) and verified live.

