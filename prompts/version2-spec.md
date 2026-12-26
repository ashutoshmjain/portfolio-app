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
