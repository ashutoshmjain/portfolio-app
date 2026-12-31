# Version 2 Iteration 13 Spec — parity causes found Dec 30, 2026

Standing: save prompts/version2-iteration13-spec.md; summary before push; demo parity+deploy; Space parity Brownie after; do not tag — owner test/backup/tag v2.0.0 after.

## Evidence 18:41 PT match
Net/liquid/home/dividends/MAGI/Net Draw/liquidity match Space vs app. Space net $4,123,791 score 94.8.

## Causes diagnosed by Brownie in code
1. Allocation: app TICKER_BUCKET lacks TBIT (ARKB present) → TBIT $35,955 falls to Equities. BTC app 3.8% vs Space 4.71%, Equities 52.7 vs 51.85. Fix TBIT→BTC bucket everywhere incl demo/sample/Guide; regression test.
2. Drift: app standard YTD formula cash sleeve 0.15*(0.05*days/365) and year-start prices source differ Space logged standard. App drift −0.5pp standard implied $4,147,660 vs Space −0.21pp $4,133,187. Align standard formula/inputs exactly Space: state formula in Guide, same year-start prices, same cash term. Acceptance drift −0.21pp allocation 4.8 score 94.8 at same prices.
3. Capacity liquid79 app $5,052,775 vs Space $5,025,574: trace bucket classification (TBIT growth equities 6% vs BTC 8% is wrong direction — find real cause: STRC share/effective cash, tax/RMD timing). Report year-by-year first divergence, align model Space.
4. MAGI cash+cap app $93,820 wrong: app realizable = cash + headroom*pool_value/pool_gain; Space cash+remaining cap = $91,557+$1,073=$92,631. Rename/redefine to Space derivation exactly, label math.
5. Backup prune: old backup still listed after iteration12 — prune on new backup and list only latest .rpb, rendered proof.
6. Sign format: parentheses vs minus one convention everywhere.
7. Tax PV basis split his-call from iteration12: align FI Tax claim to Capacity tax (incl IRA/RMD) or label basis — owner call in spec review, default align Capacity.

Acceptance same-price parity score/net/drift/allocation/capacity within $1 rounding; suite green explicit skip; demo deployed.

## Build Summary (Iteration 13)

- **1. Allocation (`TBIT` → `BTC & related`):** Added `"TBIT": "BTC & related"` to `TICKER_BUCKET` and `"TBIT"` to `"Bitcoin"` in `portfolio_calc.py`; documented `TBIT` in the Guide (`local_web/index.html`, `main.py`). Regression test in `tests/test_version2_iter13.py`.
- **2. Drift `standard_ytd` & year-start prices:** Verified live against Yahoo v8 chart API that Space's formula is identical (`0.15 * (0.6*BTC + 0.4*MSTR) + 0.15*GLD + 0.35*VTI + 0.15*(0.05*days/365) + 0.20*RE`) and Space's year-start inputs are **unadjusted** Yahoo closes on the first trading day on/after Jan 1 (`BTC 88,731.984375`, `MSTR 157.16`, `GLD 398.28`, `VTI 336.31`). Fixed `portfolio_calc.ensure_year_start` (`auto_adjust=False`, full float precision), `local_app.fetch_yahoo_year_start` (full float precision), and `local_app.LocalStore.refresh_quotes` (refreshes `STD_START_TICKERS` unadjusted closes on Refresh so stale `auto_adjust=True` `VTI 332.42` heals to `336.31`). Documented exact formula + unadjusted year-start source in Guide (`local_web/index.html`, `main.py`).
- **3. Capacity parity (`effective_cash`, `blended`, annual loop):** Verified exact match to Space inputs: `STRC $26,787 / cash bucket $294,802 = 9.086%` → `effective_cash = 0.9086%`, `blended = (15*8 + 15*2 + 35*6 + 15*0.908633)/80 = 4.670369%`. Annual draw progression matches Space `2027 → 2028 → 2029` within `$1` (`$3,414,889.43` vs `$3,414,890`; `$3,486,762.95` vs `$3,486,763`). Added same-input parity test in `tests/test_version2_iter13.py`.
- **4. MAGI `cash + remaining gains cap`:** Redefined `realizable` in `portfolio_calc.spending_capacity` to `cash_avail + max(0.0, headroom)` (matching Space `$91,557 + $1,073 = $92,630/$92,631`, replacing `cash_avail + headroom * pool_value / pool_gain`).
- **5. Backup prune & restore list:** Added `_all_rpb_files(folder)` in `local_app.py`; `_backup_sets(folder)` returns ONLY the single latest `.rpb` (`[:1]`) for the UI dropdown, while `run_encrypted_backup` prunes all older `backup-*.rpb` files after decrypt-verifying the new `.rpb`, and `restore_encrypted_backup` validates against `_all_rpb_files(folder)`. Verified with unit + Playwright rendered dropdown test.
- **6. Sign convention (minus everywhere):** Standardized negatives to leading minus (`-0.21pp`, `-$8,000`, `-8.8%`) across `portfolio_calc.py`, `local_app.py`, `main.py`, `local_web/app.js`, and `web_demo/static/app.js` (zero parenthesized negatives).
- **7. FI Score Tax PV alignment:** Aligned `portfolio_calc.fi_score` Tax PV claim to `cap_proj["rows"][idx]["tax"]` (includes IRA draws & age-75+ RMDs, labeled `Funded to age N (incl. IRA/RMD tax)`), matching Space's Tax PV basis.
- **Verification:** `node --check local_web/app.js && node --check web_demo/static/app.js` passed; full 22-module headless test suite `151 tests OK (skipped=1)` (explicit PyYAML skip in `test_release_and_readme.py`, zero silent skips). Demo parity deployed to Cloud Run Starter Tier (`https://retirement-portfolio.cloud.run/`).
