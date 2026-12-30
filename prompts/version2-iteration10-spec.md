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

## Build Summary (Dec 29, 2026)

### Implemented
1. **Rolling horizon `max(75, age + 20)` & RMD Uniform Lifetime Table to 120 (`portfolio_calc.py`, `local_web/mc.js`, `web_demo/static/mc.js`, `local_web/`, `main.py`, `web_demo/`):**
   - Added `rolling_horizon_end_age(age)` (`max(75, age + 20)`: age `30 → 75`, `59 → 79`, `70 → 90`, `79 → 99`) and wired it as the default horizon in `expense_projection` (exposing `end_year`), `capacity_projection` (exposing `start_age`, `end_age`, `horizon_age`, `end_year`, `liquid_at_horizon_nominal/real`, `net_worth_at_horizon_nominal/real` while keeping legacy `*_80_*` aliases), and `mc.js` (`runMonteCarlo` returns `endAge`, `endYear`).
   - Extended `RMD_DIVISORS` in both `portfolio_calc.py` and `mc.js` through age 120 (IRS Uniform Lifetime Table, `2.0` fallback above 120).
   - Replaced hardcoded `"age 80"` / `"at 80"` / `"lifetime"` wording across local app and web demo Capacity verdicts, Monte Carlo cards, Expenses subtitles, FI Score subtitles, and How This Works Guide.
2. **Exact Space FI Score formulas (`portfolio_calc.py::fi_score`, `true_cash_non_ira`, `FI_DEFINITION`):**
   - Added prominent FI definition `"FI is when you are able to support yourself without a full time paying job."` across Overview FI Score summary, FI Score panel, and How This Works (local app + demo).
   - Exact 10-item order & weights (total `100`): `Living & groceries (20)`, `Medical (15)`, `Mortgage (15)`, `Education (10)`, `Cash flow (10)`, `Liquidity (5)`, `Allocation / drift (10)`, `Tax (5)`, `Property tax (5)`, `Travel (5)`.
   - Claims discounted at `blended_liquid_growth_pct` (first year undiscounted): `Living`, `Tax`, `Property tax`, `Travel` over rolling horizon; `Medical` till age 65; `Mortgage` and `Education` over full remaining obligation even past horizon (funded, not paid fraction).
   - Two-pass pro-rata pool timing: Pass 1 pre-65 claims vs non-IRA pool (`Taxable + Cash + HSA + PV pre-65 other income`); Pass 2 post-65 claims vs IRA pool (`Trad + Roth + PV 65+ other income`) + non-IRA surplus. Zero need = full weight.
   - `Cash flow (10)` = `min(1, true_cash_non_ira / next_year_net) * 10` using non-IRA `CASH_USD` only (equities, STRC, and IRA cash excluded).
   - `Liquidity (5)` = `min(1, (available_now / next_year_net) / 5) * 5` (incl. travel), fixing the denominator to read `net_total` (fallback `net_draw`), never `net_from_portfolio`.
   - `Allocation / drift (10)`: `0pp = 5`, `+5pp = 10`, `-5pp = 0` linear clamped.
   - Every FI Score line renders small-font `.fi-row-why` logic text stating basis + exact figures in both local app and web demo.

### Verification
- Syntax checks: `py_compile` (`portfolio_calc.py`, `local_app.py`, `main.py`) and `node --check` (`local_web/app.js`, `local_web/mc.js`, `web_demo/static/app.js`, `web_demo/static/mc.js`) clean.
- Full headless test suite (19 modules, including `tests/test_version2_iter10.py` covering rolling horizons `30/59/70/79`, RMD table to 120, owner `95.3` acceptance, sandbox `$400K` mortgage + college & `$3M` pre-65 mortgage ~33% despite IRA, denominator fix, and Playwright rendered checks for local app + demo): **131 tests ran — OK (1 explicit PyYAML skip in `test_release_and_readme.py`; zero silent skips)**.
- Demo deployed to Cloud Run Starter Tier (`https://retirement-portfolio.cloud.run/`, 9-file `.gcloudignore` fence) and verified live.

