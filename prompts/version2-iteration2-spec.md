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
