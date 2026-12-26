# Version 2: Expense Projection, Capacity, Monte Carlo, Backup

## Standing instructions
1. Save this spec into the repo at `prompts/version2-spec.md` at the
   start of the job (already there if you pulled it). Mocks live in
   `prompts/version2-mock.html` (sample data only).
2. Append the build summary to this spec BEFORE any commit or push.

## Background
Version 2 designed and proven in the Muse Space first (2026-12-26).
Deterministic rules now move into the repo; Space fine-tuned after.
Panel order: Overview, Rough Cut, Expenses, Capacity, Liquidity,
Holdings, Allocation, Drift, Backup, How This Works.

## 1. Rough Cut (rename)
Spending panel renamed Rough Cut: pool divided by years, no growth,
tax, or inflation. Gains Headroom & MAGI stays inside it. Medi-Cal
is a plugin opportunity, not a planning pillar.

## 2. Expense Projection
Four buckets inflated (default 6%/yr, editable), year-by-year to
age 80, table + stacked chart, age-65 row highlighted:
- Living: flat base (default $50,000 family of two, no step-down).
- Education: $100,000/yr per child, four college years from age 18,
  from editable children DOB fields; blank = $0.
- Medical: $1,000/person/month, always budgeted (Medi-Cal ignored
  in broad budgeting), $0 from 65 (Medicare).
- Property tax: $1,000/month.
- Tax line: computed year by year, grossed up so net withdrawal
  covers buckets. Other income credited as cash against expenses.
  Other income components (editable): Pension with 3% COLA,
  Dividends flat, Wages flat through editable end year (never
  at/after 65), Social Security owner+spouse from 65 with COLA.
  Before taxable exhausted: long-term gains character, federal
  standard deduction + 0% gains threshold then 15%, California
  brackets on gains. IRA draw: ordinary federal + California.
  Label informative guess; assumptions editable and persisted.

## 3. Capacity
Five buckets, editable growth: Bitcoin 8%, Gold 2%, Equities 6%,
Cash 0%, Real Estate/home 2% (home grows, never drawn — not
spending capacity). Start actual balances, rebalance yearly to
STANDARD 15:15:35:15:20, draw expenses+tax-other income.
Draw order: taxable/non-IRA first at all ages; IRA untouched until
taxable exhausted or RMD at 75 (Uniform Lifetime Table divisors;
excess over need reinvested in taxable). Track taxable/IRA pools.
Verdict: liquid at 80 nominal AND today's dollars (discounted at
expense inflation). Table Year/Age/Expenses incl tax/From taxable/
From IRA/RMD/Liquid/Home/Net worth + chart.

## 4. Monte Carlo
1,000 seeded paths client-side, normal bucket returns around growth
means, vols BTC 50 / Gold 15 / Equities 16 / Cash 0 / Home 5
(editable), inflation sd 2%, yearly rebalance, same expense/tax/
draw/RMD model. Report success % (balance >0 at 80), median and
10th/90th liquid at 80 nominal + today's dollars, fan chart.
Assumptions labeled, independent draws.

## 5. Backup strategy (owner decisions 2026-12-26)
- Settings/inputs export: JSON (exact, machine-readable).
- Encrypted backup: SINGLE file (replaces folder set; old sets
  still restorable/migrated forward).
- Same passphrase, AES-256-GCM, no recovery: lost phrase = lost
  backup. Manifest with format version, created date, row counts.
- Contents: lots, accounts, settings, expense inputs, tax
  components, growth/volatility inputs, drift log, prices cache,
  backup folder/last-backup record.
- Space downloads: holdings CSV (existing) + settings JSON, both
  plaintext with prominent warning; app imports both, dashboard
  identical after import (round-trip invariant tested).
- Restore validates version/checksum, persistent copyable result,
  never destructive on failure.

## 6. Sample files (uploadable)
Repo ships `sample-data/sample-holdings.csv` (template format,
fictional banks) and `sample-data/sample-settings.json`
(format_version 2, age-50 persona, children DOBs). App upload of
both must reproduce demo dashboard; tests assert round-trip.
Space downloads use identical formats with real data.

## 7. Demo parity
Sample persona age 50 with children DOBs showing education years,
medical until 65, Rough Cut/Expenses/Capacity/MC panels, sample
settings JSON download. Deploy only if spec pass says so.

## Acceptance
Owner imports Space CSV+JSON into v2 app, dashboard matches Space
figures; encrypted single-file backup/restore round-trip identical;
old backup set restores; full suite green, no silent skips.

## Out of scope
Roth conversions, SS claiming optimization, signing/Store,
macOS/Linux, Replace-all-lots (parked).

## Build summary
- **Core (`portfolio_calc.py`):**
  - Added `ACCOUNT_TYPE_ALIASES` + `normalize_account_type` (wired into `load_portfolio_with_notices`, `validate_lot_rows`, `row_to_lot`) so template CSVs using `taxable`, `ira`, `savings`, etc. normalize cleanly to canonical account types.
  - Added Version 2 planning engine: `V2_*_DEFAULTS`, `RMD_DIVISORS` (IRS Uniform Lifetime Table ages 73–95), `v2_settings_from_profile`, `export_settings_v2` / `import_settings_v2` (`format_version: 2`, matching `sample-data/sample-settings.json`), `compute_year_tax` (grossed-up informative federal + CA estimate), `expense_projection` (4 inflated buckets: Living, Education from `child_dobs` for 4 college years from age 18, Medical until age 65/Medicare, Property tax; other income credited as cash — Pension 3% COLA, Dividends flat, Wages flat through `wages_end_year` and never at/after 65, SS owner + spouse from 65 with COLA), `capacity_projection` (5 buckets with editable growth rates, home grows and never drawn, yearly rebalance of liquid pool to STANDARD `15:15:35:15` normalized over 80% liquid, taxable-first draw, IRA untouched until taxable exhausted or RMD at 75 with excess reinvested in taxable, nominal + today's dollars verdict at age 80).
  - Added single-file encrypted backup helpers `backup_encrypt_single` / `backup_decrypt_single` (`.rpb`, AES-256-GCM + scrypt, manifest with format version, created date, counts, SHA-256 checksum; non-destructive on wrong passphrase or corruption).
- **Local web app (`local_app.py`, `local_web/index.html`, `local_web/style.css`, `local_web/app.js`, `local_web/mc.js`):**
  - Updated 10-panel order (`overview`, `rough_cut`, `expenses`, `capacity`, `liquidity`, `holdings`, `allocation`, `drift`, `backup`, `how`) with Spending renamed to **Rough Cut** (Gains Headroom & MAGI inside; Medi-Cal noted as optional plugin opportunity).
  - Added Expense Projection (stacked SVG bar chart + table with age-65 highlighted + editable assumptions form), Capacity (nominal + today's dollars verdict, chart, table, 5-bucket growth/vol form), and client-side seeded 1,000-path Monte Carlo simulator (`local_web/mc.js`, normal bucket returns + 2% inflation SD, yearly rebalance, same tax/draw/RMD model, success %, median/10th/90th nominal & today's dollars, SVG fan chart).
  - Upgraded Backup panel to write single-file `.rpb` encrypted backups while continuing to restore legacy `backup-YYYYMMDD-HHMM/` folder sets, plus plaintext CSV + settings JSON (`GET /api/export-settings.json`, `POST /api/upload-settings`) with prominent plaintext warnings.
- **Web demo parity (`main.py`, `web_demo/static/app.js`, `web_demo/static/mc.js`, `web_demo/sample_data/`):**
  - Synced `web_demo/sample_data/portfolio.csv` and `profile.json` from `sample-data/sample-holdings.csv` and `sample-data/sample-settings.json` (age-50 persona with children DOBs; `$1,105,000` TNW / `$755,000` liquid / `$24,600` rough cut before 65 / `$29,864` gains headroom).
  - Added Rough Cut, Expense Projection, Capacity + Monte Carlo (`web_demo/static/mc.js`), and `/api/export-settings.json` to the public web demo while keeping the `.gcloudignore` fence (9 files).
- **Docs & tests (`FOR-MUSE.md`, `tests/test_version2.py`, updated existing suites):**
  - Added `tests/test_version2.py` covering expense projection (education from `child_dobs`, medical drop at 65, wages end at/before 65, pension COLA), capacity projection (home never drawn, taxable-first draw, RMD at 75, nominal vs today's dollars), single-file `.rpb` backup/restore + wrong-passphrase/corrupt non-destructive checks + legacy folder backup restore, sample-files upload reproducing the exact demo dashboard, settings JSON round-trip, and web demo parity.
  - Verified full 11-module headless suite (`78 tests`: `77 passed, 1 explicit PyYAML skip in VM default`; `4/4 passed` in `tests/test_release_and_readme.py` with disposable PyYAML) plus `py_compile` and `node --check` on all JS files.

