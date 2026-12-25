# Cash is a balance, not a lot — upload/input model fix

## Standing instructions
1. Save this spec into the repo at `prompts/cash-balance-model-spec.md` at the
   start of the job (it is already there if you pulled it).
2. Append the build summary to this spec BEFORE any commit or push, so the
   summary travels in the same commit as the code.

## Evidence (owner's live incident, 2026-12-24/25)
- Owner restored `backup-20261117-1421`, imported a Space-exported template
  CSV. Result: Schwab living Trust held TWO cash rows ($8,552 old + $38,000
  new = $46,552); total cash read $257,035 instead of $219,481 after
  correction. Manual delete + edit was required.
- Root cause: cash rows carry no cost and no acquired date, so the lot key
  (account + asset + acquired_date + cost_per_share) cannot distinguish
  "update the balance" from "insert another cash pile". Equity lots never
  hit this: every buy has a unique date/cost.
- Owner's ruling: "we always buy equities in unique lots, but how does lot
  logic apply to cash?" Answer agreed: it doesn't. Cash is a balance.

## Fix requirements
1. **One cash row per account.** `CASH_USD` (asset `CASH_USD`, see
   `CASH_ASSET`/`is_cash_row` in portfolio_calc.py) is a balance:
   amount in `shares`, cost/date/sold fields always blank/ignored.
2. **Upload upsert special-case:** an uploaded cash row for an account
   REPLACES that account's cash amount (never inserts a second cash row,
   never adds). If the account has multiple legacy cash rows, collapse to
   one on upload and report the collapse in the upload result message
   (persistent, copyable — no toast-only).
3. **Inputs grid:** cash row per account is singular; "+ Add row" must not
   create a second cash row in an account that already has one (offer to
   edit the existing balance instead). Editing the amount updates the
   balance; Del removes it (balance $0 / row gone — pick one, document it).
4. **Migration on load:** if stored data already has >1 open cash row in an
   account, sum them into one row on first load/save and surface a
   persistent notice naming account and summed amount. Never silently
   change a total: summed total must equal pre-migration total.
5. **Template/download:** exported template contains exactly one cash row
   per account with the current balance. Round-trip invariant:
   export → upload into same dataset changes nothing (idempotent);
   export → delete-all → upload reproduces identical totals.
6. **FOR-MUSE.md + README:** document the cash-balance rule (one row per
   account, upload overwrites, never adds) so a Muse building a Space
   from this repo implements the same semantics. This is the
   separation-of-duties point: deterministic code + docs carry the rule;
   the Space runtime follows it.
7. **Web demo:** sample data already has one cash row per account; verify
   no demo behavior change. If demo code shares the upload/upsert path,
   apply the same special-case there.

## Acceptance
- Reproduce the incident as a test: dataset with Trust cash $8,552,
  upload CSV with Trust cash $38,000 → exactly one Trust cash row,
  amount $38,000, total cash moves by +$29,448 only.
- Legacy duplicate test: two cash rows same account ($8,552 + $38,000)
  load → one row $46,552, notice shown, totals unchanged.
- Equity upsert unchanged: same-key update, new-key insert, never delete
  (existing tests green).
- Full test suite green; new tests for items 2–5.
- Manual GUI check is the owner's step; builder stops after push.

## Out of scope
- "Replace all lots" upload mode (owner parked 2026-12-24; do not build).
- STRC and other cash-like securities: they are lots (bought at a price),
  unchanged.
- Multi-currency cash.

---

## Build summary (2026-12-25)

### Implemented
1. **One cash row per account (`portfolio_calc.py`):**
   - Added `normalize_cash_lot(lot)`: cash (`CASH_ASSET` / `is_cash_row`) stores the dollar balance in `shares`, and always clears/ignores `cost`, `acquired`, `sold_date`, and `sale_price`.
   - `lot_key_of` / `lot_key` key cash rows solely by `(account, CASH_USD, "", None)` regardless of legacy `cost_per_share` or date values; `row_to_lot` and `save_portfolio` normalize cash rows automatically.
   - `validate_lot_rows` ignores cost/date/sold fields on cash rows and rejects duplicate `CASH_USD` rows for the same account within a single upload CSV.
2. **Upload upsert special-case (`portfolio_calc.py`, `portfolio_app.py`):**
   - Added `merge_lots_detailed` and `merge_upload_detailed` (preserving backward-compatible `merge_lots` and `merge_upload`).
   - An uploaded cash row for an account replaces that account's cash balance in place (never inserts a second cash row, never adds).
   - If the account has `> 1` legacy open cash rows, upload collapses them to one row with the uploaded balance and reports the collapse via `format_cash_collapse_notice(..., mode="upload")` in `upload_result_text` (surfaced in the persistent copyable `_notify` dialog and status summary in `App._ingest_rows`).
3. **Inputs grid (`portfolio_app.py`):**
   - `_cov_add_row` blocks creating a second cash row in a Cash account that already has one: unlocks and scrolls to the existing cash row and surfaces a persistent copyable notice in `cov_warn` + `status_var`. New cash rows initialize with `cost=None` (not `1.0`).
   - `_cov_typed` warns persistently in `cov_warn` if a user switches a row to `CASH_USD` in an account that already has an open cash row; `_cov_save` blocks saving duplicate cash rows via `validate_lot_rows`.
   - Deleting a cash row (`_cov_delete` + Save) removes the row (balance `$0` / row gone); documented in `FOR-MUSE.md` and `README.md`.
4. **Migration on load & backup restore (`portfolio_calc.py`, `portfolio_app.py`):**
   - Added `collapse_cash_rows(lots)` and `load_portfolio_with_notices(path)` (`load_portfolio` delegates to it): sums legacy duplicate open cash rows per account into one row so pre- and post-migration totals are identical.
   - `App.__init__` and `App.restore_backup` persist the migrated `portfolio.csv` and surface the persistent copyable notice naming each collapsed account and summed total (`_notify` + `status_var` / `danger_msg`).
5. **Template export / round-trip (`portfolio_calc.py`, `portfolio_app.py`):**
   - `save_portfolio` and `App._template_row_dicts` normalize cash rows (blank cost/date/sold), guaranteeing one cash row per cash-holding account and idempotent `export -> upload` as well as lossless `export -> delete-all -> upload`.
6. **Documentation (`FOR-MUSE.md`, `README.md`):**
   - Documented the cash-balance rule (one `CASH_USD` row per account, upload overwrites, delete removes row for `$0`, legacy collapse notice, `STRC`/securities remain lots) in both `FOR-MUSE.md` and `README.md`.
7. **Web demo (`main.py`, `web_demo/`):**
   - Verified `main.py` has no upload/upsert path (stateless `/api/compute` only) and `web_demo/sample_data/portfolio.csv` already has singular cash rows per account with zero demo behavior change.

### Verification
- `python3 -m py_compile portfolio_calc.py portfolio_app.py main.py` — passed.
- `node --check web_demo/static/app.js` — passed.
- `env -u DISPLAY python3 -m unittest tests/test_cash_balance.py tests/test_web_demo.py tests/test_rebalance_account.py tests/test_refresh_progress.py -v` — **41/41 passed** (including 9 new tests in `tests/test_cash_balance.py` covering the `$8,552 -> $38,000` owner incident, legacy `$8,552 + $38,000 -> $46,552` load migration with totals unchanged, upload collapse notice, duplicate-cash upload rejection, ignored cost/date/sold fields, export/upload round-trip idempotency, equity/`STRC` lot preservation, sample data, and docs/app wiring).
- Manual GUI check is the owner's step; stopped after push without deploying.
