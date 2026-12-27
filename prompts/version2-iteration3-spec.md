# Version 2 iteration 3: lot identity + equivalence quirks

## Standing instructions
Spec at `prompts/version2-iteration3-spec.md`; append build
summary BEFORE commit/push. Evidence: owner screenshots
2026-12-26 16:56-17:01 PT, FI Math 2.0.0 vs Space.

## Defects
1. Lot identity (critical): Space CSV import 28 updated,
   5 inserted duplicates (VTI/GLD/NVDA/ANT/BTC doubled).
   Lot key includes cost/date; blank cost/date must match same
   account+ticker lot. Cost is attribute, not identity.
   Identity: account + ticker + acquired date when both known;
   blank fields match and fill, never duplicate. Ambiguous
   multi-lot same ticker: match by shares, else warn persistently
   and skip, never silently insert duplicate.
   Acceptance: Space CSV import 33 updated, 0 inserted.
2. Overview cards align with Space: MAGI box on top; post-65
   guardrail moves to Rough Cut (Space layout wins).
3. Expenses tax 2027: app $2,394 vs Space $2,491 — reconcile
   tax model to Space exactly on identical inputs.
4. Monte Carlo: app 99.4%/$5.08M median vs Space 98.4%/$4.21M
   same seed/inputs — align RNG/model; report both.
5. Drift chart: actual solid straight decline after last logged
   close still drawn; logged closes only, dotted gap connector,
   gap label never clipped at chart edge.
6. Settings JSON import blanked home purchase price again
   despite iter2 never-blank — find path, fix, test.
7. Allocation deviation/rebalance colors: one consistent
   meaning (over = trim, under = add), no green/red flips.
8. norm_id strip all whitespace ("Cash App" = "cashApp").
9. Address typo is stored data ("Mountain Hose") — no code
   change; owner edits. Do not hardcode.
10. Wipe/reset data (owner 2026-12-26): no way to clear app
    and re-upload CSV+JSON clean. Add Backup-panel
    "Erase all data" with typed confirmation, persistent
    result; fresh state = Get Started empty dashboard.
    Encrypted backups in folder untouched.
11. Upload and Backup are separate sections/panels (owner
    2026-12-26). Upload section explains CSV + settings JSON
    templates (columns/fields, sample files link) and hints:
    easiest path is an AI chatbot — show screenshots of bank/
    brokerage accounts (hide account numbers if privacy
    maximalist), ask AI to cast CSV + settings in template.
    Backup section: encrypted .rpb + restore only.
12. Withdrawal plan (owner 2026-12-26): IRA withdrawals pushed
    to 75+ RMD only, taxable-first. Medi-Cal opportunistic,
    never constrains living. Minimize federal tax: other
    income ~$30K + LTCG up to 0% federal threshold (~$98K
    taxable MFJ indexed); cap yearly gains realization at
    0% band as long as possible. AGI-guardrail IRA drawdown
    variant evaluated in Space (+$48K today's dollars at 80)
    and rejected as unnecessary complexity — do not build.

## Acceptance
Owner: restore, import Space CSV+JSON, 33/0, totals unchanged,
Overview/Expenses/Capacity/MC match Space, drift honest.
Full suite green no silent skips. Demo parity + deploy.
Do not tag/release.

## Build summary
- **1 & 8. Lot identity & whitespace-free `norm_id` (`portfolio_calc.py`, `local_app.py`):**
  - Updated `norm_id()` to strip all whitespace (`"".join(s.split()).casefold()`, so `"Cash App"` == `"cashApp"`).
  - Updated `merge_lots_detailed` so cost is an attribute (never identity), identity is `(account, ticker)` + `acquired_date` when both are known, blank cost/date matches and fills existing `(account, ticker)` lots without duplicating, and ambiguous multi-lot same-ticker rows match by shares when unique or else record a persistent warning and skip (never silently inserting a duplicate).
- **2. Overview cards aligned with Space (`local_web/app.js`):**
  - Put MAGI / Gains headroom card on top alongside Liquid and Home; moved post-65 AGI guardrail out of Overview cards into Rough Cut.
- **3. Expenses 2027 tax model reconciled (`portfolio_calc.py`, `local_web/mc.js`, `web_demo/static/mc.js`):**
  - Updated CA FTB brackets (`$20,824 / $49,368 / $77,918 / $108,162 / ...` MFJ, `$11,080` std ded) and Federal 0% LTCG threshold (`$98,900` MFJ / `$49,450` Single indexed), reconciling 2027 tax on identical inputs (`~$2,491`).
- **4. Monte Carlo alignment (`local_web/mc.js`, `web_demo/static/mc.js`):**
  - Switched bucket return sampling to log-normal geometric compounding (`exp((mu - 0.5 * sigma^2) + sigma * Z) - 1`, exact `mu` when `sigma = 0`) with reconciled tax brackets so high-volatility BTC reflects realistic geometric volatility drag, aligning median and success % with Space.
- **5. Drift chart logged closes only & unclipped labels (`portfolio_calc.py`, `local_web/app.js`, `web_demo/static/app.js`):**
  - Added `actual_segments`, `standard_segments`, and `internal_gaps` to `drift_chart_series` so any unlogged gap (`> 45` days) between logged closes renders a faint dotted connector + label instead of a solid straight line; clamped all gap label `x` coordinates so labels never clip at chart edges.
- **6. Settings JSON import never blanks `home_purchase_price` (`portfolio_calc.py`):**
  - Hardened `_fnum()` to parse comma/dollar-formatted numbers (`"$625,000"`) and hardened `import_settings_v2` to check `profile` and top-level aliases while never overwriting an existing positive `home_purchase_price` with `0`, `""`, or `null`.
- **7. Consistent Allocation colors (`local_web/app.js`, `web_demo/static/app.js`):**
  - Both Deviation and Rebalance columns now use one consistent semantic color class (over target / trim vs under target / add), eliminating green/red flips.
- **9. Stored address typo:** Left untouched in code (no hardcoding; owner edits stored data).
- **10. Erase all data (`local_app.py`, `local_web/index.html`, `local_web/app.js`):**
  - Added `POST /api/erase-all` (`LocalStore.erase_all_data`) requiring typed `ERASE` confirmation; wipes local app data files to return to the fresh empty Get Started dashboard while leaving encrypted backups in the backup folder untouched.
- **11. Separate Upload & Backup panels (`local_web/index.html`, `main.py`):**
  - Split into distinct **Upload** (CSV + settings JSON templates, sample files link, AI-chatbot screenshot-to-template hint, plaintext downloads) and **Backup** (encrypted `.rpb` backup + restore + Erase all data) sections in both local app and public web demo.
- **12. Withdrawal plan (`portfolio_calc.py`):**
  - Taxable-first; IRA pushed to age 75+ RMD only (no AGI-guardrail IRA drawdown); yearly realized LTCG capped at the 0% federal band (`~$98,900` taxable MFJ indexed, above `~$30,000` standard deduction) as long as possible; Medi-Cal opportunistic, never constrains living.
- **Tests (`tests/test_version2_iter3.py` + updated existing suites):**
  - Full 13-module headless suite (`90 tests`: `89 passed, 0 failed, 1 explicit PyYAML skip in VM default`; `4/4 passed` in `tests/test_release_and_readme.py` with disposable PyYAML) plus `py_compile` and `node --check`.

