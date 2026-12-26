# Version 2 iteration 2: equivalence fixes

## Standing instructions
1. Spec at `prompts/version2-iteration2-spec.md`; append build
   summary BEFORE commit/push.
2. Evidence: owner screenshots 2026-12-26, app vs Space.

## Defects
1. CSV import duplicates: Space CSV account spellings differ from
   app registry; case-sensitive upsert inserted 9 duplicate rows
   (liquid $3.77M vs $3.32M). Owner decision 2026-12-26: drop
   case sensitivity everywhere (bank, account, ticker, account
   type) — small account counts, duplicate risk remote, major
   mistake source. Identity keys case/space-insensitive; display
   name preserved from registry/first sight; warn persistently
   on genuinely new accounts. Test mismatched-case CSV: 0 inserts.
2. Expense Net total: shows buckets+tax ($98,394) ignoring other
   income; Capacity draw $74,523 correct. Net total must equal
   draw: buckets + tax - other income.
3. Projection start year: app 2026 age 58, Space 2027. Start next
   calendar year everywhere (Expenses, Capacity, Monte Carlo);
   liquid at 80 must match Space model on same inputs.
4. Monte Carlo alignment: same start year/seed/model as Space;
   success/median within tolerance on identical inputs.
5. Interactive charts: hover/tap tooltips with year + values on
   Expenses stacked bars, Capacity lines, MC fan, Drift,
   Allocation — like Space.
6. Drift chart: logged closes only; no straight segment from last
   logged close to today (dotted connector + label if gap).
7. Settings JSON import must never blank existing values with
   empty/null fields (home purchase $625,000 was erased).
8. Version bump package.json to 2.0.0 for release; fix release
   notes checksum `ext` glitch.
9. Rebrand (owner 2026-12-26): **FI Math (FIMA)** — Financial
   Independence Math. "Retirement feels tired." App title, nav
   brand, README, demo, FOR-MUSE, installer/product name.
   Data folder migration: keep reading existing
   `%APPDATA%\Retirement Portfolio`, never strand user data.
   Repo/demo URL unchanged this pass.

## Acceptance
Owner re-imports Space CSV+JSON: 33 updated, 0 inserted, totals
unchanged; Expenses net = Capacity draw; liquid at 80 matches
Space; charts interactive; full suite green no silent skips.
Demo parity + deploy included. Do not tag/release.

## Build summary
- **1. Case-insensitive identity everywhere (`portfolio_calc.py`, `local_app.py`):**
  - Added `norm_id()` (case- and whitespace-insensitive) across `is_cash_row`, `collapse_cash_rows`, `positions_from_lots`, `cost_map_from_lots`, `validate_lot_rows`, `lot_key_of`, `row_to_lot`, `merge_lots_detailed`, `drawdown_dated`, `dated_totals`, `undated_totals`, `drawdown_amounts`, and `local_app._account_registry`.
  - Preserved canonical display names for accounts and banks from registry / first sight; added `new_accounts_in_upload()` and persistent copyable warning in `local_app.upload_csv` whenever genuinely new accounts are created.
- **2. Expenses net total = draw (`portfolio_calc.py`):**
  - Set `net_total = net_draw = max(0, buckets_total + tax - other_income)` (keeping `gross_total` separately for stacked bar scaling) so Expenses Net total matches Capacity draw.
- **3 & 4. Next-calendar-year projection start & Monte Carlo alignment (`portfolio_calc.py`, `local_web/mc.js`, `web_demo/static/mc.js`):**
  - Changed `expense_projection` `start_year` to `today.year + 1` (propagating to Capacity and Monte Carlo); aligned `mc.js` default `startYear` to `getFullYear() + 1` with identical seeded model (`seed: 42`).
- **5. Interactive chart tooltips (`local_web/app.js`, `local_web/mc.js`, `local_web/style.css`, `web_demo/static/app.js`, `web_demo/static/mc.js`, `web_demo/static/style.css`):**
  - Added reusable hover/tap tooltip controller (`bindChartTooltips` / `bindDemoChartTooltips`) and `data-tip` hit elements on all 5 charts (Expenses stacked bars, Capacity lines, Monte Carlo fan, Drift, Allocation) in both local app and public demo.
- **6. Drift chart logged closes only (`portfolio_calc.py`, `local_web/app.js`, `web_demo/static/app.js`):**
  - Updated `drift_chart_series` so a later live `today_date` is never appended to the solid `actual_dates` / `standard_dates` polylines; emits `today_point` and `trailing_gap` (`No closes logged ...`) rendered as a distinct dot + faint dotted connector + label.
- **7. Settings JSON import never blanks existing values (`portfolio_calc.py`):**
  - Updated `import_settings_v2` with `_is_blank_import()` so `null` or empty-string fields never erase existing values (e.g., `home_purchase_price`, `home_address`, `home_value`, `dob`, nested expense/tax/growth settings).
- **8. Version `2.0.0` + release-notes `ext` glitch fix (`electron/package.json`, `.github/workflows/release-windows.yml`):**
  - Bumped `electron/package.json` to `2.0.0`.
  - Switched PowerShell release-notes here-string to single-quoted literal `@' ... '@` with `.Replace(...)` so `` ```text `` and inline backticks are never backtick-escaped into `` ``ext ``.
- **9. FI Math (FIMA) rebrand + data-folder migration guard (`electron/package.json`, `electron/data_migration.js`, `electron/main.js`, `.github/workflows/release-windows.yml`, `local_web/index.html`, `main.py`, `README.md`, `FOR-MUSE.md`):**
  - Rebranded app title, nav brand, installer (`FI Math Setup *.exe`), demo, README, and FOR-MUSE to **FI Math (FIMA)** — Financial Independence Math, keeping repo and demo URLs unchanged.
  - Added `resolveActiveDataDir()` in `electron/data_migration.js` (wired in `electron/main.js`) so existing `%APPDATA%\Retirement Portfolio` data is detected and read automatically without ever stranding user data.
- **Tests (`tests/test_version2_iter2.py` + updated existing suites):**
  - Full 12-module headless suite (`84 tests`: `83 passed, 0 failed, 1 explicit PyYAML skip in VM default`; `4/4 passed` in `tests/test_release_and_readme.py` with disposable PyYAML) plus `py_compile` and `node --check`.

