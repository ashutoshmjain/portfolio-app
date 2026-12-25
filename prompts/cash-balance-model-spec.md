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
